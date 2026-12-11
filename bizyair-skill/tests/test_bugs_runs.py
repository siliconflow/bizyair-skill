from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import (  # noqa: E402
    BG,
    KLING,
    PNG,
    FakeNet,
    issues_of,
    modelzoo_routes,
    outputs_routes,
    run_cli,
)


def _modelzoo_net(endpoints=(BG, KLING)) -> FakeNet:
    routes = list(modelzoo_routes(endpoints, indicative='1').items())
    routes = [
        (lambda _m, u, target=url: u.split('?')[0] == target, (200, payload))
        for url, payload in routes
    ]
    routes.append((lambda m, u: m == 'POST' and '/modelzoo/tasks/openapi/' in u, (500, {'message': 'offline'})))
    return FakeNet(routes)


class B09ModelZooMediaTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        for name in ('local.png', 'a.png', 'b.png'):
            (self.dir / name).write_bytes(PNG)

    def test_required_image_left_as_example_url_is_not_submitted(self) -> None:
        net = _modelzoo_net()
        result = run_cli(['modelzoo-run', BG, '--confirm-run'], net, cwd=str(self.dir))
        self.assertEqual(net.submits(), [])
        self.assertEqual(result.code, 2, result.err)
        self.assertEqual([i['error'] for i in issues_of(result) or []], ['SAMPLE_MEDIA_URL'])

    def test_more_images_than_first_image_field_accepts_is_rejected(self) -> None:
        net = _modelzoo_net()
        result = run_cli(
            ['modelzoo-run', KLING, '--param', 'prompt=a boat', '--image', str(self.dir / 'a.png'),
             '--image', str(self.dir / 'b.png'), '--confirm-run'],
            net,
        )
        self.assertEqual(net.submits(), [])
        self.assertEqual(result.code, 2, result.err)
        self.assertEqual([i['error'] for i in issues_of(result) or []], ['TOO_MANY_MEDIA'])

    def test_url_field_rejects_local_path(self) -> None:
        net = _modelzoo_net()
        result = run_cli(
            ['modelzoo-run', KLING, '--param', 'prompt=a boat', '--param', 'first_frame_url=./local.png', '--confirm-run'],
            net,
            cwd=str(self.dir),
        )
        self.assertEqual(net.submits(), [])
        self.assertEqual(result.code, 2, result.err)
        self.assertEqual([i['error'] for i in issues_of(result) or []], ['LOCAL_PATH_IN_URL_FIELD'])


class B11OutputsDirectoryTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def test_missing_output_path_becomes_a_directory(self) -> None:
        net = FakeNet(outputs_routes({'req-a': [('a1.png', b'A1'), ('a2.png', b'A2')]}))
        target = self.root / 'nodir'
        result = run_cli(['outputs', 'req-a', '-o', str(target)], net)
        self.assertEqual(result.code, 0, result.err)
        self.assertTrue(target.is_dir())
        self.assertEqual(sorted(p.read_bytes() for p in target.rglob('*.png')), [b'A1', b'A2'])
        self.assertEqual([p.name for p in self.root.iterdir() if p != target], [])

    def test_two_requests_in_one_directory_keep_all_files(self) -> None:
        shared = self.root / 'shared'
        shared.mkdir()
        routes = outputs_routes({'req-a': [('a1.png', b'A1'), ('a2.png', b'A2')], 'req-b': [('b1.png', b'B1'), ('b2.png', b'B2')]})
        res_a = run_cli(['outputs', 'req-a', '-o', str(shared)], FakeNet(routes))
        res_b = run_cli(['outputs', 'req-b', '-o', str(shared)], FakeNet(routes))
        self.assertEqual(res_a.code, 0, res_a.err)
        self.assertEqual(res_b.code, 0, res_b.err)
        kept = sorted(p.read_bytes() for p in shared.rglob('*') if p.is_file() and p.suffix == '.png')
        self.assertEqual(kept, [b'A1', b'A2', b'B1', b'B2'])


BATCH_CONFIG = {'batch': {'max_concurrency': 3, 'max_tasks': 5}}


def _batch_task(tmp: Path, name: str = 'task', **extra) -> dict:
    image = tmp / f'{name}.png'
    image.write_bytes(PNG)
    return {'label': name, 'model': BG, 'image': str(image), **extra}


class _BatchBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def prefill(self, tasks, *extra: str, command: str = 'batch-prefill', payload=None):
        net = _modelzoo_net((BG,))
        argv = [command, '--model', BG, '--batch-json', json.dumps(payload if payload is not None else tasks), *extra]
        return run_cli(argv, net, config=BATCH_CONFIG), net


