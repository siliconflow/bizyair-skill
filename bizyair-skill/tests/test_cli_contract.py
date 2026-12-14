from __future__ import annotations

import json
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import APP, BG, PNG, FakeNet, FakeResp, cli_commands, envelope, modelzoo_routes, outputs_routes, run_cli  # noqa: E402

ROWS = envelope({'id': 'u1', 'nick_name': 'me', 'list': [], 'total': 0})
SITE = 'https://www.bizyair.ai'
TARGETS = {
    'app': f'{SITE}/community/app/37774',
    'model': f'{SITE}/community/models/publicity/56853',
    'my_model': f'{SITE}/community/models/my/777',
    'creation': f'{SITE}/creation/123456',
    'draft': f'{SITE}/comfy-ui?id=555',
    'number': '12345',
    'endpoint': BG,
    'token': '8a24b1e0-1111-2222-3333-444455556666',
}
EXPECTED_TARGETS = {
    'info': {'app', 'model', 'my_model', 'number'},
    'download-workflow': {'app', 'model', 'my_model', 'number'},
    'prefill': {'app', 'model', 'number'},
    'run': {'app', 'model', 'number'},
    'gallery-app-works': {'app', 'model', 'number'},
    'model-detail': {'model', 'my_model', 'number'},
    'gallery-detail': {'creation', 'number'},
    'gallery-like': {'creation', 'number'},
    'gallery-favorite': {'creation', 'number'},
    'gallery-unfavorite': {'creation', 'number'},
    'status': {'token', 'number'},
    'outputs': {'token', 'number'},
    'modelzoo-status': {'token', 'number'},
    'modelzoo-run': {'endpoint'},
    'modelzoo-price': {'endpoint'},
    'modelzoo-detail': {'endpoint'},
}
WRITES = ('PUT', 'POST', 'DELETE', 'PATCH')


def _net() -> FakeNet:
    routes = modelzoo_routes(include_head_swap=True)
    routes.update({
        'https://meta.bizyair.ai/v1/user/info': ROWS,
        'https://meta.bizyair.ai/v1/bizy_models/community': ROWS,
        'https://meta.bizyair.ai/v1/bizy_models/56853/detail': envelope({'id': 56853, 'name': 'M', 'versions': []}),
        'https://meta.bizyair.ai/v1/creations/my': ROWS,
        'https://meta.bizyair.ai/v1/creations/123456/detail': envelope({'id': 123456, 'name': 'W'}),
        'https://meta.bizyair.ai/v1/creations/123456/like': envelope({}),
        'https://meta.bizyair.ai/v1/creations/123456/fork': envelope({}),
        'https://meta.bizyair.ai/v1/creations/123456/unfork': envelope({}),
        'https://meta.bizyair.ai/v1/userspace/u1/task/outputs': envelope({'outputs': [], 'total': 0}),
        'https://api.bizyair.ai/v1/webapp/task/openapi/r1abc': envelope({'status': 'Success'}),
        'https://api.bizyair.ai/v1/webapp/task/openapi/r1abc/outputs': envelope({'request_id': 'r1abc', 'status': 'Success', 'outputs': []}),
        'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/r1abc': {'data': {'status': 'Success', 'outputs': {}}},
        'https://api.bizyair.ai/v1/upload/token': envelope({
            'file': {'object_key': 'in/a.png', 'access_key_id': 'ak', 'access_key_secret': 'sk', 'security_token': 'st'},
            'storage': {'bucket': 'b', 'endpoint': 'oss-cn.aliyuncs.com'},
        }),
        'https://b.oss-cn.aliyuncs.com/in/a.png': (200, b''),
        'https://meta.bizyair.ai/v1/input_resource/commit': envelope({'url': 'https://storage.bizyair.ai/in/a.png'}),
        'https://meta.bizyair.ai/v1/modelzoo/list': ROWS,
        'https://meta.bizyair.ai/v1/creations': ROWS,
        'https://meta.bizyair.ai/v1/creations/bizy_model_version/57883': ROWS,
    })
    return FakeNet(routes)


