from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import PNG, FakeNet, envelope, run_cli  # noqa: E402

P4_BYTES = bytes((i * 13) % 253 for i in range(4096))
P4_SIGN = 'b1feb9d67a33a90c316061c0a469b790ff113fc908f667fc8b4e17c38ba8ace6'
P4_MD5_B64 = '/x6yyWxySYslabTKdblWjQ=='


class _FakeOssResponse:
    def __init__(self, status: int, headers: dict[str, str], body: bytes) -> None:
        self.status = status
        self._headers = list(headers.items())
        self._body = body

    def read(self) -> bytes:
        return self._body

    def getheaders(self) -> list[tuple[str, str]]:
        return list(self._headers)


class _FakeOssServer:
    def __init__(self, handler) -> None:
        self.handler = handler
        self.requests: list[dict] = []

    def connection_factory(self, host: str, timeout: int = 0):
        server = self

        class _Conn:
            def __init__(self) -> None:
                self.host = host
                self.method = ''
                self.path = ''
                self.headers: dict[str, str] = {}
                self.chunks: list[bytes] = []

            def putrequest(self, method: str, path: str) -> None:
                self.method = method
                self.path = path

            def putheader(self, key: str, value: str) -> None:
                self.headers[key.lower()] = value

            def endheaders(self) -> None:
                pass

            def send(self, data: bytes) -> None:
                self.chunks.append(bytes(data))

            def getresponse(self) -> _FakeOssResponse:
                record = {
                    'host': self.host,
                    'method': self.method,
                    'path': self.path,
                    'headers': dict(self.headers),
                    'body': b''.join(self.chunks),
                }
                server.requests.append(record)
                status, resp_headers, resp_body = server.handler(record)
                raw = resp_body if isinstance(resp_body, bytes) else resp_body.encode('utf-8')
                return _FakeOssResponse(status, resp_headers, raw)

            def close(self) -> None:
                pass

        return _Conn()


def _default_oss_handler(upload_id: str = 'U1'):
    def handle(req: dict):
        if req['method'] == 'POST' and req['path'].endswith('?uploads'):
            return 200, {}, f'<InitiateMultipartUploadResult><UploadId>{upload_id}</UploadId></InitiateMultipartUploadResult>'
        if req['method'] == 'PUT' and 'partNumber=' in req['path']:
            part_no = req['path'].split('partNumber=', 1)[1].split('&', 1)[0]
            return 200, {'ETag': f'"etag{part_no}"'}, ''
        if req['method'] == 'POST' and f'uploadId={upload_id}' in req['path']:
            return 200, {}, '<CompleteMultipartUploadResult/>'
        return 404, {}, '<Error><Code>NotFound</Code></Error>'

    return handle


def _publish_routes(
    *,
    object_key: str = 'temp/probe',
    sts_token: str = 'sts-old',
    token_fn=None,
    commit_status: int = 200,
    create_status: int = 200,
) -> list:
    def _token(_m: str, _u: str, _b):
        if token_fn is not None:
            return token_fn()
        return 200, envelope({
            'file': {'object_key': object_key, 'access_key_id': 'ak', 'access_key_secret': 'sk', 'security_token': sts_token},
            'storage': {'bucket': 'bucket', 'endpoint': 'oss.example.com'},
        })

    return [
        (lambda m, u: m == 'GET' and '/v1/dict' in u, (200, envelope({'base_models': ['FLUX.1 D', 'SDXL']}))),
        (lambda m, u: m == 'GET' and '/bizy_models/exists' in u, (404, {'message': 'not found'})),
        (lambda m, u: m == 'GET' and '/v1/files/' in u, _token),
        (lambda m, u: m == 'POST' and u.endswith('/v1/files'), (commit_status, envelope({'file': {'object_key': object_key}}) if commit_status == 200 else {'message': 'commit failed'})),
        (lambda m, u: m == 'POST' and u.endswith('/v1/bizy_models'), (create_status, envelope({'id': 99, 'name': 'probe', 'type': 'LoRA'}) if create_status == 200 else {'message': 'create failed'})),
        (lambda m, u: m == 'GET' and '/upload/token' in u, (200, envelope({
            'file': {'object_key': 'covers/c.png', 'access_key_id': 'ak', 'access_key_secret': 'sk', 'security_token': 'st'},
            'storage': {'bucket': 'bk', 'endpoint': 'oss.cover.test'},
        }))),
        (lambda m, u: m == 'PUT' and 'oss.cover.test' in u, (200, b'')),
        (lambda m, u: m == 'POST' and '/input_resource/commit' in u, (200, envelope({'url': 'https://cdn.test/c.png'}))),
    ]


