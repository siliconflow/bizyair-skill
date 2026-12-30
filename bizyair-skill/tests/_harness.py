from __future__ import annotations

import email.message
import io
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.parse
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
SCRIPTS = ROOT / 'scripts'
FIXTURES = TESTS / 'fixtures'
RUN_FIXTURES = FIXTURES / 'bugs' / 'runs'

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import api  # noqa: E402
import cli  # noqa: E402
import paths  # noqa: E402

BG = 'bizyair/image-tools/background-remover'
KLING = 'kling-4-0-official/reference-to-video'
APP = '57883'
PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 16
HEAD_SWAP = {
    'id': 57883,
    'name': 'Head Swap',
    'input_nodes': [
        {'variable_name': '470:LoadImage.image', 'node_name': 'Body Reference', 'field_name': 'image', 'field_label': 'Body Image', 'field_type': 'hidden', 'field_value': 'https://demo/body.jpeg'},
        {'variable_name': '475:LoadImage.image', 'node_name': 'Head Reference', 'field_name': 'image', 'field_label': 'Head Image', 'field_type': 'hidden', 'field_value': 'https://demo/head.jpeg'},
        {'variable_name': '490:KSampler.seed', 'node_name': 'KSampler', 'field_name': 'seed', 'field_label': 'seed', 'field_type': 'number', 'field_value': 42},
        {'variable_name': '500:CR Prompt Text.prompt', 'node_name': 'Prompt', 'field_name': 'prompt', 'field_label': 'prompt', 'field_type': 'customtext', 'field_value': 'swap the head'},
    ],
}


def load_fixture(*parts: str):
    return json.loads((FIXTURES.joinpath(*parts)).read_text(encoding='utf-8'))


def envelope(data):
    return {'code': 20000, 'message': 'Ok', 'status': True, 'data': data}


def modelzoo_routes(endpoints=(BG, KLING), *, indicative=None, include_head_swap: bool = False) -> dict:
    names = {
        BG: 'bizyair_image-tools_background-remover',
        KLING: 'kling-4-0-official_reference-to-video',
    }
    routes: dict = {}
    if include_head_swap:
        routes['https://meta.bizyair.ai/v1/webapp/57883/detail'] = envelope(HEAD_SWAP)
        routes['https://pricing.bizyair.ai/v1/modelzoo/gpu_pricing'] = load_fixture('gpu_pricing.json')
    for endpoint in endpoints:
        slug = names[endpoint]
        routes[f'https://meta.bizyair.ai/v1/modelzoo/detail/{endpoint}'] = {'data': load_fixture('bugs', 'runs', f'detail_{slug}.json')}
        routes[f'https://pricing.bizyair.ai/v1/modelzoo/price_table/{endpoint}'] = {'data': load_fixture('bugs', 'runs', f'price_{slug}.json')}
        if indicative is not None:
            routes[f'https://pricing.bizyair.ai/v1/modelzoo/indicative_price/{endpoint}'] = {'data': {'result': indicative}}
    return routes


def oss_upload_routes(url_prefix: str = 'https://storage.bizyair.ai/inputs/') -> dict:
    return {
        'https://api.bizyair.ai/v1/upload/token': envelope({
            'file': {'object_key': 'in/upload', 'access_key_id': 'ak', 'access_key_secret': 'sk', 'security_token': 'st'},
            'storage': {'bucket': 'b', 'endpoint': 'oss.test'},
        }),
        'https://b.oss.test/in/upload': (200, b''),
        'https://meta.bizyair.ai/v1/input_resource/commit': lambda _m, _u, b: envelope({'url': f"{url_prefix}{(b or {}).get('name', 'file')}"}),
    }


def outputs_routes(by_request: dict[str, list[tuple[str, bytes]]]) -> list:
    files = {f'https://files.test/{rid}/{name}': data for rid, items in by_request.items() for name, data in items}

    def list_answer(_method, url, _body):
        path = urllib.parse.urlparse(url).path.rstrip('/')
        parts = path.split('/')
        rid = parts[-2] if len(parts) >= 2 and parts[-1] == 'outputs' else ''
        rows = [{'object_url': f'https://files.test/{rid}/{name}', 'output_ext': Path(name).suffix} for name, _ in by_request.get(rid, [])]
        return 200, {'data': {'request_id': rid, 'status': 'Success', 'outputs': rows}}

    return [
        (lambda _m, u: '/v1/webapp/task/openapi/' in u and u.split('?')[0].endswith('/outputs'), list_answer),
        (lambda _m, u: u in files, lambda _m, u, _b: (200, files[u])),
    ]


