from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, run_cli  # noqa: E402
import api  # noqa: E402
import oss_multipart  # noqa: E402

TOKEN = {
    'file': {'object_key': 'temp/probe', 'access_key_id': 'ak', 'access_key_secret': 'sk', 'security_token': 'sts-old'},
    'storage': {'bucket': 'bucket', 'endpoint': 'oss.example.com'},
}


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
                body = b''.join(self.chunks)
                record = {
                    'host': self.host,
                    'method': self.method,
                    'path': self.path,
                    'headers': dict(self.headers),
                    'body': body,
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


class PartSizeTest(unittest.TestCase):
    def test_default_part_size(self) -> None:
        self.assertEqual(oss_multipart.part_size_for(12 * 1024 ** 3), 16 * 1024 ** 2)

    def test_large_file_grows_part_size_to_stay_under_part_limit(self) -> None:
        size = 400 * 1024 ** 3
        part = oss_multipart.part_size_for(size)
        self.assertGreater(part, 16 * 1024 ** 2)
        self.assertLessEqual((size + part - 1) // part, oss_multipart.MAX_PARTS)

    def test_never_below_oss_minimum(self) -> None:
        self.assertGreaterEqual(oss_multipart.part_size_for(1), oss_multipart.MIN_PART_SIZE)

    def test_part_size_capped(self) -> None:
        self.assertEqual(oss_multipart.part_size_for(10 ** 15), oss_multipart.MAX_PART_SIZE)


class CheckpointTest(unittest.TestCase):
    def test_roundtrip_and_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'cp.json'
            data = {
                'signature': 'abc', 'size': 10, 'mtime_ns': 5, 'object_key': 'temp/x',
                'upload_id': 'U1', 'part_size': 5, 'parts': {'1': '"etag1"'},
            }
            oss_multipart.save_checkpoint(path, data)
            loaded = oss_multipart.load_checkpoint(path, size=10, mtime_ns=5, object_key='temp/x')
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded['upload_id'], 'U1')
            self.assertIsNone(oss_multipart.load_checkpoint(path, size=11, mtime_ns=5, object_key='temp/x'))
            self.assertIsNone(oss_multipart.load_checkpoint(path, size=10, mtime_ns=6, object_key='temp/x'))
            self.assertIsNone(oss_multipart.load_checkpoint(path, size=10, mtime_ns=5, object_key='temp/y'))

    def test_corrupt_checkpoint_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'cp.json'
            path.write_text('{bad json', encoding='utf-8')
            self.assertIsNone(oss_multipart.load_checkpoint(path, size=1, mtime_ns=1, object_key='k'))


class UploadTest(unittest.TestCase):
    def _file(self, tmp: str, size: int) -> str:
        path = Path(tmp) / 'model.safetensors'
        with open(path, 'wb') as handle:
            handle.write(b'x' * size)
        return str(path)

    def test_uploads_missing_parts_and_completes(self) -> None:
        size = 20 * 1024 * 1024 + 7
        with tempfile.TemporaryDirectory() as tmp:
            path = self._file(tmp, size)
            server = _FakeOssServer(_default_oss_handler('U1'))
            progress: list[tuple[int, int]] = []
            with mock.patch('http.client.HTTPSConnection', side_effect=server.connection_factory):
                info = oss_multipart.upload_model_file(
                    path, TOKEN, concurrency=2, checkpoint_dir=tmp,
                    checkpoint_name='sign-1', progress=lambda d, t: progress.append((d, t)),
                )

            self.assertEqual(info['total_parts'], 2)
            self.assertEqual(info['resumed_parts'], 0)
            self.assertTrue(info['completed'])
            self.assertEqual(progress[-1], (size, size))

            puts = [r for r in server.requests if r['method'] == 'PUT']
            self.assertEqual(sorted(len(r['body']) for r in puts), [4 * 1024 * 1024 + 7, 16 * 1024 * 1024])
            completes = [r for r in server.requests if r['method'] == 'POST' and 'uploadId=U1' in r['path']]
            self.assertEqual(len(completes), 1)
            xml = completes[0]['body'].decode('utf-8')
            self.assertIn('<PartNumber>1</PartNumber><ETag>"etag1"</ETag>', xml)
            self.assertIn('<PartNumber>2</PartNumber><ETag>"etag2"</ETag>', xml)

            cp = Path(tmp) / 'model_uploads' / 'sign-1.json'
            self.assertTrue(cp.exists())
            self.assertTrue(json.loads(cp.read_text(encoding='utf-8'))['completed'])

    def test_resume_skips_parts_in_checkpoint_and_keeps_original_key(self) -> None:
        size = 20 * 1024 * 1024 + 7
        with tempfile.TemporaryDirectory() as tmp:
            path = self._file(tmp, size)
            stat = os.stat(path)
            cp = Path(tmp) / 'model_uploads' / 'sign-2.json'
            oss_multipart.save_checkpoint(cp, {
                'signature': 'sign-2', 'size': stat.st_size, 'mtime_ns': stat.st_mtime_ns,
                'object_key': 'temp/probe', 'upload_id': 'U2', 'part_size': 16 * 1024 * 1024,
                'parts': {'1': '"etag1"'},
                'access_key_id': 'ak', 'access_key_secret': 'sk', 'security_token': 'sts-old',
                'bucket': 'bucket', 'endpoint': 'oss.example.com', 'expiration': '2099-01-01T00:00:00Z',
            })
            server = _FakeOssServer(_default_oss_handler('U2'))
            rotated = dict(TOKEN, file=dict(TOKEN['file'], object_key='temp/rotated'))
            with mock.patch('http.client.HTTPSConnection', side_effect=server.connection_factory):
                info = oss_multipart.upload_model_file(
                    path, rotated, concurrency=1, checkpoint_dir=tmp, checkpoint_name='sign-2',
                )

            self.assertEqual([r['path'] for r in server.requests if r['path'].endswith('?uploads')], [])
            puts = [r for r in server.requests if r['method'] == 'PUT']
            self.assertEqual([r['path'] for r in puts], ['/temp/probe?partNumber=2&uploadId=U2'])
            complete_xml = [r for r in server.requests if r['method'] == 'POST'][0]['body'].decode('utf-8')
            self.assertIn('<PartNumber>1</PartNumber><ETag>"etag1"</ETag>', complete_xml)
            self.assertIn('<PartNumber>2</PartNumber><ETag>"etag2"</ETag>', complete_xml)
            self.assertEqual(info['object_key'], 'temp/probe')
            self.assertEqual(info['resumed_parts'], 1)
            self.assertTrue(info['completed'])

    def test_refreshes_expired_token_and_retries_part_upload(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self._file(tmp, 1024)
            base = _default_oss_handler('U-exp')
            refreshes = {'count': 0}

            def refresh():
                refreshes['count'] += 1
                return {
                    'file': {
                        'object_key': 'temp/rotated',
                        'access_key_id': 'ak-new',
                        'access_key_secret': 'sk-new',
                        'security_token': 'sts-fresh',
                    },
                    'storage': {'bucket': 'bucket', 'endpoint': 'oss.example.com'},
                }

            def handle(req: dict):
                if req['method'] == 'PUT' and req['headers'].get('x-oss-security-token') == 'sts-old':
                    return 403, {}, '<Error><Code>SecurityTokenExpired</Code></Error>'
                return base(req)

            server = _FakeOssServer(handle)
            with mock.patch('http.client.HTTPSConnection', side_effect=server.connection_factory), \
                    mock.patch('time.sleep'):
                info = oss_multipart.upload_model_file(
                    path, TOKEN, token_refresh=refresh, concurrency=1,
                    checkpoint_dir=tmp, checkpoint_name='sign-exp',
                )

            self.assertTrue(info['completed'])
            self.assertEqual(info['object_key'], 'temp/probe')
            self.assertEqual(refreshes['count'], 1)
            puts = [r for r in server.requests if r['method'] == 'PUT']
            self.assertEqual(len(puts), 2)
            self.assertEqual(puts[0]['headers']['x-oss-security-token'], 'sts-old')
            self.assertEqual(puts[1]['headers']['x-oss-security-token'], 'sts-fresh')
            self.assertEqual(puts[1]['path'], '/temp/probe?partNumber=1&uploadId=U-exp')

    def test_retries_transient_503_on_part_upload(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self._file(tmp, 1024)
            base = _default_oss_handler('U-503')
            put_attempts = {'n': 0}

            def handle(req: dict):
                if req['method'] == 'PUT':
                    put_attempts['n'] += 1
                    if put_attempts['n'] == 1:
                        return 503, {}, '<Error><Code>ServiceUnavailable</Code></Error>'
                return base(req)

            server = _FakeOssServer(handle)
            with mock.patch('http.client.HTTPSConnection', side_effect=server.connection_factory), \
                    mock.patch('time.sleep'):
                info = oss_multipart.upload_model_file(
                    path, TOKEN, concurrency=1, checkpoint_dir=tmp, checkpoint_name='sign-503',
                )

            self.assertTrue(info['completed'])
            self.assertEqual(put_attempts['n'], 2)

    def test_completed_checkpoint_opens_no_connections(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self._file(tmp, 20 * 1024 * 1024 + 7)
            stat = os.stat(path)
            cp = Path(tmp) / 'model_uploads' / 'sign-3.json'
            oss_multipart.save_checkpoint(cp, {
                'signature': 'sign-3', 'size': stat.st_size, 'mtime_ns': stat.st_mtime_ns,
                'object_key': 'temp/probe', 'upload_id': 'U3', 'part_size': 16 * 1024 * 1024,
                'parts': {'1': '"e1"', '2': '"e2"'}, 'completed': True,
                'access_key_id': 'ak', 'access_key_secret': 'sk', 'security_token': 'sts-old',
                'bucket': 'bucket', 'endpoint': 'oss.example.com', 'expiration': '2099-01-01T00:00:00Z',
            })
            server = _FakeOssServer(_default_oss_handler('U3'))
            with mock.patch('http.client.HTTPSConnection', side_effect=server.connection_factory):
                info = oss_multipart.upload_model_file(
                    path, TOKEN, checkpoint_dir=tmp, checkpoint_name='sign-3',
                )
            self.assertEqual(server.requests, [])
            self.assertTrue(info['completed'])
            self.assertEqual(info['resumed_parts'], 2)

    def test_restart_ignores_checkpoint_and_starts_fresh_upload(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self._file(tmp, 1024)
            stat = os.stat(path)
            cp = Path(tmp) / 'model_uploads' / 'sign-4.json'
            oss_multipart.save_checkpoint(cp, {
                'signature': 'sign-4', 'size': stat.st_size, 'mtime_ns': stat.st_mtime_ns,
                'object_key': 'temp/old', 'upload_id': 'U-old', 'part_size': 16 * 1024 * 1024,
                'parts': {'1': '"e1"'},
                'access_key_id': 'ak', 'access_key_secret': 'sk', 'security_token': 'sts-old',
                'bucket': 'bucket', 'endpoint': 'oss.example.com', 'expiration': '2099-01-01T00:00:00Z',
            })
            server = _FakeOssServer(_default_oss_handler('U-new'))
            with mock.patch('http.client.HTTPSConnection', side_effect=server.connection_factory):
                info = oss_multipart.upload_model_file(
                    path, TOKEN, concurrency=1, restart=True, checkpoint_dir=tmp, checkpoint_name='sign-4',
                )
            self.assertEqual(info['upload_id'], 'U-new')
            self.assertEqual(info['resumed_parts'], 0)
            self.assertTrue(any(r['path'] == '/temp/probe?uploads' for r in server.requests))


class PublishLimitTest(unittest.TestCase):
    def test_sparse_file_over_5gb_reaches_confirmation_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'big.safetensors'
            with open(path, 'wb') as handle:
                handle.truncate(6 * 1024 ** 3)
            net = FakeNet()
            result = run_cli(
                ['model-publish', '--name', 'probe', '--type', 'UNet', '--file', str(path), '--base-model', 'Z-Image'],
                net,
            )
            self.assertEqual(result.code, 3, result.err)
            self.assertEqual(net.requests, [])
            card = json.loads(result.out)
            self.assertEqual(card['request_body']['versions'][0]['file_size'], 6 * 1024 ** 3)

    def test_upload_concurrency_out_of_range_exits_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'a.safetensors'
            path.write_bytes(b'1234')
            net = FakeNet()
            result = run_cli(
                ['model-publish', '--name', 'n', '--type', 'UNet', '--file', str(path), '--base-model', 'SDXL', '--upload-concurrency', '9'],
                net,
            )
            self.assertEqual(result.code, 2, result.err)
            self.assertEqual(net.requests, [])

    def test_valid_upload_flags_reach_confirmation_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'a.safetensors'
            path.write_bytes(b'1234')
            net = FakeNet()
            result = run_cli(
                [
                    'model-publish', '--name', 'n', '--type', 'UNet', '--file', str(path),
                    '--base-model', 'SDXL', '--upload-concurrency', '5', '--restart-upload',
                ],
                net,
            )
            self.assertEqual(result.code, 3, result.err)
            self.assertEqual(net.requests, [])


class SignatureProgressTest(unittest.TestCase):
    def test_progress_reports_final_size(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'm.safetensors'
            path.write_bytes(b'y' * (3 * 1024 * 1024))
            seen: list[tuple[int, int]] = []
            api.model_file_signature(
                str(path), chunk_size=1024 * 1024,
                progress=lambda d, t: seen.append((d, t)),
                progress_interval=1024 * 1024,
            )
            self.assertEqual(seen[-1], (3 * 1024 * 1024, 3 * 1024 * 1024))


if __name__ == '__main__':
    unittest.main(verbosity=2)
