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
import batch  # noqa: E402


class BatchFixTest(unittest.TestCase):
    def test_run_reply_points_to_batch_status_and_warns_about_rerun(self) -> None:
        reply = batch.build_batch_run_reply([{'label': 'a', 'log_path': '/l'}], '/runs/b1')
        self.assertIn('batch-status /runs/b1', reply)
        self.assertIn('Do not rerun batch-run', reply)

    def test_request_id_read_from_log(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'task.log'
            log.write_text('x\nREQUEST_ID:abc-123\nerror\n', encoding='utf-8')
            self.assertEqual(batch.request_id_from_log(str(log)), 'abc-123')
            self.assertIsNone(batch.request_id_from_log(str(Path(tmp) / 'none.log')))

    def _status(self, payload: dict, current_balance: int | None):
        routes = {}
        if current_balance is not None:
            routes['https://api.bizyair.ai/v1/wallet'] = envelope({'gift_balance_amount': current_balance, 'recharge_balance_amount': 0})
        net = FakeNet(routes)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'batch-status.json'
            path.write_text(json.dumps(payload), encoding='utf-8')
            result = run_cli(['batch-status', str(path), '--reply-format', 'json'], net)
        self.assertEqual(result.code, 0, result.err)
        return json.loads(result.out), result.err, net

    def test_status_cost_uses_recorded_balance_not_current(self) -> None:
        payload = {'balance_before_credits': 1000, 'balance_after_credits': 900, 'tasks': [{'index': 1, 'status': 'completed'}]}
        _, err_changed, net_changed = self._status(payload, 500)
        _, err_same, _ = self._status(payload, 900)
        self.assertFalse(any('/v1/wallet' in u for u in net_changed.urls()))
        facts = json.loads(err_changed[err_changed.index('RESULT: ') + 8:].splitlines()[0])
        self.assertEqual((facts['balance_change_usd'], facts['balance_usd']), (-0.1, 0.9))
        self.assertEqual(err_changed, err_same)

    def test_status_shows_failed_task_request_id(self) -> None:
        payload = {'tasks': [{'index': 1, 'status': 'failed', 'request_id': 'req-9'}]}
        out, _, _ = self._status(payload, None)
        self.assertEqual(out['tasks'][0]['request_id'], 'req-9')


if __name__ == '__main__':
    unittest.main()
