from __future__ import annotations

import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import BG, PNG, FakeNet, envelope, run_cli  # noqa: E402
import account  # noqa: E402
import api  # noqa: E402
import batch  # noqa: E402
import catalog  # noqa: E402
import common  # noqa: E402
import gallery  # noqa: E402
import hub  # noqa: E402
import personal  # noqa: E402
import publish  # noqa: E402


class WalletBalanceTest(unittest.TestCase):
    def test_recharge_balance_is_summed_with_gift(self) -> None:
        net = FakeNet({'https://api.bizyair.ai/v1/wallet': envelope({'recharge_balance': 8982, 'gift_balance': 0})})
        result = run_cli(['wallet', '--reply-format', 'json'], net)
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(json.loads(result.out)['wallet']['total_balance'], 8982)
        self.assertEqual(json.loads(result.out)['wallet']['total_usd'], '$8.982')

    def test_legacy_charge_balance_still_works(self) -> None:
        net = FakeNet({'https://api.bizyair.ai/v1/wallet': envelope({'charge_balance': 100, 'gift_balance': 23})})
        result = run_cli(['wallet', '--reply-format', 'json'], net)
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(json.loads(result.out)['wallet']['total_balance'], 123)
        self.assertEqual(json.loads(result.out)['wallet']['total_usd'], '$0.123')


class ImageUrlsTest(unittest.TestCase):
    def test_modelzoo_run_reads_image_urls_flag(self) -> None:
        routes = {
            f'https://meta.bizyair.ai/v1/modelzoo/detail/{BG}': {
                'data': {'input_params': [{'field_name': 'image_urls', 'field_type': 'images', 'required': True}]},
            },
        }
        result = run_cli(['modelzoo-run', BG, '--image-url', 'https://example.com/a.png'], FakeNet(routes))
        self.assertEqual(result.code, 3, result.err)
        self.assertIn('https://example.com/a.png', result.out)


class TasksParsingTest(unittest.TestCase):
    def test_outputs_download_failure_is_visible_and_nonzero(self) -> None:
        routes = [
            (
                lambda _m, u: u.endswith('/v1/webapp/task/openapi/req123/outputs'),
                (200, envelope({'outputs': [{'object_url': 'https://files.test/a.png', 'output_ext': '.png'}]})),
            ),
            (lambda _m, u: u == 'https://files.test/a.png', (500, {'message': 'disk full'})),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            result = run_cli(['outputs', 'req123', '-o', tmp, '--reply-format', 'markdown'], FakeNet(routes))
            self.assertEqual(result.code, 1)
            self.assertIn('Download failed', result.out)


class WindowsStatusLockTest(unittest.TestCase):
    def test_windows_lock_uses_msvcrt_lock_then_unlock(self) -> None:
        fake = types.SimpleNamespace(LK_LOCK=1, LK_UNLCK=2, locking=mock.Mock())
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(batch, 'os', types.SimpleNamespace(name='nt', SEEK_END=2)), \
                mock.patch.object(batch, 'fcntl', None), \
                mock.patch.dict(sys.modules, {'msvcrt': fake}):
            with batch.batch_status_lock(Path(tmp) / 'batch-status.json'):
                pass
        self.assertEqual(fake.locking.call_count, 2)
        self.assertEqual(fake.locking.call_args_list[0].args[1], fake.LK_LOCK)
        self.assertEqual(fake.locking.call_args_list[1].args[1], fake.LK_UNLCK)


class DefaultOutputTest(unittest.TestCase):
    def test_new_run_dirs_are_unique(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'BIZYAIR_OUTPUT_DIR': tmp}):
            first = api.new_run_dir('app', 'req-a')
            second = api.new_run_dir('app', 'req-b')
        self.assertNotEqual(first, second)
        self.assertTrue(first.name.endswith('req-a'))
        self.assertTrue(second.name.endswith('req-b'))

    def test_modelzoo_default_manifest_has_unique_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'BIZYAIR_OUTPUT_DIR': tmp}):
            one = api.save_outputs({}, None, 'r1', slug='s')
            two = api.save_outputs({}, None, 'r2', slug='s')
        self.assertNotEqual(one['manifest_path'], two['manifest_path'])
        self.assertIn('r1', one['manifest_path'])
        self.assertIn('r2', two['manifest_path'])

    def test_save_outputs_records_resolved_source_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'poster-v1.png'
            src.write_bytes(PNG)
            out = api.output_destination(str(Path(tmp) / 'poster-v2.png'))
            manifest = api.save_outputs({}, out, 'r-edit', slug='edit', source_files=[str(src)])
            saved_manifest = json.loads(Path(manifest['manifest_path']).read_text(encoding='utf-8'))
            self.assertEqual(saved_manifest['source_files'], [str(src.resolve())])

            plain = api.save_outputs({}, api.output_destination(str(Path(tmp) / 'plain.png')), 'r-plain', slug='t2i')
            self.assertNotIn('source_files', json.loads(Path(plain['manifest_path']).read_text(encoding='utf-8')))


