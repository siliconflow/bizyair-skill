from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, run_cli  # noqa: E402

RID = '8a24b1e0-1111-2222-3333-444455556666'
OUTPUT = {'object_url': 'https://cdn.example/a.png', 'output_ext': '.png'}


def task_net() -> FakeNet:
    return FakeNet([
        (lambda m, u: u.endswith('/outputs'), (200, {'data': {'outputs': [OUTPUT]}})),
        (lambda m, u: u.endswith(RID), (200, {'data': {'status': 'Success', 'expired_at': '2026-12-23T00:00:00Z'}})),
    ])


class OutputsTest(unittest.TestCase):
    def test_download_error_says_task_succeeded_and_to_rerun_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            blocker = Path(tmp) / 'blocker'
            blocker.write_text('x', encoding='utf-8')
            result = run_cli(['outputs', RID, '-o', str(blocker / 'x'), '--reply-format', 'json'], task_net())
        self.assertEqual(result.code, 1)
        payload = json.loads(result.out)
        self.assertIn('download_error', payload)
        self.assertIn('never rerun the task', payload['hint'])
        self.assertIn('rerun outputs', payload['hint'])
        self.assertIn('never rerun the task', payload['reply_markdown'])

    def test_outputs_prints_expiry_from_task_status(self) -> None:
        result = run_cli(['outputs', RID, '--reply-format', 'json'], task_net())
        self.assertEqual(result.code, 0, result.err)
        payload = json.loads(result.out)
        self.assertEqual(payload['expired_at'], '2026-12-23T00:00:00Z')
        self.assertIn('2026-12-23T00:00:00Z', payload['reply_markdown'])

    def test_outputs_still_lists_when_status_lookup_fails(self) -> None:
        net = FakeNet([(lambda m, u: u.endswith('/outputs'), (200, {'data': {'outputs': [OUTPUT]}}))])
        result = run_cli(['outputs', RID, '--reply-format', 'json'], net)
        self.assertEqual(result.code, 0, result.err)
        payload = json.loads(result.out)
        self.assertEqual(payload['outputs'], [OUTPUT])
        self.assertNotIn('expired_at', payload)


class RequestIdTest(unittest.TestCase):
    def test_link_exits_2_with_invalid_request_id_and_sends_nothing(self) -> None:
        for command in ('status', 'outputs'):
            net = FakeNet()
            result = run_cli([command, f'https://www.bizyair.ai/tasks/{RID}'], net)
            self.assertEqual(result.code, 2)
            self.assertIn('INVALID_TARGET', result.err)
            self.assertEqual(net.requests, [])

    def test_status_404_hint_in_json_and_markdown(self) -> None:
        net = FakeNet([(lambda m, u: True, (404, {'message': 'The task does not exist or has expired.'}))])
        result = run_cli(['status', RID, '--reply-format', 'json'], net)
        self.assertEqual(result.code, 1)
        payload = json.loads(result.out)
        self.assertIn('modelzoo-status', payload['hint'])
        self.assertIn('modelzoo-status', payload['reply_markdown'])

    def test_status_500_has_no_modelzoo_hint(self) -> None:
        net = FakeNet([(lambda m, u: True, (500, {'message': 'boom'}))])
        result = run_cli(['status', RID], net)
        self.assertEqual(result.code, 1)
        self.assertNotIn('modelzoo-status', result.out)


if __name__ == '__main__':
    unittest.main()
