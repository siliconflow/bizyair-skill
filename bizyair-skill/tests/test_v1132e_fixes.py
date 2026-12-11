from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, run_cli  # noqa: E402


class MenuNumberingTest(unittest.TestCase):
    def test_video_menu_scene_numbers(self) -> None:
        result = run_cli(['video-menu', '--reply-format', 'json'], FakeNet())
        self.assertEqual(result.code, 0, result.err)
        payload = json.loads(result.out)
        video_options = [item for item in payload['options'] if item['type'] == 'model']
        self.assertEqual([item['scene_number'] for item in video_options], ['v1', 'v2', 'v3', 'v4', 'v5'])

    def test_image_menu_scene_numbers(self) -> None:
        result = run_cli(['image-menu', '--reply-format', 'json'], FakeNet())
        self.assertEqual(result.code, 0, result.err)
        payload = json.loads(result.out)
        image_options = [item for item in payload['options'] if item['type'] == 'model']
        self.assertEqual([item['scene_number'] for item in image_options], ['1', '2', '3', '4', '5'])


class RemoteFailureExitTest(unittest.TestCase):
    def test_browse_remote_failure_exits_one(self) -> None:
        net = FakeNet([(lambda _m, _u: True, (500, {'message': 'boom'}))])
        result = run_cli(['browse', '--modality', 'Application', '--sort', 'Recently'], net)
        self.assertEqual(result.code, 1)
        self.assertIn('REMOTE_REQUEST_FAILED', result.err)

    def test_browse_success_prints_payload(self) -> None:
        net = FakeNet([(lambda _m, u: '/bizy_models/community' in u, (200, envelope({'list': [], 'total': 0})))])
        result = run_cli(['browse', '--modality', 'Application', '--sort', 'Recently', '--reply-format', 'json'], net)
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(json.loads(result.out)['query']['sort'], 'Recently')

    def test_pick_all_attempts_failed_exits_one(self) -> None:
        net = FakeNet([(lambda _m, _u: True, (503, {'message': 'unavailable'}))])
        result = run_cli(['pick-image', 'cyberpunk', '--sort', 'Recently', '--limit', '1'], net)
        self.assertEqual(result.code, 1)
        self.assertIn('REMOTE_REQUEST_FAILED', result.err)


class LocalValidationTest(unittest.TestCase):
    def test_invalid_sort_and_modality_exit_two_without_request(self) -> None:
        for argv in (['browse', '--sort', 'Trending'], ['browse', '--modality', 'Bogus']):
            with self.subTest(argv=argv):
                net = FakeNet()
                result = run_cli(argv, net)
                self.assertEqual(result.code, 2)
                self.assertEqual(net.requests, [])

    def test_zero_limit_exits_two(self) -> None:
        for argv in (['browse', '--limit', '0'], ['search', 'flux', '--limit', '0']):
            with self.subTest(argv=argv):
                net = FakeNet()
                result = run_cli(argv, net)
                self.assertEqual(result.code, 2)
                self.assertEqual(net.requests, [])


class AuthFailureTest(unittest.TestCase):
    def test_info_401_becomes_auth_failed(self) -> None:
        net = FakeNet([(lambda _m, _u: True, (401, {'message': 'Api key is invalid'}))])
        result = run_cli(['info', '56747'], net)
        self.assertEqual(result.code, 1)
        payload = json.loads(result.err)
        self.assertEqual(payload['error'], 'AUTH_FAILED')
        self.assertEqual(payload['http_status'], 401)

    def test_download_workflow_401_is_auth_failure(self) -> None:
        net = FakeNet([(lambda _m, _u: True, (401, {'message': 'Api key is invalid'}))])
        result = run_cli(['download-workflow', '56747'], net)
        self.assertEqual(result.code, 1)
        self.assertEqual(json.loads(result.err)['error'], 'AUTH_FAILED')

    def test_real_missing_object_exits_two(self) -> None:
        net = FakeNet([
            (lambda _m, u: '/bizy_models/community' in u or '/bizy_models/official' in u, (200, envelope({'list': [], 'total': 0}))),
        ])
        result = run_cli(['info', '56747'], net)
        self.assertEqual(result.code, 2)


class DispatchHelpTest(unittest.TestCase):
    def test_help_exits_zero(self) -> None:
        result = run_cli(['--help'], FakeNet())
        self.assertEqual(result.code, 0)
        self.assertIn('Usage:', result.out)


class BatchJsonFileTest(unittest.TestCase):
    def test_file_and_at_path_reach_prefill(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'batch.json'
            path.write_text(json.dumps([{'prompt': 'cat'}]), encoding='utf-8')
            for flag_argv in (['--batch-json-file', str(path)], ['--batch-json', '@' + str(path)]):
                with self.subTest(flag=flag_argv[0]):
                    net = FakeNet()
                    result = run_cli(['batch-prefill', '--model', 'bpro-t2i', *flag_argv], net)
                    self.assertNotIn('unrecognized arguments', result.err)
                    self.assertNotIn('INVALID_BATCH_JSON', result.err)
                    self.assertTrue(net.urls())

    def test_both_inputs_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'batch.json'
            path.write_text(json.dumps([{'prompt': 'cat'}]), encoding='utf-8')
            net = FakeNet()
            result = run_cli(['batch-prefill', '--batch-json', '[{"prompt": "cat"}]', '--batch-json-file', str(path)], net)
        self.assertEqual(result.code, 2)
        self.assertIn('not allowed with argument', result.err)
        self.assertEqual(net.requests, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