def _specs(tmp: Path) -> dict[str, dict]:
    batch = ['--batch-json', json.dumps([{'prompt': 'a cat'}])]
    batch_file = tmp / 'batch-status.json'
    batch_file.write_text(json.dumps({'tasks': [{'index': 1, 'label': 'probe-task', 'status': 'completed'}]}), encoding='utf-8')
    return {
        'check': {},
        'wallet': {},
        'image-menu': {},
        'video-menu': {},
        'batch-prefill': {'argv': batch, 'int': '--batch-concurrency'},
        'batch-run': {'argv': batch, 'int': '--batch-concurrency'},
        'batch-status': {'target': str(batch_file), 'found': str(batch_file)},
        'info': {'target': APP},
        'browse': {'int': '--limit'},
        'search': {'target': 'flux', 'int': '--limit'},
        'prefill': {'target': APP, 'multi': (['--image', 'a.png', '--image', 'b.png'], ['a.png', 'b.png'], 0, 'out')},
        'run': {'target': APP, 'multi': (['--image', 'a.png', '--image', 'b.png'], ['a.png', 'b.png'], 3, 'out')},
        'pick-image': {'target': 'flux', 'int': '--limit'},
        'pick-video': {'target': 'flux', 'int': '--limit'},
        'search-workflows': {'target': 'flux', 'int': '--limit'},
        'download-workflow': {'target': APP},
        'modelzoo-list': {'target': 'flux', 'int': '--limit'},
        'modelzoo-detail': {'target': BG},
        'modelzoo-price': {'target': BG},
        'modelzoo-run': {
            'target': BG,
            'multi': (
                ['--image', 'a.png', '--param', 'mask_only=true', '--param', 'refine_foreground=false'],
                ['`mask_only` = True', '`refine_foreground` = False'],
                3,
                'out',
            ),
        },
        'modelzoo-status': {'target': 'r1abc'},
        'pick-modelzoo-image': {'target': 'flux', 'int': '--limit'},
        'pick-modelzoo-video': {'target': 'flux', 'int': '--limit'},
        'gallery': {'target': 'flux', 'int': '--limit'},
        'gallery-search': {'target': 'flux', 'int': '--limit'},
        'gallery-app-works': {'target': APP, 'int': '--limit'},
        'gallery-detail': {'target': '123456'},
        'gallery-like': {'target': '123456'},
        'gallery-favorite': {'target': '123456'},
        'gallery-unfavorite': {'target': '123456'},
        'modelzoo-md': {},
        'app-md': {},
        'status': {'target': 'r1abc'},
        'outputs': {'target': 'r1abc'},
        'upload': {'target': 'a.png', 'found': 'a.png'},
        'models': {'target': 'flux', 'int': '--limit', 'multi': (['--type', 'LoRA', '--type', 'VAE'], ['LoRA', 'VAE'], 0, 'net')},
        'model-detail': {'target': '56853'},
        'model-types': {},
        'my-profile': {'pre': ['generated'], 'int': '--limit', 'multi': (['--type', 'WEBAPP', '--type', 'API'], ['WEBAPP', 'API'], 0, 'net')},
        'plan': {},
        'plan-tiers': {},
        'notifications': {'int': '--limit'},
        'credits': {'int': '--limit'},
        'model-publish': {
            'argv': ['-n', 'm', '-t', 'LoRA', '-b', 'SDXL'],
            'int': '--upload-concurrency',
            'multi': (['--file', 'a.safetensors', '--file', 'b.safetensors'], ['a.safetensors', 'b.safetensors'], 3, 'out'),
        },
        'model-repost': {'target': 'https://huggingface.co/a/b', 'int': '--concurrency'},
    }


class EveryCommandTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        for name in ('a.png', 'b.png'):
            (self.tmp / name).write_bytes(PNG)
        for name in ('a.safetensors', 'b.safetensors'):
            (self.tmp / name).write_bytes(b'weights')
        self.specs = _specs(self.tmp)

    def _argv(self, command: str, spec: dict, *extra: str) -> list[str]:
        target = [spec['target']] if spec.get('target') else []
        return [command, *spec.get('pre', []), *target, *spec.get('argv', []), *extra]

    def _refused(self, argv: list[str]) -> None:
        net = _net()
        result = run_cli(argv, net, cwd=self.tmp)
        self.assertEqual(result.code, 2, result.err[-300:])
        self.assertEqual(net.requests, [])
        result.popen.assert_not_called()

    def test_the_table_covers_every_command(self) -> None:
        self.assertEqual(set(self.specs), cli_commands())

    def test_unknown_option_exits_2(self) -> None:
        for command, spec in self.specs.items():
            with self.subTest(command=command):
                self._refused(self._argv(command, spec, '--no-such-option'))

    def test_bad_integer_exits_2(self) -> None:
        for command, spec in self.specs.items():
            if spec.get('int'):
                with self.subTest(command=command):
                    self._refused(self._argv(command, spec, spec['int'], 'abc'))

    def test_repeated_multi_value_flag_keeps_every_value(self) -> None:
        for command, spec in self.specs.items():
            if spec.get('multi'):
                extra, values, expected_code, sink = spec['multi']
                with self.subTest(command=command):
                    net = _net()
                    result = run_cli(self._argv(command, spec, *extra), net, cwd=self.tmp)
                    self.assertEqual(result.code, expected_code, result.err[-300:])
                    self.assertNotIn('usage:', result.err)
                    haystack = result.out if sink == 'out' else json.dumps(net.requests)
                    for value in values:
                        self.assertIn(value, haystack)

    def test_target_after_the_options_is_found(self) -> None:
        for command, spec in self.specs.items():
            if spec.get('target'):
                with self.subTest(command=command):
                    net = _net()
                    argv = [command, *spec.get('pre', []), '--api-key', 'offline-test-key', *spec.get('argv', []), spec['target']]
                    result = run_cli(argv, net, cwd=self.tmp)
                    self.assertNotIn('usage:', result.err)
                    self.assertIn(result.code, (0, 1, 2, 3))
                    if command == 'batch-status':
                        self.assertEqual(result.code, 0, result.err)
                        self.assertIn('probe-task', result.out)
                    elif command == 'model-repost':
                        self.assertEqual(result.code, 3, result.err)
                        self.assertIn(spec['target'], result.out)
                    else:
                        logged = [(m, u, '<bytes>' if isinstance(b, bytes) else b) for m, u, b in net.requests]
                        self.assertIn(spec.get('found', spec['target']), json.dumps(logged) + result.out)

    def test_browse_refuses_run_options_and_non_utf8_file_exits_2(self) -> None:
        net = _net()
        res_opt = run_cli(['browse', '--prompt', 'x', '--image', 'y'], net)
        self.assertEqual(res_opt.code, 2)
        self.assertEqual(net.requests, [])

        intro = self.tmp / 'intro.txt'
        intro.write_bytes(b'caf\xe9')
        net_utf = _net()
        res_utf = run_cli(['model-publish', '-n', 'm', '-t', 'LoRA', '--intro-path', str(intro)], net_utf)
        self.assertEqual(res_utf.code, 2)
        self.assertEqual(net_utf.requests, [])
        self.assertNotIn('Traceback', res_utf.err)


class OptionsBeforeTargetTest(unittest.TestCase):
    OPTS_FIRST = ['--api-key', 'sk-x', '--reply-format', 'json']

    def _assert_bearer_and_target(self, net: FakeNet, target: str) -> None:
        self.assertTrue(net.requests)
        api_indices = [i for i, (_m, u, _b) in enumerate(net.requests) if 'bizyair.ai' in u]
        self.assertTrue(api_indices)
        for i in api_indices:
            self.assertEqual(net.header(i, 'Authorization'), 'Bearer sk-x')
        for _m, url, _b in net.requests:
            self.assertNotIn('sk-x', url)
        self.assertTrue(any(target in url for url in net.urls()), net.urls())

    def test_positional_commands_send_bearer_only_and_reach_target(self) -> None:
        cases = (
            (['model-detail', *self.OPTS_FIRST, '123'], {'https://meta.bizyair.ai/v1/bizy_models/123/detail': envelope({'id': 123, 'name': 'M', 'versions': []})}, '/123/detail'),
            (['gallery-detail', *self.OPTS_FIRST, '456'], {'https://meta.bizyair.ai/v1/creations/456/detail': envelope({'id': 456, 'name': 'W'})}, '/456/detail'),
            (['gallery-like', *self.OPTS_FIRST, '789'], {'https://meta.bizyair.ai/v1/creations/789/like': envelope({})}, '/789/like'),
            (['status', *self.OPTS_FIRST, 'r1'], {'https://api.bizyair.ai/v1/webapp/task/openapi/r1': envelope({'status': 'Success'})}, '/r1'),
            (['outputs', *self.OPTS_FIRST, 'r1'], {'https://api.bizyair.ai/v1/webapp/task/openapi/r1/outputs': envelope({'request_id': 'r1', 'status': 'Success', 'outputs': []})}, '/r1/outputs'),
        )
        for argv, routes, expected_path in cases:
            with self.subTest(command=argv[0]):
                net = FakeNet(routes)
                result = run_cli(argv, net, env={'BIZYAIR_API_KEY': None})
                self.assertEqual(result.code, 0, result.err)
                self._assert_bearer_and_target(net, expected_path)

    def test_upload_with_options_before_file(self) -> None:
        routes = {
            'https://api.bizyair.ai/v1/upload/token': envelope({
                'file': {'object_key': 'in/a.png', 'access_key_id': 'ak', 'access_key_secret': 'sk', 'security_token': 'st'},
                'storage': {'bucket': 'b', 'endpoint': 'oss-cn.aliyuncs.com'},
            }),
            'https://b.oss-cn.aliyuncs.com/in/a.png': (200, b''),
            'https://meta.bizyair.ai/v1/input_resource/commit': envelope({'url': 'https://storage.bizyair.ai/in/a.png'}),
        }
        net = FakeNet(routes)
        with tempfile.TemporaryDirectory() as tmp:
            pic = Path(tmp) / 'a.png'
            pic.write_bytes(PNG)
            result = run_cli(['upload', *self.OPTS_FIRST, str(pic)], net, env={'BIZYAIR_API_KEY': None})
        self.assertEqual(result.code, 0, result.err)
        self._assert_bearer_and_target(net, 'file_name=a.png')
        self.assertIn('https://storage.bizyair.ai/in/a.png', result.out)


