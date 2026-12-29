from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import BG, PNG, FakeNet, envelope, modelzoo_routes, oss_upload_routes, outputs_routes, run_cli, run_quoted  # noqa: E402

RID = '8a24b1e0-1111-2222-3333-444455556666'
OUTPUT = {'object_url': 'https://cdn.example/a.png', 'output_ext': '.png'}


def _task_net() -> FakeNet:
    return FakeNet([
        (lambda _m, u: u.endswith('/outputs'), (200, {'data': {'outputs': [OUTPUT]}})),
        (lambda _m, u: u.endswith(RID), (200, {'data': {'status': 'Success', 'expired_at': '2026-12-23T00:00:00Z'}})),
    ])


class OutputSaveLayoutTest(unittest.TestCase):
    def _outputs(self, dest: str, request_id: str, name: str = 'a1.png', content: bytes = b'A1'):
        result = run_cli(['outputs', request_id, '-o', dest], FakeNet(outputs_routes({request_id: [(name, content)]})))
        self.assertEqual(result.code, 0, result.err)
        return result

    def _status(self, dest: str, request_id: str, content: bytes = b'Z1'):
        listing = {'data': {'status': 'Success', 'outputs': {'images': ['https://files.test/z1.png']}}}
        net = FakeNet([
            (lambda _m, u: u.endswith(f'/tasks/openapi/{request_id}'), (200, listing)),
            (lambda _m, u: u == 'https://files.test/z1.png', (200, content)),
        ])
        result = run_cli(['modelzoo-status', request_id, '-o', dest], net)
        self.assertEqual(result.code, 0, result.err)
        return result

    def test_output_target_directory_and_named_file_layouts(self) -> None:
        for call in ('outputs', 'status'):
            with tempfile.TemporaryDirectory() as tmp:
                existing = Path(tmp) / 'existing'
                existing.mkdir()
                for name in ('missing', 'results.v2', 'existing'):
                    dest = Path(tmp) / name
                    getattr(self, '_' + call)(str(dest), 'req-1', content=b'REQ1')
                    self.assertEqual((dest / 'req-1' / 'result.png').read_bytes(), b'REQ1', (call, name))
                    manifest = json.loads((dest / 'req-1' / 'run.json').read_text(encoding='utf-8'))
                    self.assertTrue(Path(manifest['saved_files'][0]).is_file(), (call, name))
                getattr(self, '_' + call)(str(existing), 'req-2', content=b'REQ2')
                self.assertEqual((existing / 'req-1' / 'result.png').read_bytes(), b'REQ1', call)
                self.assertEqual((existing / 'req-2' / 'result.png').read_bytes(), b'REQ2', call)
                self.assertEqual({path.name for path in Path(tmp).iterdir()}, {'missing', 'results.v2', 'existing'})

                named = Path(tmp) / 'cat.png'
                getattr(self, '_' + call)(str(named), 'req-1', content=b'CAT')
                self.assertEqual(named.read_bytes(), b'CAT', call)
                self.assertTrue((Path(tmp) / 'cat.png.run.json').is_file(), call)

    def test_outputs_preserves_temp_and_rgthree_urls_in_api_order(self) -> None:
        items = [
            ('a_temp_00001.png', b'T1'),
            ('rgthree.compare_temp_x.png', b'T2'),
            ('result.png', b'T3'),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            res = run_cli(['outputs', 'req-ord', '-o', tmp], FakeNet(outputs_routes({'req-ord': items})))
            self.assertEqual(res.code, 0, res.err)
            manifest = json.loads((Path(tmp) / 'req-ord' / 'run.json').read_text(encoding='utf-8'))
            self.assertEqual(len(manifest['saved_files']), 3)
            self.assertEqual([Path(p).read_bytes() for p in manifest['saved_files']], [b'T1', b'T2', b'T3'])

    def test_modelzoo_runs_get_unique_default_dirs_and_record_source_files(self) -> None:
        def _mz_net(request_id: str) -> FakeNet:
            routes = {**oss_upload_routes(), **modelzoo_routes((BG,))}
            routes[f'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/{BG}'] = {'data': {'request_id': request_id}}
            routes[f'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/{request_id}'] = {
                'data': {'status': 'Success', 'outputs': {'images': [f'https://files.test/{request_id}.png']}},
            }
            routes[f'https://files.test/{request_id}.png'] = PNG
            routes['https://api.bizyair.ai/v1/wallet'] = envelope({'recharge_balance_amount': 1000, 'gift_balance_amount': 0})
            return FakeNet(routes)

        with tempfile.TemporaryDirectory() as tmp:
            out_root = Path(tmp) / 'default_outs'
            src = Path(tmp) / 'poster-v1.png'
            src.write_bytes(PNG)
            r1 = run_quoted(['modelzoo-run', BG, '--image', str(src)], _mz_net('r-one'), env={'BIZYAIR_OUTPUT_DIR': str(out_root)})
            r2 = run_quoted(['modelzoo-run', BG, '--image', str(src)], _mz_net('r-two'), env={'BIZYAIR_OUTPUT_DIR': str(out_root)})
            self.assertEqual(r1.code, 0, r1.err)
            self.assertEqual(r2.code, 0, r2.err)
            manifests = sorted(out_root.rglob('run.json'))
            self.assertEqual(len(manifests), 2)
            self.assertNotEqual(manifests[0].parent, manifests[1].parent)
            m1_raw = manifests[0].read_text(encoding='utf-8')
            self.assertNotIn('data:image/', m1_raw)
            m1 = json.loads(m1_raw)
            self.assertEqual(m1['source_files'], [str(src.resolve())])
            self.assertIn('https://storage.bizyair.ai/inputs/poster-v1.png', m1_raw)

            plain_out = Path(tmp) / 'plain.png'
            routes_txt = {
                'https://meta.bizyair.ai/v1/modelzoo/detail/demo/t2i': {'data': {'display_name': 'Demo', 'input_params': [{'field_name': 'prompt', 'field_type': 'string', 'required': True}]}},
                'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/demo/t2i': {'data': {'request_id': 'r-plain'}},
                'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/r-plain': {'data': {'status': 'Success', 'outputs': {'images': ['https://files.test/r-plain.png']}}},
                'https://files.test/r-plain.png': PNG,
                'https://api.bizyair.ai/v1/wallet': envelope({'recharge_balance_amount': 1000, 'gift_balance_amount': 0}),
            }
            r_plain = run_quoted(['modelzoo-run', 'demo/t2i', '--param', 'prompt=cat', '-o', str(plain_out)], FakeNet(routes_txt))
            self.assertEqual(r_plain.code, 0, r_plain.err)
            self.assertNotIn('source_files', json.loads((Path(tmp) / 'plain.png.run.json').read_text(encoding='utf-8')))


class TaskStatusAndOutputsTest(unittest.TestCase):
    def test_status_and_outputs_markdown_render_core_facts(self) -> None:
        net_status = FakeNet([(lambda _m, u: '/v1/webapp/task/openapi/abc' in u, (200, envelope({'status': 'Preparing'})))])
        res_status = run_cli(['status', 'abc', '--reply-format', 'markdown'], net_status)
        self.assertEqual(res_status.code, 0, res_status.err)
        self.assertFalse(res_status.out.lstrip().startswith('{'))
        self.assertIn('abc', res_status.out)
        self.assertIn('Preparing environment', res_status.out)

        net_out = FakeNet([(
            lambda _m, u: u.endswith('/v1/webapp/task/openapi/abc/outputs'),
            (200, envelope({'outputs': [{'object_url': 'https://storage.bizyair.ai/a.png', 'output_ext': '.png'}]})),
        )])
        res_out = run_cli(['outputs', 'abc', '--reply-format', 'markdown'], net_out)
        self.assertEqual(res_out.code, 0, res_out.err)
        self.assertFalse(res_out.out.lstrip().startswith('{'))
        self.assertIn('abc', res_out.out)
        self.assertIn('![output](https://storage.bizyair.ai/a.png)', res_out.out)

    def test_outputs_expiry_and_fallback_when_status_fails(self) -> None:
        res_ok = run_cli(['outputs', RID, '--reply-format', 'json'], _task_net())
        self.assertEqual(res_ok.code, 0, res_ok.err)
        payload_ok = json.loads(res_ok.out)
        self.assertEqual(payload_ok['expired_at'], '2026-12-23T00:00:00Z')
        self.assertIn('2026-12-23T00:00:00Z', payload_ok['reply_markdown'])

        net_no_status = FakeNet([(lambda _m, u: u.endswith('/outputs'), (200, {'data': {'outputs': [OUTPUT]}}))])
        res_no_status = run_cli(['outputs', RID, '--reply-format', 'json'], net_no_status)
        self.assertEqual(res_no_status.code, 0, res_no_status.err)
        payload_no_status = json.loads(res_no_status.out)
        self.assertEqual(payload_no_status['outputs'], [OUTPUT])
        self.assertNotIn('expired_at', payload_no_status)

    def test_outputs_download_failures_exit_1_with_outputs_hint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            blocker = Path(tmp) / 'blocker'
            blocker.write_text('x', encoding='utf-8')
            res_fs = run_cli(['outputs', RID, '-o', str(blocker / 'x'), '--reply-format', 'json'], _task_net())
        self.assertEqual(res_fs.code, 1)
        payload = json.loads(res_fs.out)
        self.assertTrue(payload.get('download_error'))
        self.assertEqual(payload['outputs'], [OUTPUT])
        self.assertIn('outputs', payload['hint'])
        self.assertIn(payload['download_error'], payload['reply_markdown'])
        self.assertIn(payload['hint'], payload['reply_markdown'])

        routes_500 = [
            (lambda _m, u: u.endswith('/v1/webapp/task/openapi/req123/outputs'), (200, envelope({'outputs': [{'object_url': 'https://files.test/a.png', 'output_ext': '.png'}]}))),
            (lambda _m, u: u == 'https://files.test/a.png', (500, {'message': 'disk full'})),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            res_500 = run_cli(['outputs', 'req123', '-o', tmp, '--reply-format', 'json'], FakeNet(routes_500))
        self.assertEqual(res_500.code, 1)
        payload_500 = json.loads(res_500.out)
        self.assertTrue(payload_500.get('download_error'))
        self.assertIn('outputs', payload_500['hint'])

    def test_status_404_hints_modelzoo_status_only_on_404(self) -> None:
        res_404 = run_cli(['status', RID, '--reply-format', 'json'], FakeNet([(lambda _m, _u: True, (404, {'message': 'not found'}))]))
        self.assertEqual(res_404.code, 1)
        payload_404 = json.loads(res_404.out)
        self.assertIn('modelzoo-status', payload_404['hint'])
        self.assertIn('modelzoo-status', payload_404['reply_markdown'])

        res_500 = run_cli(['status', RID], FakeNet([(lambda _m, _u: True, (500, {'message': 'boom'}))]))
        self.assertEqual(res_500.code, 1)
        self.assertNotIn('modelzoo-status', res_500.out)


if __name__ == '__main__':
    unittest.main()
