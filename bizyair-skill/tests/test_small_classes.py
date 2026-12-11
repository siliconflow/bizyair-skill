from __future__ import annotations

import io
import json
import shlex
import sys
import tempfile
import unittest
import urllib.request
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import BG, FakeNet, envelope, outputs_routes, run_cli  # noqa: E402
import api  # noqa: E402
import batch  # noqa: E402
import run_report  # noqa: E402
import target  # noqa: E402


class OneModelTypeTableTest(unittest.TestCase):
    def test_browse_modality_is_matched_to_the_table(self) -> None:
        net = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/community': envelope({'list': [], 'total': 0})})
        result = run_cli(['browse', '--modality', 'controlnet'], net)
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(net.query_values('model_types'), ['Controlnet'])

    def test_modality_is_not_a_modality_alias(self) -> None:
        net = FakeNet()
        result = run_cli(['browse', '--modality', 'image'], net)
        self.assertEqual(result.code, 2)
        self.assertEqual(net.requests, [])

    def test_models_type_is_matched_to_the_table(self) -> None:
        net = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/community': envelope({'list': [], 'total': 0})})
        result = run_cli(['models', '--type', 'lora,vae'], net)
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(net.query_values('model_types'), ['LoRA', 'VAE'])

    def test_publish_and_repost_reject_unlisted_and_unpublishable_types(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            model = Path(tmp) / 'm.safetensors'
            model.write_bytes(b'x' * 16)
            for kind in ('Embedding', 'Workflow', 'Application'):
                with self.subTest(kind=kind):
                    net_repost = FakeNet()
                    res_repost = run_cli(['model-repost', '--source-url', 'https://civitai.com/models/1', '-t', kind], net_repost)
                    self.assertEqual(res_repost.code, 2)
                    self.assertEqual(net_repost.requests, [])

                    net_pub = FakeNet()
                    res_pub = run_cli(['model-publish', '--name', 'x', '-t', kind, '-p', str(model), '-b', 'FLUX.1 D'], net_pub)
                    self.assertEqual(res_pub.code, 2)
                    self.assertEqual(net_pub.requests, [])


class FailedLookupStopsTest(unittest.TestCase):
    def _publish(self, *flags: str):
        net = FakeNet({'https://meta.bizyair.ai/v1/dict': (500, {'message': 'boom'})})
        with tempfile.TemporaryDirectory() as tmp:
            model = Path(tmp) / 'm.safetensors'
            model.write_bytes(b'x')
            result = run_cli(['model-publish', '-n', 'm', '-t', 'LoRA', '-p', str(model), '-b', 'FLUX.1 D', *flags], net)
        self.assertFalse(any('/v1/files' in u for u in net.urls()))
        return result

    def test_publish_stops_when_the_base_model_dictionary_cannot_be_read(self) -> None:
        result = self._publish('--confirm-publish')
        self.assertEqual(result.code, 1)
        self.assertIn('REMOTE_REQUEST_FAILED', result.err)

    def test_dry_run_stops_instead_of_reporting_a_clean_check(self) -> None:
        result = self._publish('--dry-run')
        self.assertEqual(result.code, 1)
        self.assertEqual(result.out, '')

    def test_lookups_raise_instead_of_returning_nothing(self) -> None:
        net = FakeNet([(lambda _m, _u: True, (500, {'message': 'boom'}))])
        try:
            with mock.patch.object(urllib.request, 'urlopen', side_effect=net), redirect_stderr(io.StringIO()):
                for call in (lambda: api.fetch_base_models('k'), lambda: api.model_exists('k', 'n', 'LoRA')):
                    with self.assertRaises(SystemExit) as raised:
                        call()
                    self.assertEqual(raised.exception.code, 1)
        finally:
            net.close()

    def test_missing_name_is_false_only_for_a_real_not_found(self) -> None:
        net = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/exists': (404, {'message': 'not found'})})
        try:
            with mock.patch.object(urllib.request, 'urlopen', side_effect=net):
                self.assertIs(api.model_exists('k', 'n', 'LoRA'), False)
        finally:
            net.close()

    def test_modelzoo_price_stops_when_the_detail_lookup_fails(self) -> None:
        routes = {
            f'https://pricing.bizyair.ai/v1/modelzoo/price_table/{BG}': envelope({'price_tables': []}),
            f'https://meta.bizyair.ai/v1/modelzoo/detail/{BG}': (500, {'message': 'boom'}),
        }
        result = run_cli(['modelzoo-price', BG], FakeNet(routes))
        self.assertEqual(result.code, 1)
        self.assertIn('REMOTE_REQUEST_FAILED', result.err)


class BalanceWindowTest(unittest.TestCase):
    def test_single_and_batch_share_one_field_and_one_note(self) -> None:
        single = run_report.result_facts(status='Success', model='M', id='e', request_id='r', before=1000, after=900)
        batch_row = run_report.batch_facts(tasks=2, succeeded=2, before=1000, after=900)
        self.assertEqual(single['balance_change_usd'], batch_row['balance_change_usd'])
        self.assertEqual(single['balance_note'], batch_row['balance_note'])
        for facts in (single, batch_row):
            self.assertNotIn('charged_usd', facts)
            self.assertNotIn('notes', facts)

    def test_a_concurrent_charge_is_reported_as_balance_change_not_as_cost(self) -> None:
        facts = run_report.result_facts(status='Success', model='M', id='e', request_id='r', before=1000, after=400)
        self.assertEqual(facts['balance_change_usd'], -0.6)
        self.assertIn('other charges', facts['balance_note'])


class NoUncheckedClaimsTest(unittest.TestCase):
    def test_batch_status_reply_follows_the_current_state(self) -> None:
        for statuses, active in ((['completed', 'running'], True), (['completed', 'failed'], False), (['queued'], True)):
            tasks = [{'label': f'T{i}', 'status': status} for i, status in enumerate(statuses)]
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'batch-status.json'
                payload = {'batch_dir': tmp, 'reply_markdown': 'These tasks are queued. I have submitted these tasks.', 'tasks': tasks}
                reply = batch.build_batch_status_summary(path, payload)['reply_markdown']
            self.assertNotIn('I have submitted', reply)
            self.assertEqual('in progress' in reply, active)
            self.assertEqual('batch-status' in reply, active)
            self.assertTrue(all(task['status'] in reply for task in tasks))


class OneSaveRuleTest(unittest.TestCase):
    def _outputs(self, dest: str, request_id: str, name: str = 'a1.png', content: bytes = b'A1'):
        result = run_cli(['outputs', request_id, '-o', dest], FakeNet(outputs_routes({request_id: [(name, content)]})))
        self.assertEqual(result.code, 0, result.err)
        return result

    def _status(self, dest: str, request_id: str, content: bytes = b'Z1'):
        listing = {'data': {'status': 'Success', 'outputs': {'images': ['https://files.test/z1.png']}}}
        net = FakeNet([
            (lambda m, u: u.endswith(f'/tasks/openapi/{request_id}'), (200, listing)),
            (lambda m, u: u == 'https://files.test/z1.png', (200, content)),
        ])
        result = run_cli(['modelzoo-status', request_id, '-o', dest], net)
        self.assertEqual(result.code, 0, result.err)
        return result

    def test_a_directory_target_always_gets_a_request_id_folder(self) -> None:
        for call in ('outputs', 'status'):
            with tempfile.TemporaryDirectory() as tmp:
                existing = Path(tmp) / 'existing'
                existing.mkdir()
                for name in ('missing', 'results.v2', 'existing'):
                    dest = Path(tmp) / name
                    getattr(self, '_' + call)(str(dest), 'req-1')
                    self.assertTrue(list((dest / 'req-1').glob('result.png')), (call, name))
                    self.assertTrue((dest / 'req-1' / 'run.json').is_file(), (call, name))
                self.assertEqual({path.name for path in Path(tmp).iterdir()}, {'missing', 'results.v2', 'existing'})

    def test_two_downloads_into_one_directory_do_not_overwrite(self) -> None:
        for call in ('outputs', 'status'):
            with tempfile.TemporaryDirectory() as tmp:
                getattr(self, '_' + call)(tmp, 'req-a')
                getattr(self, '_' + call)(tmp, 'req-b')
                self.assertEqual(sorted(path.name for path in Path(tmp).iterdir()), ['req-a', 'req-b'])

    def test_a_named_file_is_saved_as_that_file(self) -> None:
        for call in ('outputs', 'status'):
            with tempfile.TemporaryDirectory() as tmp:
                dest = Path(tmp) / 'cat.png'
                getattr(self, '_' + call)(str(dest), 'req-1')
                self.assertTrue(dest.is_file(), call)
                self.assertEqual(sorted(path.name for path in Path(tmp).iterdir()), ['cat.png', 'cat.png.run.json'])


class BatchStatusReplyFormatTest(unittest.TestCase):
    def test_markdown_is_the_computed_reply_and_json_has_the_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'batch-status.json'
            path.write_text(json.dumps({'batch_dir': tmp, 'tasks': [{'index': 1, 'label': 'Cat', 'status': 'running'}]}), encoding='utf-8')
            md_res = run_cli(['batch-status', str(path)], FakeNet())
            json_res = run_cli(['batch-status', str(path), '--reply-format', 'json'], FakeNet())
        self.assertEqual(md_res.code, 0, md_res.err)
        self.assertEqual(json_res.code, 0, json_res.err)
        self.assertIn('still in progress', md_res.out)
        self.assertEqual(json.loads(json_res.out)['tasks'][0]['status'], 'running')


class OneTargetNumberTest(unittest.TestCase):
    def test_numeric_ids_come_from_target(self) -> None:
        self.assertEqual(target.number(' 123 '), '123')
        self.assertIsNone(target.number('12a'))
        self.assertIsNone(target.number('²'))


class StatusNextLineTest(unittest.TestCase):
    def test_path_with_space_is_quoted_and_parses_back(self) -> None:
        line = batch.status_next_line('/Users/x/Library/Application Support/bizyair/batch_runs/1')
        command = line.split('`')[1]
        self.assertEqual(shlex.split(command), ['batch-status', '/Users/x/Library/Application Support/bizyair/batch_runs/1'])


if __name__ == '__main__':
    unittest.main()