class TargetRoutingTest(unittest.TestCase):
    def test_table_link_kind_by_command(self) -> None:
        for command, accepted in EXPECTED_TARGETS.items():
            for kind, raw in TARGETS.items():
                with self.subTest(command=command, kind=kind):
                    net = FakeNet()
                    result = run_cli([command, raw], net)
                    refused = 'WRONG_TARGET_KIND' in result.err or 'INVALID_TARGET' in result.err
                    if kind in accepted:
                        self.assertFalse(refused, result.err)
                    else:
                        self.assertTrue(refused, result.err)
                        self.assertEqual(result.code, 2)
                        self.assertEqual(net.requests, [])

    def test_url_variants_and_malformed_targets_via_cli(self) -> None:
        net_creation = FakeNet({'https://meta.bizyair.ai/v1/creations/9/detail': envelope({'id': 9, 'name': 'W'})})
        res_creation = run_cli(['gallery-detail', 'www.bizyair.ai/creation/9'], net_creation)
        self.assertEqual(res_creation.code, 0, res_creation.err)
        self.assertTrue(any('/creations/9/detail' in u for u in net_creation.urls()))

        net_app = FakeNet({'https://meta.bizyair.ai/v1/webapp/37774/detail': envelope({'id': 37774, 'name': 'App', 'input_nodes': []})})
        res_app = run_cli(['prefill', f'{SITE}/community/app/37774?x=1#top'], net_app)
        self.assertEqual(res_app.code, 0, res_app.err)
        self.assertTrue(any('/webapp/37774/detail' in u for u in net_app.urls()))

        for bad in (
            f'{SITE}/tasks/abc', f'{SITE}/community/app/abc', f'{SITE}/community/app/1/2',
            'https://example.com/community/app/1', f'{SITE}/foo?id=5', 'two words', '',
            f'{SITE}/community/models/other/5',
        ):
            with self.subTest(raw=bad):
                net = FakeNet()
                res = run_cli(['info', bad], net)
                self.assertEqual(res.code, 2)
                self.assertEqual(net.requests, [])

    def test_wrong_kind_refusal_names_right_command_and_never_writes(self) -> None:
        refusal = run_cli(['gallery-like', TARGETS['app']], FakeNet())
        self.assertEqual(refusal.code, 2)
        self.assertIn('info', refusal.err)

        net_run = FakeNet([(lambda m, u: True, (200, {'data': {}}))])
        res_run = run_cli(['run', TARGETS['creation'], '--confirm-run'], net_run)
        self.assertEqual(res_run.code, 2, res_run.err)
        self.assertEqual([r for r in net_run.requests if r[0] in WRITES], [])
        self.assertEqual(net_run.requests, [])

        net_like = FakeNet([(lambda m, u: m == 'PUT' and u.endswith('/creations/123456/like'), (200, {'data': {}}))])
        res_like = run_cli(['gallery-like', TARGETS['creation']], net_like)
        self.assertEqual(res_like.code, 0, res_like.err)
        self.assertEqual([(m, u.rsplit('/v1', 1)[-1]) for m, u, _ in net_like.requests], [('PUT', '/creations/123456/like')])