class HubPageLinkTest(unittest.TestCase):
    def test_app_without_version_has_no_page_link(self) -> None:
        self.assertIsNone(hub.page_url_for({'id': 123, 'type': 'Application', 'versions': []}))


class CatalogTest(unittest.TestCase):
    def test_zero_price_is_kept(self) -> None:
        text = catalog.modelzoo_markdown([{'endpoint': 'e', 'display_name': 'n', 'min_credits': 0}], 1)
        self.assertIn('| $0.000 |', text)
        self.assertNotIn('| - | $0.000 |', text)

    def test_truncated_header(self) -> None:
        text = catalog.modelzoo_markdown([], 100, truncated=True)
        self.assertIn('exported 0', text)
        self.assertIn('truncated', text)


class PublishObjectKeyTest(unittest.TestCase):
    def test_commit_uses_upload_returned_object_key(self) -> None:
        routes = [
            (lambda m, u: m == 'GET' and '/v1/dict' in u, (200, envelope({'base_models': ['SDXL']}))),
            (lambda m, u: m == 'GET' and '/bizy_models/exists' in u, (404, {'message': 'not found'})),
            (lambda m, u: m == 'GET' and '/v1/files/' in u, (200, envelope({'file': {'object_key': 'old-key'}, 'storage': {}}))),
            (lambda m, u: m == 'POST' and u.endswith('/v1/files'), (200, envelope({'file': {'object_key': 'new-key'}}))),
            (lambda m, u: m == 'POST' and u.endswith('/v1/bizy_models'), (200, envelope({'id': 99, 'name': 'probe', 'type': 'LoRA'}))),
            (lambda m, u: m == 'GET' and '/upload/token' in u, (200, envelope({'file': {'object_key': 'covers/c.png', 'access_key_id': 'a', 'access_key_secret': 'b', 'security_token': 'c'}, 'storage': {'bucket': 'bk', 'endpoint': 'oss.test'}}))),
            (lambda m, u: m == 'PUT' and 'oss.test' in u, (200, b'')),
            (lambda m, u: m == 'POST' and '/input_resource/commit' in u, (200, envelope({'url': 'https://cdn.test/c.png'}))),
        ]
        net = FakeNet(routes)
        with tempfile.TemporaryDirectory() as tmp:
            model = Path(tmp) / 'a.safetensors'
            model.write_bytes(b'weights')
            cover = Path(tmp) / 'cover.png'
            cover.write_bytes(PNG)
            result = run_cli(
                ['model-publish', '-n', 'probe', '-t', 'LoRA', '-p', str(model), '-b', 'SDXL', '-cover', str(cover), '--confirm-publish'],
                net,
                patches=(mock.patch.object(publish.oss_multipart, 'upload_model_file', return_value={'object_key': 'new-key'}),),
            )
        self.assertEqual(result.code, 0, result.err)
        commits = [body for m, u, body in net.requests if m == 'POST' and u.endswith('/v1/files')]
        self.assertEqual(len(commits), 1)
        self.assertEqual(commits[0]['object_key'], 'new-key')


