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

from _harness import BG, PNG, FakeNet, envelope, run_cli  # noqa: E402
import api  # noqa: E402
import batch  # noqa: E402
import run_report  # noqa: E402


def _save_over_net(target: str, request_id: str, outputs=None, *, fail_urls: set[str] | None = None):
    outputs = outputs if outputs is not None else [{'object_url': 'https://files.test/a.png', 'output_ext': '.png'}]
    failing = fail_urls or set()

    def answer(_m, url, _b):
        if url in failing:
            return 500, {'message': 'download failed'}
        return 200, PNG

    net = FakeNet([(lambda _m, u: u.startswith('https://files.test/'), answer)])
    with mock.patch('urllib.request.urlopen', net), mock.patch('time.sleep'):
        try:
            return api.save_outputs(outputs, api.output_destination(target), request_id, slug='57827', prompt='cat')
        finally:
            net.close()


class AppRunManifestTest(unittest.TestCase):
    def test_manifest_is_written_where_batch_expects_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / 'task-01-output'
            manifest = _save_over_net(str(out_dir), 'req-1')
            self.assertEqual(Path(manifest['manifest_path']).resolve(), (out_dir / 'req-1' / 'run.json').resolve())
            loaded, error, detail = batch.inspect_task_run_manifest(str(out_dir), 'req-1')
            self.assertIsNone(error, detail)
            self.assertEqual((loaded or {}).get('request_id'), 'req-1')
            self.assertEqual((loaded or {}).get('saved_files'), manifest['saved_files'])

    def test_output_file_path_uses_sidecar_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'result.png'
            manifest = _save_over_net(str(target), 'req-2')
            sidecar = Path(tmp) / 'result.png.run.json'
            self.assertEqual(Path(manifest['manifest_path']).resolve(), sidecar.resolve())
            self.assertTrue(target.is_file())
            self.assertEqual(target.read_bytes(), PNG)
            loaded, error, _ = batch.inspect_task_run_manifest(str(target), 'req-2')
            self.assertIsNone(error)
            self.assertEqual((loaded or {}).get('request_id'), 'req-2')

    def test_two_file_outputs_do_not_share_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            first, second = Path(tmp) / 'first.png', Path(tmp) / 'second.png'
            _save_over_net(str(first), 'req-a')
            _save_over_net(str(second), 'req-b')
            first_manifest, first_error, _ = batch.inspect_task_run_manifest(str(first), 'req-a')
            second_manifest, second_error, _ = batch.inspect_task_run_manifest(str(second), 'req-b')
            self.assertIsNone(first_error)
            self.assertIsNone(second_error)
            self.assertEqual((first_manifest or {}).get('request_id'), 'req-a')
            self.assertEqual((second_manifest or {}).get('request_id'), 'req-b')

    def test_manifest_lookup_uses_the_request_id_not_the_newest_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            _save_over_net(tmp, 'req-old')
            _save_over_net(tmp, 'req-new')
            loaded, error, _ = batch.inspect_task_run_manifest(tmp, 'req-old')
            self.assertIsNone(error)
            self.assertEqual(loaded['request_id'], 'req-old')
            self.assertEqual(batch.inspect_task_run_manifest(tmp, 'req-none')[1], 'run_manifest_missing')

    def test_dotted_directory_uses_run_json_not_sidecar(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / 'task.v1'
            manifest = _save_over_net(str(out_dir), 'req-dir')
            self.assertEqual(Path(manifest['manifest_path']).resolve(), (out_dir / 'req-dir' / 'run.json').resolve())
            loaded, error, _ = batch.inspect_task_run_manifest(str(out_dir), 'req-dir')
            self.assertIsNone(error)
            self.assertEqual((loaded or {}).get('request_id'), 'req-dir')

    def test_failed_download_stays_out_of_saved_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            manifest = _save_over_net(tmp, 'req-x', outputs=[{'object_url': 'not-a-real-url', 'output_ext': '.png'}])
        self.assertEqual(manifest['saved_files'], [])
        self.assertEqual(len(manifest['download_errors']), 1)
        self.assertIn('error', manifest['download_errors'][0])

    def test_partial_failure_is_recorded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            manifest = _save_over_net(
                tmp,
                'req-p',
                outputs=[
                    {'object_url': 'https://files.test/a.png', 'output_ext': '.png'},
                    {'object_url': 'https://files.test/b.png', 'output_ext': '.png'},
                ],
                fail_urls={'https://files.test/b.png'},
            )
        self.assertEqual(len(manifest['saved_files']), 1)
        self.assertEqual(len(manifest['download_errors']), 1)
        self.assertEqual(manifest['download_errors'][0]['url'], 'https://files.test/b.png')

    def test_modelzoo_outputs_use_the_same_saver(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            manifest = _save_over_net(
                str(Path(tmp) / 'out.png'),
                'req-mz',
                outputs={'images': ['https://files.test/a.png'], 'texts': ['hello']},
            )
            self.assertEqual(Path(manifest['manifest_path']).name, 'out.png.run.json')
            self.assertEqual(len(manifest['saved_files']), 2)
            self.assertTrue((Path(tmp) / 'out.png').is_file())

    def test_manifest_validation_accepts_object_and_rejects_bad_shapes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            valid = Path(tmp) / 'ok'
            valid.mkdir()
            (valid / 'run.json').write_text(json.dumps({'request_id': 'ok', 'saved_files': []}), encoding='utf-8')
            loaded, error, _ = batch.inspect_task_run_manifest(tmp, 'ok')
            self.assertIsNone(error)
            self.assertEqual((loaded or {}).get('request_id'), 'ok')

            for bad_id, content in (('arr', '[]'), ('empty', '{}'), ('broken', '{not-json')):
                folder = Path(tmp) / bad_id
                folder.mkdir()
                (folder / 'run.json').write_text(content, encoding='utf-8')
                _, bad_error, _ = batch.inspect_task_run_manifest(tmp, bad_id)
                self.assertIsNotNone(bad_error, bad_id)


class EndpointRoutingTest(unittest.TestCase):
    def test_batch_task_for_a_route_runs_modelzoo_run_on_its_endpoint(self) -> None:
        command = batch.task_command('bpro-t2i', {'prompt': 'a cat', 'seed': 0}, task_index=1, phase='batch_run')
        self.assertEqual(command, ['modelzoo-run', 'qwen-image-2-1-official/text-to-image', '--param', 'prompt=a cat', '--param', 'seed=0'])

    def test_batch_task_for_an_endpoint_runs_modelzoo_run(self) -> None:
        command = batch.task_command(BG, {'image_urls': ['https://example.com/a.png']}, task_index=1, phase='batch_run')
        self.assertEqual(command, ['modelzoo-run', BG, '--image-url', 'https://example.com/a.png'])

    def test_batch_task_for_an_app_runs_run(self) -> None:
        command = batch.task_command('57862', {'prompt': 'a cat', 'image': 'a.png', 'random_seed': True, 'sync': True}, task_index=1, phase='batch_run')
        self.assertEqual(command, ['run', '57862', '--prompt', 'a cat', '--random-seed', '--image', 'a.png', '--sync'])

    def test_batch_prefill_accepts_endpoint(self) -> None:
        routes = {
            f'https://meta.bizyair.ai/v1/modelzoo/detail/{BG}': {
                'data': {'input_params': [{'field_name': 'model', 'field_type': 'combo', 'field_options': {'values': ['Light', 'Portrait']}}]},
            },
            f'https://pricing.bizyair.ai/v1/modelzoo/indicative_price/{BG}': {'data': {'result': '53'}},
        }
        tasks_json = json.dumps([{'model': BG, 'param': ['model=Portrait']}])
        result = run_cli(['batch-prefill', '--model', BG, '--batch-json', tasks_json], FakeNet(routes))
        self.assertEqual(result.code, 0, result.err)
        payload = json.loads(result.out)
        self.assertEqual(payload['tasks'][0]['card_markdown'].count('PRICE: {"basis":"estimate","usd":0.053'), 1)
        self.assertEqual(payload['tasks'][0]['model'], BG)
        self.assertIn(BG, payload['tasks'][0]['card_markdown'])
        self.assertIn('`model` = Portrait', payload['tasks'][0]['card_markdown'])

    def test_batch_prefill_ai_app_card_has_runtime_price(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/webapp/57862/detail': envelope({'id': 57862, 'name': 'Cool App', 'input_nodes': []}),
        }
        result = run_cli(['batch-prefill', '--model', '57862', '--batch-json', json.dumps([{'model': '57862'}])], FakeNet(routes))
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(json.loads(result.out)['tasks'][0]['card_markdown'].count('PRICE: {"basis":"runtime"}'), 1)

    def test_batch_status_prints_batch_total_when_done(self) -> None:
        done = (
            'RESULT: {"status":"BatchDone","tasks":2,"succeeded":1,"balance_change_usd":-0.38,'
            '"balance_before_usd":0.5,"balance_usd":0.12,"balance_note":"%s"}' % run_report.BALANCE_NOTE
        )
        routes = {'https://api.bizyair.ai/v1/wallet': envelope({'recharge_balance_amount': 120, 'gift_balance_amount': 0})}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'batch-status.json'
            for statuses, expect in ((['completed', 'failed'], done), (['completed', 'running'], '')):
                tasks = [{'index': i, 'status': st} for i, st in enumerate(statuses, 1)]
                path.write_text(json.dumps({'batch_dir': tmp, 'tasks': tasks, 'balance_before_credits': 500}), encoding='utf-8')
                result = run_cli(['batch-status', str(path), '--reply-format', 'json'], FakeNet(routes))
                self.assertEqual(result.code, 0, result.err)
                self.assertEqual(result.err.strip(), expect)

    def test_windows_pid_check_checks_alive_and_dead_without_killing(self) -> None:
        import ctypes

        for exit_code, expected in ((259, True), (0, False)):
            closed: list[int] = []

            class FakeKernel32:
                def OpenProcess(self, access, inherit, pid):
                    return 99

                def GetExitCodeProcess(self, handle, code_ptr):
                    code_ptr._obj.value = exit_code
                    return 1

                def CloseHandle(self, handle):
                    closed.append(handle)
                    return 1

            with self.subTest(exit_code=exit_code), \
                    mock.patch.object(batch.os, 'name', 'nt'), \
                    mock.patch.object(batch.os, 'kill') as kill, \
                    mock.patch.object(ctypes, 'windll', type('W', (), {'kernel32': FakeKernel32()})(), create=True):
                self.assertIs(batch.pid_is_alive(4321), expected)
                kill.assert_not_called()
                self.assertEqual(closed, [99])


if __name__ == '__main__':
    unittest.main(verbosity=2)