class _PagedNet:
    def __init__(self, total: int, cap: int) -> None:
        self.total, self.cap = total, cap
        self.requests: list[tuple[str, str, object]] = []

    def __call__(self, req, timeout=None):
        url, method = req.full_url, req.get_method()
        body = json.loads(req.data) if req.data else None
        self.requests.append((method, url, body))
        query = {
            **urllib.parse.parse_qs(urllib.parse.urlparse(url).query),
            **{k: [v] for k, v in (body or {}).items() if k in ('current', 'page_size')},
        }
        size = min(int(query.get('page_size', ['0'])[0]), self.cap)
        start = (int(query.get('current', ['1'])[0]) - 1) * size
        rows = [
            {
                'id': n,
                'name': f'row {n}',
                'type': 'Workflow',
                'endpoint': f'vendor/model-{n}',
                'versions': [{'id': 100000 + n}],
                'total_amount': n,
                'created_at': f'2026-01-01T00:00:{n:04d}Z',
            }
            for n in range(start + 1, min(start + size, self.total) + 1)
        ]
        data = {'list': rows, 'notifications': rows, 'outputs': rows, 'total': self.total, 'id': 'u1', 'nick_name': 'me'}
        return FakeResp(json.dumps({'code': 20000, 'data': data}).encode('utf-8'), url=url)


def _row_identity(item: dict) -> str:
    for key in ('endpoint', 'output_id', 'id', 'bizy_model_id', 'version_id', 'name'):
        if item.get(key) is not None:
            return str(item[key])
    return json.dumps(item, sort_keys=True)


PAGED_LISTS = {
    'models': (['models'], lambda p: p['results']),
    'browse': (['browse'], lambda p: p['results']),
    'search': (['search', 'flux'], lambda p: p['candidates']),
    'pick-image': (['pick-image', 'flux'], lambda p: p['candidates']),
    'pick-video': (['pick-video', 'flux'], lambda p: p['candidates']),
    'search-workflows': (['search-workflows', 'flux'], lambda p: p['results']),
    'modelzoo-list': (['modelzoo-list'], lambda p: p['results']),
    'pick-modelzoo-image': (['pick-modelzoo-image', 'flux'], lambda p: p['candidates']),
    'pick-modelzoo-video': (['pick-modelzoo-video', 'flux'], lambda p: p['candidates']),
    'gallery': (['gallery'], lambda p: p['results']),
    'gallery-search': (['gallery-search', 'flux'], lambda p: p['results']),
    'gallery-app-works': (['gallery-app-works', '57883'], lambda p: p['results']),
    'notifications': (['notifications'], lambda p: p['results']),
    'credits': (['credits'], lambda p: p['credits']['items']),
    'my-profile published': (['my-profile', 'published', '--kind', 'creation'], lambda p: p['results']),
    'my-profile forked': (['my-profile', 'forked', '--kind', 'workflow'], lambda p: p['results']),
    'my-profile generated': (['my-profile', 'generated'], lambda p: p['results']),
}


class PagingContractTest(unittest.TestCase):
    def test_every_list_returns_unique_rows_up_to_min_of_limit_and_total(self) -> None:
        for cap in (20, 50):
            for total in (35, 130):
                for limit in (50, 120):
                    for name, (argv, extract_rows) in PAGED_LISTS.items():
                        with self.subTest(command=name, cap=cap, total=total, limit=limit):
                            result = run_cli([*argv, '--limit', str(limit), '--reply-format', 'json'], _PagedNet(total, cap))
                            self.assertEqual(result.code, 0, result.err[-400:])
                            rows = extract_rows(json.loads(result.out))
                            expected = min(limit, total)
                            self.assertEqual(len(rows), expected)
                            self.assertEqual(len({_row_identity(r) for r in rows}), expected)

    def test_page_size_is_rejected_without_any_request(self) -> None:
        for name, (argv, _) in PAGED_LISTS.items():
            with self.subTest(command=name):
                net = _PagedNet(10, 20)
                result = run_cli([*argv, '--page-size', '10'], net)
                self.assertEqual(result.code, 2)
                self.assertEqual(net.requests, [])


