from __future__ import annotations

import json
import sys
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, run_cli  # noqa: E402
import api  # noqa: E402
import remote  # noqa: E402


def _ok(data):
    return {'ok': True, 'status': 200, 'data': {'code': 0, 'message': '', 'data': data}}


def _err(status=400, code=20015):
    return {'ok': False, 'status': status, 'error': {'code': code, 'message': 'invalid param'}}


class ResolveWebappIdTest(unittest.TestCase):
    def test_prefers_version_detail_id(self) -> None:
        got = remote.resolve_execution_webapp_id({'versions': [{'id': 111}]}, _ok({'id': 57978}))
        self.assertEqual(got, 57978)

    def test_falls_back_to_detail_versions(self) -> None:
        got = remote.resolve_execution_webapp_id({'versions': [{'id': 57978}]}, _err())
        self.assertEqual(got, 57978)

    def test_falls_back_to_fallback_model(self) -> None:
        got = remote.resolve_execution_webapp_id(None, _err(), fallback_model={'versions': [{'id': 57978}]})
        self.assertEqual(got, 57978)

    def test_returns_none_when_nothing(self) -> None:
        self.assertIsNone(remote.resolve_execution_webapp_id(None, _err()))


class ResolveExecutionTargetTest(unittest.TestCase):
    def test_retries_with_version_id(self) -> None:
        net = FakeNet({
            'https://meta.bizyair.ai/v1/webapp/57978/detail': envelope({'id': 57978, 'input_nodes': []}),
        })
        try:
            with mock.patch.object(urllib.request, 'urlopen', side_effect=net):
                target = remote.resolve_remote_execution_target(
                    'sk-test',
                    {'type': 'Application', 'versions': [{'id': 57978}]},
                    _err(),
                    _ok({'id': 57978}),
                )
        finally:
            net.close()
        self.assertTrue(target['supported'])
        self.assertEqual(target['mode'], 'direct_webapp')
        self.assertEqual(target['web_app_id'], 57978)
        self.assertEqual(target['resolved_from'], '57978')
        self.assertTrue(any('/v1/webapp/57978/detail' in u for u in net.urls()))

    def test_workflow_identity_untouched(self) -> None:
        net = FakeNet()
        with mock.patch.object(urllib.request, 'urlopen', side_effect=net):
            target = remote.resolve_remote_execution_target(
                'sk-test',
                {'type': 'Workflow', 'versions': [{'id': 57978}]},
                _err(),
                _ok({}),
            )
        self.assertFalse(target['supported'])
        self.assertEqual(target['mode'], 'workflow_info_only')
        self.assertEqual(net.requests, [])


class PreflightTest(unittest.TestCase):
    def setUp(self) -> None:
        api.find_remote_model_by_id.cache_clear()

    def test_model_id_becomes_executable(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/bizy_models/56818/detail': (400, {'code': 20015, 'message': 'invalid param'}),
            'https://meta.bizyair.ai/v1/webapp/56818/detail': (404, {'code': 20224, 'message': 'not found'}),
            'https://meta.bizyair.ai/v1/bizy_models/community': envelope({
                'list': [{
                    'id': 56818,
                    'name': 'Qwen Image 2.1 Turbo Text-to-Image Workflow',
                    'type': 'Application',
                    'versions': [{'id': 57978}],
                }],
                'total': 1,
            }),
            'https://meta.bizyair.ai/v1/webapp/57978/detail': envelope({
                'id': 57978,
                'input_nodes': [{'variable_name': 'prompt'}],
            }),
            'https://meta.bizyair.ai/v1/bizy_models/versions/57978': envelope({'id': 57978}),
        }
        result = run_cli(['info', '56818'], FakeNet(routes))
        self.assertEqual(result.code, 0, result.err)
        payload = json.loads(result.out)
        self.assertEqual(payload['execution_object_id'], '57978')
        summary = payload['result']['summary']
        support = summary['execution_support']
        self.assertTrue(support['supported'])
        self.assertEqual(support['mode'], 'direct_webapp')
        self.assertEqual(summary['identity']['web_app_id'], 57978)
        self.assertEqual(summary['identity']['version_id'], 57978)
        self.assertEqual([f['key'] for f in summary['input_fields']], ['prompt'])


if __name__ == '__main__':
    unittest.main()