class WorkflowFallbackTest(unittest.TestCase):
    def test_download_workflow_fallback_uses_selected_version_id(self) -> None:
        detail = {
            'id': 56975,
            'name': 'Demo Workflow',
            'type': 'Workflow',
            'versions': [
                {'id': 111, 'version': 'v1', 'public': True, 'available': True},
                {'id': 222, 'version': 'v2', 'public': True, 'available': True},
            ],
        }
        workflow_doc = {'nodes': [{'id': 1, 'type': 'LoadImage'}], 'links': []}
        routes = {
            'https://meta.bizyair.ai/v1/bizy_models/56975/detail': envelope(detail),
            'https://meta.bizyair.ai/v1/webapp/56975/detail': (404, {'message': 'not found'}),
            'https://meta.bizyair.ai/v1/bizy_models/versions/222': envelope({'id': 222, 'version': 'v2'}),
            'https://meta.bizyair.ai/v1/bizy_models/versions/222/workflow': (404, {'message': 'not found'}),
            'https://meta.bizyair.ai/v1/webapp/222/detail': envelope({'id': 222, 'web_app_workflow_url': 'https://storage.bizyair.ai/w2.json'}),
            'https://storage.bizyair.ai/w2.json': workflow_doc,
        }
        net = FakeNet(routes)
        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / 'exported.json'
            result = run_cli(['download-workflow', '56975', '--version', 'v2', '-o', str(out_file)], net)
            self.assertEqual(result.code, 0, result.err)
            self.assertEqual(json.loads(out_file.read_text(encoding='utf-8')), workflow_doc)
        self.assertTrue(any(u.endswith('/v1/webapp/222/detail') for u in net.urls()))
        self.assertFalse(any('/111/' in u or u.endswith('/111') for u in net.urls()))


class CommonCommandTest(unittest.TestCase):
    def test_command_uses_current_python_and_quotes_spaces(self) -> None:
        command = common.local_script_command('dispatch.py', 'a b')
        self.assertIn(sys.executable, command)
        self.assertIn("'a b'", command)


class ModelZooCardTest(unittest.TestCase):
    def test_image_card_shows_local_file_not_sample_url(self) -> None:
        routes = {
            f'https://meta.bizyair.ai/v1/modelzoo/detail/{BG}': {
                'data': {'input_params': [
                    {'field_name': 'image_urls', 'field_type': 'images', 'required': True, 'field_value': ['https://example.com/sample.png']},
                ]},
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / 'local.png'
            image.write_bytes(PNG)
            result = run_cli(['modelzoo-run', BG, '--image', str(image)], FakeNet(routes))
        self.assertEqual(result.code, 3, result.err)
        self.assertIn(f'<local file: {image}>', result.out)
        self.assertNotIn('https://example.com/sample.png', result.out)


class PersonalDisplayTest(unittest.TestCase):
    def test_missing_total_does_not_render_none(self) -> None:
        payload = {
            'scope': 'my-published',
            'sources': {
                'creations': {'requested': True, 'total': None, 'count': 2, 'error': None},
                'assets': {'requested': True, 'total': None, 'count': 0, 'error': 'HTTP 500'},
            },
            'groups': {},
        }
        text = personal.build_list_markdown(payload)
        self.assertNotIn('None', text)
        self.assertIn('Works not returned by the API', text)
        self.assertIn('Models/AI apps/workflows not returned by the API', text)

        empty_ok = {
            'scope': 'my-forked',
            'sources': {
                'creations': {'requested': True, 'total': None, 'count': 0, 'error': None},
            },
            'groups': {},
        }
        empty_text = personal.build_list_markdown(empty_ok)
        self.assertIn('Works 0', empty_text)
        self.assertNotIn('not returned by the API', empty_text)

    def test_generated_empty_state_mentions_no_works_without_playground_hint(self) -> None:
        text = gallery.build_my_generated_markdown({'query': {'status': 'all'}, 'counts': {}, 'results': []})
        self.assertIn('No works under this filter', text)
        self.assertNotIn('PLAYGROUND', text)


class NotificationLabelTest(unittest.TestCase):
    def test_type_two_is_credits_not_follow(self) -> None:
        items = account.summarize_notifications({'notifications': [{'id': 1, 'type': 2, 'title': 'Redeemed successfully: Credits'}]})
        self.assertEqual(items[0]['type_label'], 'Credits')


class BatchGateTest(unittest.TestCase):
    def test_zero_concurrency_exits_two_before_confirm_gate(self) -> None:
        net = FakeNet()
        result = run_cli(['batch-run', '--batch-json', '[]', '--batch-concurrency', '0'], net)
        self.assertEqual(result.code, 2)
        self.assertIn('--batch-concurrency', result.err)
        self.assertEqual(net.requests, [])


class LimitValidationTest(unittest.TestCase):
    def test_negative_limit_exits_two_without_request(self) -> None:
        for argv in (['gallery', '--limit', '-1'], ['modelzoo-list', '--limit', '-1']):
            with self.subTest(argv=argv):
                net = FakeNet()
                result = run_cli(argv, net)
                self.assertEqual(result.code, 2)
                self.assertEqual(net.requests, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