class FakeResp(io.BytesIO):
    def __init__(self, body: bytes, status: int = 200, url: str = '', content_type: str = 'application/json') -> None:
        super().__init__(body)
        self.status = status
        self._url = url
        self.headers = email.message.Message()
        self.headers['Content-Type'] = content_type

    def geturl(self) -> str:
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _decode_request_body(req):
    raw = getattr(req, 'data', None)
    if not raw:
        return None
    if hasattr(raw, 'read'):
        raw = raw.read()
    if isinstance(raw, (bytes, bytearray)):
        ct = (req.get_header('Content-type') or '').lower()
        if 'json' in ct or raw[:1] in (b'{', b'['):
            try:
                return json.loads(raw.decode('utf-8'))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return bytes(raw)
        return bytes(raw)
    return raw


def _unpack_answer(answer, method: str, url: str, body):
    val = answer(method, url, body) if callable(answer) else answer
    if isinstance(val, tuple) and len(val) == 2 and isinstance(val[0], int):
        return val
    return 200, val


class FakeNet:
    def __init__(self, routes=None, *, default=(404, {'message': 'Not Found'})) -> None:
        self.routes = {} if routes is None else routes
        self.default = default
        self.requests: list[tuple[str, str, object]] = []
        self.raw_requests: list = []
        self._errors: list[urllib.error.HTTPError] = []

    def close(self) -> None:
        for err in self._errors:
            err.close()
        self._errors.clear()

    def __call__(self, req, timeout=None):
        url = req.full_url if hasattr(req, 'full_url') else str(req)
        method = req.get_method() if hasattr(req, 'get_method') else 'GET'
        body = _decode_request_body(req)
        self.requests.append((method, url, body))
        self.raw_requests.append(req)
        status, content = self._match(method, url, body)
        if isinstance(content, bytes):
            raw, ct = content, 'image/png' if content.startswith(b'\x89PNG') else 'application/octet-stream'
        else:
            raw, ct = json.dumps(content).encode('utf-8'), 'application/json'
        if status >= 400:
            err = urllib.error.HTTPError(url, status, 'err', {}, io.BytesIO(raw))
            self._errors.append(err)
            raise err
        return FakeResp(raw, status=status, url=url, content_type=ct)

    def _match(self, method: str, url: str, body):
        if isinstance(self.routes, dict):
            key = url if url in self.routes else url.split('?')[0]
            if key in self.routes:
                return _unpack_answer(self.routes[key], method, url, body)
            return _unpack_answer(self.default, method, url, body)
        for matcher, answer in self.routes:
            if matcher(method, url):
                return _unpack_answer(answer, method, url, body)
        return _unpack_answer(self.default, method, url, body)

    def submits(self) -> list[tuple[str, str, object]]:
        return [r for r in self.requests if r[0] == 'POST' and ('/modelzoo/tasks/openapi/' in r[1] or '/webapp/task/openapi/create' in r[1])]

    def posts(self) -> list[tuple[str, str, object]]:
        return [r for r in self.requests if r[0] != 'GET']

    def urls(self) -> list[str]:
        return [url for _, url, _ in self.requests]

    def query_values(self, key: str) -> list:
        found: list = []
        for _, url, body in self.requests:
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            if key in qs:
                found.extend(qs[key])
            if isinstance(body, dict) and key in body:
                found.append(body[key])
        return found

    def header(self, index: int, name: str) -> str | None:
        return self.raw_requests[index].get_header(name)


@contextmanager
def _chdir(path: str | Path | None):
    if not path:
        yield
        return
    previous = os.getcwd()
    os.chdir(str(path))
    try:
        yield
    finally:
        os.chdir(previous)


