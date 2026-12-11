from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, PNG, envelope, run_cli  # noqa: E402

OPTS_FIRST = ['--api-key', 'sk-x', '--reply-format', 'json']


class OptionsBeforeTargetTest(unittest.TestCase):
    def _assert_bearer_and_target(self, net: FakeNet, target: str) -> None:
        self.assertTrue(net.requests)
        api_indices = [i for i, (_m, u, _b) in enumerate(net.requests) if 'bizyair.ai' in u]
        self.assertTrue(api_indices)
        for i in api_indices:
            self.assertEqual(net.header(i, 'Authorization'), 'Bearer sk-x')
        for _m, url, _b in net.requests:
            self.assertNotIn('sk-x', url)
        self.assertTrue(any(target in url for url in net.urls()), net.urls())

    def test_model_detail(self) -> None:
        net = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/123/detail': envelope({'id': 123, 'name': 'M', 'versions': []})})
        result = run_cli(['model-detail', *OPTS_FIRST, '123'], net, env={'BIZYAIR_API_KEY': None})
        self.assertEqual(result.code, 0, result.err)
        self._assert_bearer_and_target(net, '/123/detail')

    def test_gallery_detail(self) -> None:
        net = FakeNet({'https://meta.bizyair.ai/v1/creations/456/detail': envelope({'id': 456, 'name': 'W'})})
        result = run_cli(['gallery-detail', *OPTS_FIRST, '456'], net, env={'BIZYAIR_API_KEY': None})
        self.assertEqual(result.code, 0, result.err)
        self._assert_bearer_and_target(net, '/456/detail')

    def test_gallery_like(self) -> None:
        net = FakeNet({'https://meta.bizyair.ai/v1/creations/789/like': envelope({})})
        result = run_cli(['gallery-like', *OPTS_FIRST, '789'], net, env={'BIZYAIR_API_KEY': None})
        self.assertEqual(result.code, 0, result.err)
        self._assert_bearer_and_target(net, '/789/like')

    def test_upload(self) -> None:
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
            result = run_cli(['upload', *OPTS_FIRST, str(pic)], net, env={'BIZYAIR_API_KEY': None})
        self.assertEqual(result.code, 0, result.err)
        self._assert_bearer_and_target(net, 'file_name=a.png')
        self.assertIn('https://storage.bizyair.ai/in/a.png', result.out)

    def test_status_and_outputs(self) -> None:
        net_status = FakeNet({'https://api.bizyair.ai/v1/webapp/task/openapi/r1': envelope({'status': 'Success'})})
        res_status = run_cli(['status', *OPTS_FIRST, 'r1'], net_status, env={'BIZYAIR_API_KEY': None})
        self.assertEqual(res_status.code, 0, res_status.err)
        self._assert_bearer_and_target(net_status, '/r1')

        net_outputs = FakeNet({'https://api.bizyair.ai/v1/webapp/task/openapi/r1/outputs': envelope({'request_id': 'r1', 'status': 'Success', 'outputs': []})})
        res_outputs = run_cli(['outputs', *OPTS_FIRST, 'r1'], net_outputs, env={'BIZYAIR_API_KEY': None})
        self.assertEqual(res_outputs.code, 0, res_outputs.err)
        self._assert_bearer_and_target(net_outputs, '/r1/outputs')


if __name__ == '__main__':
    unittest.main()