class PublishValidationAndGateTest(unittest.TestCase):
    def _file(self, tmp: str, name: str = 'a.safetensors', data: bytes = b'1234') -> str:
        path = Path(tmp) / name
        path.write_bytes(data)
        return str(path)

    def _cover(self, tmp: str, name: str = 'cover.png') -> str:
        path = Path(tmp) / name
        path.write_bytes(PNG)
        return str(path)

    def test_invalid_inputs_exit_2_without_network(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ok_file = self._file(tmp)
            ok_cov = self._cover(tmp)
            cases = (
                ['model-publish', '-n', 'x', '-t', 'Nope', '-p', ok_file, '-b', 'FLUX.1 D', '-cover', ok_cov],
                ['model-publish', '-n', 'x', '-t', 'Workflow', '-p', ok_file, '-b', 'FLUX.1 D', '-cover', ok_cov],
                ['model-publish', '-n', 'x', '-t', 'Application', '-p', ok_file, '-b', 'FLUX.1 D', '-cover', ok_cov],
                ['model-publish', '-n', 'x', '-t', 'LoRA', '-p', self._file(tmp, 'a.exe'), '-b', 'FLUX.1 D', '-cover', ok_cov],
                [
                    'model-publish', '-n', 'x', '-t', 'LoRA',
                    '-p', ok_file, '-p', self._file(tmp, 'b.safetensors'), '-p', self._file(tmp, 'c.safetensors'),
                    '-b', 'FLUX.1 D', '-v', 'v1.0', '-v', 'v2.0', '-cover', ok_cov,
                ],
                ['model-publish', '--name', 'n', '--type', 'UNet', '--file', ok_file, '--base-model', 'SDXL', '--upload-concurrency', '9'],
            )
            for argv in cases:
                with self.subTest(argv=argv):
                    net = FakeNet()
                    res = run_cli(argv, net)
                    self.assertEqual(res.code, 2, res.err)
                    self.assertEqual(net.requests, [])

    def test_gate_returns_3_for_aligned_versions_over_5gb_and_valid_upload_flags(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            a = self._file(tmp, 'a.safetensors')
            b = self._file(tmp, 'b.safetensors')
            cov = self._cover(tmp, 'c.jpg')
            net = FakeNet()
            res = run_cli(
                [
                    'model-publish', '-n', 'm', '-t', 'LoRA',
                    '-p', a, '-p', b, '-b', 'FLUX.1 D', '-cover', cov,
                    '-i', 'one', '-i', 'two', '--public',
                    '--upload-concurrency', '5', '--restart-upload',
                ],
                net,
            )
            self.assertEqual(res.code, 3, res.err)
            self.assertEqual(net.requests, [])
            versions = json.loads(res.out)['request_body']['versions']
            self.assertEqual([v['file'] for v in versions], [str(Path(a).resolve()), str(Path(b).resolve())])
            self.assertEqual([v['base_model'] for v in versions], ['FLUX.1 D', 'FLUX.1 D'])
            self.assertEqual([v['cover'] for v in versions], [str(Path(cov).resolve()), str(Path(cov).resolve())])
            self.assertTrue(all(v['public'] for v in versions))

            big = Path(tmp) / 'big.safetensors'
            with open(big, 'wb') as handle:
                handle.truncate(6 * 1024 ** 3)
            net_big = FakeNet()
            res_big = run_cli(['model-publish', '--name', 'probe', '--type', 'UNet', '--file', str(big), '--base-model', 'Z-Image'], net_big)
            self.assertEqual(res_big.code, 3, res_big.err)
            self.assertEqual(net_big.requests, [])
            self.assertEqual(json.loads(res_big.out)['request_body']['versions'][0]['file_size'], 6 * 1024 ** 3)


class PublishPreUploadErrorsTest(unittest.TestCase):
    def _argv(self, tmp: str, *extra: str) -> list[str]:
        model = Path(tmp) / 'm.safetensors'
        model.write_bytes(b'x' * 16)
        return ['model-publish', '-n', 'my-model', '-t', 'LoRA', '-p', str(model), '-b', 'FLUX.1 D', *extra]

    def test_failed_dict_or_exists_lookup_stops_before_upload(self) -> None:
        dict_500 = {'https://meta.bizyair.ai/v1/dict': (500, {'message': 'boom'})}
        exists_500 = {
            'https://meta.bizyair.ai/v1/dict': envelope({'base_models': ['FLUX.1 D']}),
            'https://meta.bizyair.ai/v1/bizy_models/exists': (500, {'message': 'boom'}),
        }
        with tempfile.TemporaryDirectory() as tmp:
            for routes in (dict_500, exists_500):
                for flag in ('--dry-run', '--confirm-publish'):
                    with self.subTest(flag=flag, keys=sorted(routes)):
                        net = FakeNet(routes)
                        res = run_cli(self._argv(tmp, flag), net)
                        self.assertEqual(res.code, 1)
                        self.assertIn('REMOTE_REQUEST_FAILED', res.err)
                        self.assertFalse(any('/v1/files' in u or u.endswith('/v1/bizy_models') for u in net.urls()))
                        if flag == '--dry-run':
                            self.assertEqual(res.out, '')

            net_404 = FakeNet({
                'https://meta.bizyair.ai/v1/dict': envelope({'base_models': ['FLUX.1 D']}),
                'https://meta.bizyair.ai/v1/bizy_models/exists': (404, {'message': 'not found'}),
            })
            res_404 = run_cli(self._argv(tmp, '--dry-run'), net_404)
            self.assertEqual(res_404.code, 0, res_404.err)
            self.assertIs(json.loads(res_404.out)['name_exists'], False)

    def test_duplicate_name_stops_before_upload_or_create(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/dict': envelope({'base_models': ['FLUX.1 D']}),
            'https://meta.bizyair.ai/v1/bizy_models/exists': envelope({'exists': True}),
        }
        net = FakeNet(routes)
        with tempfile.TemporaryDirectory() as tmp:
            res = run_cli(self._argv(tmp, '--confirm-publish'), net)
        self.assertEqual(res.code, 1)
        self.assertTrue(any('/bizy_models/exists' in u for u in net.urls()))
        self.assertNotIn('REMOTE_REQUEST_FAILED', res.err)
        self.assertIn('already exists', (res.out + res.err).lower())
        self.assertFalse(any('/v1/files' in u or u.endswith('/v1/bizy_models') for u in net.urls()))


class PublishUploadAndMultipartTest(unittest.TestCase):
    def test_confirm_publish_sends_wire_checksums_uploads_auto_cover_png_and_commits_key(self) -> None:
        server = _FakeOssServer(_default_oss_handler('U-p4'))
        net = FakeNet(_publish_routes(object_key='temp/p4-key'))
        with tempfile.TemporaryDirectory() as tmp:
            model = Path(tmp) / 'p4.safetensors'
            model.write_bytes(P4_BYTES)
            res = run_cli(
                ['model-publish', '-n', 'probe', '-t', 'LoRA', '-p', str(model), '-b', 'FLUX.1 D', '--confirm-publish'],
                net,
                patches=(mock.patch('http.client.HTTPSConnection', side_effect=server.connection_factory),),
            )
        self.assertEqual(res.code, 0, res.err)
        self.assertTrue(any(P4_SIGN in u for u in net.urls()), net.urls())
        commits = [body for m, u, body in net.requests if m == 'POST' and u.endswith('/v1/files')]
        self.assertEqual(len(commits), 1)
        self.assertEqual(commits[0]['object_key'], 'temp/p4-key')
        self.assertEqual(commits[0]['md5_hash'], P4_MD5_B64)
        created = [body for m, u, body in net.requests if m == 'POST' and u.endswith('/v1/bizy_models')]
        self.assertEqual([v['path'] for v in created[0]['versions']], ['p4.safetensors'])

        uploaded_model_bytes = b''.join(r['body'] for r in server.requests if r['method'] == 'PUT')
        self.assertEqual(uploaded_model_bytes, P4_BYTES)

        cover_puts = [body for m, u, body in net.requests if m == 'PUT' and 'oss.cover.test' in u]
        self.assertEqual(len(cover_puts), 1)
        self.assertIsInstance(cover_puts[0], bytes)
        self.assertTrue(cover_puts[0].startswith(b'\x89PNG\r\n\x1a\n'))

    def test_unreadable_model_file_reports_reason_and_file_name(self) -> None:
        net = FakeNet(_publish_routes())
        with tempfile.TemporaryDirectory() as tmp:
            model = Path(tmp) / 'p4.safetensors'
            model.write_bytes(P4_BYTES)
            model.chmod(0)
            res = run_cli(
                ['model-publish', '-n', 'probe', '-t', 'LoRA', '-p', str(model), '-b', 'FLUX.1 D', '--confirm-publish'],
                net,
            )
            payload = json.loads(res.out)
            self.assertEqual((res.code, payload['ok'], payload['error']), (1, False, 'PUBLISH_FAILED'))
            self.assertIn('p4.safetensors', payload['message'])
            self.assertNotIn(tmp, payload['message'])
        self.assertFalse(any('/v1/files' in u or u.endswith('/v1/bizy_models') for u in net.urls()))

    def test_resume_from_real_interrupted_upload_and_restart_flag(self) -> None:
        size = 16 * 1024 * 1024 + 7
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as state_dir:
            model = Path(tmp) / 'big.safetensors'
            model.write_bytes(b'x' * size)
            cov = Path(tmp) / 'c.png'
            cov.write_bytes(PNG)
            base_argv = ['model-publish', '-n', 'probe', '-t', 'LoRA', '-p', str(model), '-b', 'SDXL', '-cover', str(cov), '--upload-concurrency', '1', '--confirm-publish']

            base_h = _default_oss_handler('U-res')

            def fail_part2(req: dict):
                if req['method'] == 'PUT' and 'partNumber=2' in req['path']:
                    return 500, {}, '<Error><Code>InternalError</Code></Error>'
                return base_h(req)

            server1 = _FakeOssServer(fail_part2)
            r1 = run_cli(
                base_argv,
                FakeNet(_publish_routes(object_key='temp/original-key')),
                env={'BIZYAIR_STATE_DIR': state_dir},
                patches=(mock.patch('http.client.HTTPSConnection', side_effect=server1.connection_factory),),
            )
            self.assertEqual(r1.code, 1)

            server2 = _FakeOssServer(base_h)
            net2 = FakeNet(_publish_routes(object_key='temp/rotated-key'))
            r2 = run_cli(
                base_argv,
                net2,
                env={'BIZYAIR_STATE_DIR': state_dir},
                patches=(mock.patch('http.client.HTTPSConnection', side_effect=server2.connection_factory),),
            )
            self.assertEqual(r2.code, 0, r2.err)
            self.assertEqual([r['path'] for r in server2.requests if r['path'].endswith('?uploads')], [])
            puts2 = [r['path'] for r in server2.requests if r['method'] == 'PUT']
            self.assertEqual(puts2, ['/temp/original-key?partNumber=2&uploadId=U-res'])
            commits2 = [body for m, u, body in net2.requests if m == 'POST' and u.endswith('/v1/files')]
            self.assertEqual(commits2[0]['object_key'], 'temp/original-key')

            small = Path(tmp) / 'small.safetensors'
            small.write_bytes(b'z' * 2048)
            small_argv = ['model-publish', '-n', 'probe', '-t', 'LoRA', '-p', str(small), '-b', 'SDXL', '-cover', str(cov), '--upload-concurrency', '1', '--confirm-publish']
            server3 = _FakeOssServer(_default_oss_handler('U-old'))
            r3 = run_cli(
                small_argv,
                FakeNet(_publish_routes(object_key='temp/old-key', commit_status=500)),
                env={'BIZYAIR_STATE_DIR': state_dir},
                patches=(mock.patch('http.client.HTTPSConnection', side_effect=server3.connection_factory),),
            )
            self.assertEqual(r3.code, 1)

            server4 = _FakeOssServer(_default_oss_handler('U-fresh'))
            r4 = run_cli(
                [*small_argv, '--restart-upload'],
                FakeNet(_publish_routes(object_key='temp/fresh-key')),
                env={'BIZYAIR_STATE_DIR': state_dir},
                patches=(mock.patch('http.client.HTTPSConnection', side_effect=server4.connection_factory),),
            )
            self.assertEqual(r4.code, 0, r4.err)
            self.assertTrue(any(r['path'] == '/temp/fresh-key?uploads' for r in server4.requests))

    def test_completed_checkpoint_skips_oss_and_handles_403_refresh_and_503_retry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as state_dir:
            model = Path(tmp) / 'm.safetensors'
            model.write_bytes(b'w' * 2048)
            cov = Path(tmp) / 'c.png'
            cov.write_bytes(PNG)
            argv = ['model-publish', '-n', 'probe', '-t', 'LoRA', '-p', str(model), '-b', 'SDXL', '-cover', str(cov), '--upload-concurrency', '1', '--confirm-publish']

            server_a = _FakeOssServer(_default_oss_handler('U-done'))
            ra = run_cli(
                argv,
                FakeNet(_publish_routes(object_key='temp/done', commit_status=500)),
                env={'BIZYAIR_STATE_DIR': state_dir},
                patches=(mock.patch('http.client.HTTPSConnection', side_effect=server_a.connection_factory),),
            )
            self.assertEqual(ra.code, 1)

            server_b = _FakeOssServer(_default_oss_handler('U-unused'))
            rb = run_cli(
                argv,
                FakeNet(_publish_routes(object_key='temp/done')),
                env={'BIZYAIR_STATE_DIR': state_dir},
                patches=(mock.patch('http.client.HTTPSConnection', side_effect=server_b.connection_factory),),
            )
            self.assertEqual(rb.code, 0, rb.err)
            self.assertEqual(server_b.requests, [])

            tokens = iter([
                (200, envelope({'file': {'object_key': 'temp/k1', 'access_key_id': 'ak', 'access_key_secret': 'sk', 'security_token': 'sts-old'}, 'storage': {'bucket': 'bucket', 'endpoint': 'oss.example.com'}})),
                (200, envelope({'file': {'object_key': 'temp/k-rot', 'access_key_id': 'ak2', 'access_key_secret': 'sk2', 'security_token': 'sts-fresh'}, 'storage': {'bucket': 'bucket', 'endpoint': 'oss.example.com'}})),
            ])
            base_exp = _default_oss_handler('U-exp')
            attempts = {'503': 0}

            def handle_retry(req: dict):
                if req['method'] == 'PUT' and req['headers'].get('x-oss-security-token') == 'sts-old':
                    return 403, {}, '<Error><Code>SecurityTokenExpired</Code></Error>'
                if req['method'] == 'PUT' and attempts['503'] == 0:
                    attempts['503'] += 1
                    return 503, {}, '<Error><Code>ServiceUnavailable</Code></Error>'
                return base_exp(req)

            server_c = _FakeOssServer(handle_retry)
            net_c = FakeNet(_publish_routes(token_fn=lambda: next(tokens)))
            rc = run_cli(
                argv,
                net_c,
                env={'BIZYAIR_STATE_DIR': state_dir},
                patches=(mock.patch('http.client.HTTPSConnection', side_effect=server_c.connection_factory),),
            )
            self.assertEqual(rc.code, 0, rc.err)
            puts_c = [r for r in server_c.requests if r['method'] == 'PUT']
            self.assertEqual(len(puts_c), 3)
            self.assertEqual(puts_c[0]['headers']['x-oss-security-token'], 'sts-old')
            self.assertEqual(puts_c[-1]['headers']['x-oss-security-token'], 'sts-fresh')
            self.assertEqual(puts_c[-1]['path'], '/temp/k1?partNumber=1&uploadId=U-exp')


if __name__ == '__main__':
    unittest.main()