class B12BatchValidationTest(_BatchBase):
    def test_missing_image_file_is_rejected_and_names_the_task(self) -> None:
        tasks = [_batch_task(self.tmp, 'good-one'), {'label': 'bad-photo-task', 'model': BG, 'image': str(self.tmp / 'nope' / 'missing.png')}]
        result, _ = self.prefill(tasks)
        self.assertEqual(result.code, 2, result.err)
        self.assertTrue('bad-photo-task' in result.err or re.search(r'"task_index":\s*2\b', result.err), result.err[:300])

    def test_non_utf8_batch_file_gives_json_error_not_traceback(self) -> None:
        bad = self.tmp / 'batch.json'
        bad.write_bytes(b'[{"prompt": "caf\xe9"}]')
        result = run_cli(['batch-prefill', '--model', BG, '--batch-json-file', str(bad)], _modelzoo_net((BG,)), config=BATCH_CONFIG)
        self.assertEqual(result.code, 2, result.err)
        self.assertIn('as UTF-8 text', result.err)

    def test_prefill_reports_concurrency_above_limit(self) -> None:
        result, _ = self.prefill([_batch_task(self.tmp)], '--batch-concurrency', '5')
        self.assertEqual(result.code, 2, result.err)
        self.assertIn('BATCH_CONCURRENCY_REQUIRES_APPROVAL', result.err)

    def test_prefill_reports_concurrency_from_batch_json_object(self) -> None:
        payload = {'tasks': [_batch_task(self.tmp)], 'concurrency': 5}
        result, _ = self.prefill(None, payload=payload)
        self.assertEqual(result.code, 2, result.err)
        self.assertIn('BATCH_CONCURRENCY_REQUIRES_APPROVAL', result.err)

    def test_batch_run_without_confirm_reports_concurrency_above_limit(self) -> None:
        result, _ = self.prefill([_batch_task(self.tmp)], '--batch-concurrency', '5', command='batch-run')
        self.assertEqual(result.code, 2, result.err)
        self.assertIn('BATCH_CONCURRENCY_REQUIRES_APPROVAL', result.err)

    def test_prefill_reports_duplicate_output_paths(self) -> None:
        shared = str(self.tmp / 'out' / 'same')
        tasks = [_batch_task(self.tmp, 'one', output=shared), _batch_task(self.tmp, 'two', output=shared)]
        result, _ = self.prefill(tasks)
        self.assertEqual(result.code, 2, result.err)
        self.assertIn('BATCH_OUTPUT_PATH_DUPLICATE', result.err)


APPROVAL_PHRASE = re.compile(r"(?<!not )(?<!never )(?<!n't )ask (for|the user)|(?<!no )(?<!not )(?<!without )explicit (user )?(approval|consent|permission)", re.I)


class B15ApprovalMessageTest(_BatchBase):
    def _error_message(self, result) -> str:
        return json.loads(result.err[result.err.index('{'):])['message']

    def test_task_count_message_does_not_ask_for_user_approval(self) -> None:
        tasks = [_batch_task(self.tmp, f't{i}') for i in range(6)]
        result, _ = self.prefill(tasks)
        self.assertEqual(result.code, 2, result.err)
        self.assertIn('BATCH_TASK_COUNT_REQUIRES_APPROVAL', result.err)
        message = self._error_message(result)
        self.assertIsNone(APPROVAL_PHRASE.search(message), message)

    def test_concurrency_message_does_not_ask_for_user_approval(self) -> None:
        result, _ = self.prefill([_batch_task(self.tmp)], '--batch-concurrency', '5')
        self.assertEqual(result.code, 2, result.err)
        self.assertIn('BATCH_CONCURRENCY_REQUIRES_APPROVAL', result.err)
        message = self._error_message(result)
        self.assertIsNone(APPROVAL_PHRASE.search(message), message)


class B21BatchStatusCompletedTest(unittest.TestCase):
    def test_completed_batch_reports_completed_without_queued_or_submitted_wording(self) -> None:
        stale_reply = (
            'These tasks are queued for batch execution as separate tasks.\n\n- Task count this time: 1\n\n'
            'I have submitted these tasks as separate tasks:\n\n- **Cat**: queued in the batch, log at `/tmp/task-01.log`\n\n'
            'I will follow up on each task result separately rather than merging them into one.'
        )
        with tempfile.TemporaryDirectory() as tmp:
            status = Path(tmp) / 'batch-status.json'
            status.write_text(json.dumps({
                'mode': 'batch_run', 'task_count': 1, 'scheduler_status': 'completed', 'batch_dir': tmp,
                'reply_markdown': stale_reply,
                'tasks': [{'index': 1, 'label': 'Cat', 'model': BG, 'status': 'completed', 'exit_code': 0, 'request_id': 'r1',
                           'output_path': tmp, 'saved_files': [f'{tmp}/result.png']}],
            }), encoding='utf-8')
            result = run_cli(['batch-status', str(status), '--reply-format', 'json'], FakeNet())
        self.assertEqual(result.code, 0, result.err)
        reply = json.loads(result.out)['reply_markdown'].lower()
        self.assertIn('completed', reply)
        self.assertNotIn('queued', reply)
        self.assertNotIn('i have submitted', reply)


class B22PriceTest(unittest.TestCase):
    def test_price_of_a_thousandth_of_a_dollar_is_shown_accurately(self) -> None:
        result = run_cli(['modelzoo-price', BG], _modelzoo_net((BG,)))
        self.assertEqual(result.code, 0, result.err)
        self.assertIn('0.001', result.out)


if __name__ == '__main__':
    unittest.main()