def run_cli(argv: list[str], net=None, *, env: dict[str, str | None] | None = None, config: dict | None = None, cwd: str | Path | None = None, patches=()) -> SimpleNamespace:
    out, err = io.StringIO(), io.StringIO()
    popen = mock.MagicMock(return_value=mock.MagicMock(pid=4242))
    active_net = FakeNet() if net is None else net
    with tempfile.TemporaryDirectory() as root_tmp:
        root = Path(root_tmp)
        state = root / 'state'
        outputs = root / 'outputs'
        cache = root / 'cache'
        xdg_config = root / 'xdg_config'
        state.mkdir()
        outputs.mkdir()
        cache.mkdir()
        xdg_config.mkdir()
        cfg_path = root / 'config.json'
        if config is not None:
            cfg_path.write_text(json.dumps(config), encoding='utf-8')
        clean_env = {k: v for k, v in os.environ.items() if not k.startswith('BIZYAIR_')}
        clean_env.update({
            'BIZYAIR_API_KEY': 'offline-test-key',
            'BIZYAIR_STATE_DIR': str(state),
            'BIZYAIR_OUTPUT_DIR': str(outputs),
            'BIZYAIR_CACHE_DIR': str(cache),
            'XDG_CONFIG_HOME': str(xdg_config),
        })
        for key, value in (env or {}).items():
            if value is None:
                clean_env.pop(key, None)
            else:
                clean_env[key] = value
        with mock.patch.dict(os.environ, clean_env, clear=True), \
                mock.patch.object(paths, 'resolve_config_path_for_read', return_value=cfg_path), \
                mock.patch('urllib.request.urlopen', active_net), \
                mock.patch('subprocess.Popen', popen), \
                mock.patch('time.sleep'), \
                mock.patch.object(sys, 'argv', ['cli.py', *argv]), \
                _chdir(cwd), redirect_stdout(out), redirect_stderr(err):
            for patch in patches:
                patch.start()
            try:
                api.find_remote_model_by_id.cache_clear()
                cli.main()
                code = 0
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
            finally:
                if hasattr(active_net, 'close'):
                    active_net.close()
                for patch in reversed(patches):
                    patch.stop()
    return SimpleNamespace(code=code, out=out.getvalue(), err=err.getvalue(), popen=popen)


def issues_of(result: SimpleNamespace):
    text = result.err
    start = text.find('{')
    if start < 0:
        return None
    payload, _ = json.JSONDecoder().raw_decode(text[start:])
    return payload.get('issues')


def fact_line(text: str, prefix: str) -> dict | None:
    tag = f'{prefix}: '
    for line in text.splitlines():
        if line.startswith(tag):
            return json.loads(line[len(tag):])
    return None


def extract_quote_id(text: str) -> str | None:
    match = re.search(r'^QUOTE_ID:(q_[0-9a-f]{8})\s*$', text, re.M)
    if match:
        return match.group(1)
    stripped = text.lstrip()
    if stripped.startswith('{'):
        try:
            payload = json.loads(stripped)
            if isinstance(payload, dict) and isinstance(payload.get('quote_id'), str):
                return payload['quote_id']
        except json.JSONDecodeError:
            pass
    return None


def run_quoted(quote_argv: list[str], net, *, env: dict[str, str | None] | None = None, config: dict | None = None,
               cwd: str | Path | None = None, patches=(), submit_net=None,
               submit_env: dict[str, str | None] | None = None, submit_patches=None) -> SimpleNamespace:
    with tempfile.TemporaryDirectory() as shared_state:
        base_env = dict(env or {})
        base_env.setdefault('BIZYAIR_STATE_DIR', shared_state)
        quote_res = run_cli(quote_argv, net, env=base_env, config=config, cwd=cwd, patches=patches)
        if quote_res.code != 3:
            return quote_res
        qid = extract_quote_id(quote_res.out)
        assert qid, f'Expected QUOTE_ID in quote step output:\n{quote_res.out}\n{quote_res.err}'
        step2_env = {**base_env, **(submit_env or {})}
        step2_patches = patches if submit_patches is None else submit_patches
        return run_cli(['submit', qid], net if submit_net is None else submit_net, env=step2_env, config=config, cwd=cwd, patches=step2_patches)


def cli_commands() -> set[str]:
    result = run_cli(['--help'])
    assert result.code == 0, result.err
    help_cmds = set(re.findall(r'^\s+python3 scripts/cli\.py ([a-z][a-z0-9-]*)', result.out, re.M))
    dispatch_cmds = set(cli._CLI_COMMANDS)
    assert help_cmds == dispatch_cmds, f'cli --help and _CLI_COMMANDS differ: {help_cmds ^ dispatch_cmds}'
    return dispatch_cmds