class HttpAndExitContractTest(unittest.TestCase):
    def test_download_sends_skill_user_agent_and_model_types_repeat_query_keys(self) -> None:
        net_dl = FakeNet(outputs_routes({'req-1': [('a.png', PNG)]}))
        with tempfile.TemporaryDirectory() as tmp:
            res_dl = run_cli(['outputs', 'req-1', '-o', tmp], net_dl)
        self.assertEqual(res_dl.code, 0, res_dl.err)
        download_idx = next(i for i, (_m, u, _b) in enumerate(net_dl.requests) if u.endswith('/a.png'))
        self.assertTrue((net_dl.header(download_idx, 'User-agent') or '').startswith('BizyAir-Skill/'))

        net_q = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/community': envelope({'list': [], 'total': 0})})
        res_q = run_cli(['models', '--type', 'Application,Workflow'], net_q)
        self.assertEqual(res_q.code, 0, res_q.err)
        parsed = urllib.parse.urlparse(net_q.urls()[0])
        self.assertEqual(urllib.parse.parse_qs(parsed.query)['model_types'], ['Application', 'Workflow'])

    def test_lang_header_and_host_override_apply_on_outbound_requests(self) -> None:
        net_en = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/community': envelope({'list': [], 'total': 0})})
        res_en = run_cli(['models'], net_en)
        self.assertEqual(res_en.code, 0, res_en.err)
        self.assertEqual(net_en.header(0, 'Lang'), 'en')

        net_zh = FakeNet({'https://meta.example.test/v1/bizy_models/community': envelope({'list': [], 'total': 0})})
        res_zh = run_cli(['models'], net_zh, env={'BIZYAIR_LANG': 'zh', 'BIZYAIR_META_HOST': 'https://meta.example.test'})
        self.assertEqual(res_zh.code, 0, res_zh.err)
        self.assertEqual(net_zh.header(0, 'Lang'), 'zh')
        self.assertTrue(net_zh.urls()[0].startswith('https://meta.example.test/'))

        net_wallet = FakeNet({'https://api.bizyair.ai/v1/wallet': envelope({'recharge_balance_amount': 100, 'gift_balance_amount': 0})})
        res_wallet = run_cli(['wallet'], net_wallet, env={'BIZYAIR_META_HOST': 'https://meta.example.test'})
        self.assertEqual(res_wallet.code, 0, res_wallet.err)
        self.assertTrue(net_wallet.urls()[0].startswith('https://api.bizyair.ai/'))

    def test_remote_failure_local_validation_and_auth_exit_codes(self) -> None:
        res_500 = run_cli(['browse', '--modality', 'Application', '--sort', 'Recently'], FakeNet([(lambda _m, _u: True, (500, {'message': 'boom'}))]))
        self.assertEqual(res_500.code, 1)
        self.assertIn('REMOTE_REQUEST_FAILED', res_500.err)

        res_ok = run_cli(
            ['browse', '--modality', 'Application', '--sort', 'Recently', '--reply-format', 'json'],
            FakeNet([(lambda _m, u: '/bizy_models/community' in u, (200, envelope({'list': [], 'total': 0})))]),
        )
        self.assertEqual(res_ok.code, 0, res_ok.err)
        self.assertEqual(json.loads(res_ok.out)['query']['sort'], 'Recently')

        res_503 = run_cli(['pick-image', 'cyberpunk', '--sort', 'Recently', '--limit', '1'], FakeNet([(lambda _m, _u: True, (503, {'message': 'unavailable'}))]))
        self.assertEqual(res_503.code, 1)
        self.assertIn('REMOTE_REQUEST_FAILED', res_503.err)

        for argv in (
            ['browse', '--sort', 'Trending'],
            ['browse', '--modality', 'Bogus'],
            ['browse', '--limit', '0'],
            ['search', 'flux', '--limit', '0'],
            ['gallery', '--limit', '-1'],
            ['modelzoo-list', '--limit', '-1'],
        ):
            with self.subTest(argv=argv):
                net = FakeNet()
                res = run_cli(argv, net)
                self.assertEqual(res.code, 2)
                self.assertEqual(net.requests, [])

        for argv in (['info', '56747'], ['download-workflow', '56747']):
            with self.subTest(auth_argv=argv):
                res = run_cli(argv, FakeNet([(lambda _m, _u: True, (401, {'message': 'Api key is invalid'}))]))
                self.assertEqual(res.code, 1)
                self.assertEqual(json.loads(res.err)['error'], 'AUTH_FAILED')

        res_missing = run_cli(
            ['info', '56747'],
            FakeNet([(lambda _m, u: '/bizy_models/community' in u or '/bizy_models/official' in u, (200, envelope({'list': [], 'total': 0})))]),
        )
        self.assertEqual(res_missing.code, 2)


if __name__ == '__main__':
    unittest.main()
