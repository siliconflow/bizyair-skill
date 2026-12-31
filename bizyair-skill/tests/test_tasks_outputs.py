from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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

        out_404 = run_cli(['outputs', RID], FakeNet([(lambda _m, _u: True, (404, {'message': 'not found'}))]))
        self.assertEqual(out_404.code, 1)
        self.assertIn('Lookup failed: not found', out_404.out)
        self.assertIn('modelzoo-status', out_404.out)

    def test_download_scheme_extension_idempotent_retry_and_overwrite_guard(self) -> None:
        import api

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                api.download_file('file:///etc/passwd', str(Path(tmp) / 'bad.png'))

            self.assertIsNone(api.normalize_output_extension('../../etc/passwd'))
            self.assertEqual(api.normalize_output_extension('PNG'), '.png')

            sub = Path(tmp) / 'sub'
            self.assertEqual(api.output_destination(str(sub)).folder('..').resolve(), sub.resolve())
            with mock.patch.dict(os.environ, {'BIZYAIR_OUTPUT_DIR': tmp}):
                flat = api.new_run_dir('bizyair/z-image-turbo/text-to-image', 'r1')
                self.assertEqual(flat.parent, Path(tmp).resolve())
                self.assertIn('bizyair-z-image-turbo-text-to-image', flat.name)

            cap = Path(tmp) / 'caption.txt'
            res_txt = run_cli(['modelzoo-status', 'req-txt-1', '-o', str(cap)], FakeNet({
                'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/req-txt-1': {'data': {'status': 'Success', 'outputs': {'texts': ['hello caption']}}},
            }))
            self.assertEqual(res_txt.code, 0, res_txt.err)
            self.assertEqual(json.loads(res_txt.out)['saved_files'], [str(cap.resolve())])
            self.assertEqual(cap.read_text(encoding='utf-8'), 'hello caption')

            notes = Path(tmp) / 'notes.txt'
            res_txts = run_cli(['modelzoo-status', 'req-txt-2', '-o', str(notes)], FakeNet({
                'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/req-txt-2': {'data': {'status': 'Success', 'outputs': {'texts': ['one', 'two']}}},
            }))
            self.assertEqual(res_txts.code, 0, res_txts.err)
            self.assertEqual(
                json.loads(res_txts.out)['saved_files'],
                [str((Path(tmp) / 'notes-01.txt').resolve()), str((Path(tmp) / 'notes-02.txt').resolve())],
            )

            d = Path(tmp) / 'partial'
            two_items = [
                {'object_url': 'https://files.test/1.png', 'output_ext': '.png'},
                {'object_url': 'https://files.test/2.png', 'output_ext': '.png'},
            ]
            r1 = run_cli(['outputs', 'req-p1', '-o', str(d), '--reply-format', 'json'], FakeNet([
                (lambda _m, u: u.endswith('/outputs'), (200, envelope({'outputs': two_items}))),
                (lambda _m, u: u == 'https://files.test/1.png', (200, PNG)),
                (lambda _m, u: u == 'https://files.test/2.png', (500, {'message': 'temp'})),
            ]))
            self.assertEqual(r1.code, 1)
            r2 = run_cli(['outputs', 'req-p1', '-o', str(d), '--reply-format', 'json'], FakeNet([
                (lambda _m, u: u.endswith('/outputs'), (200, envelope({'outputs': two_items}))),
                (lambda _m, u: u == 'https://files.test/1.png', (200, PNG)),
                (lambda _m, u: u == 'https://files.test/2.png', (200, PNG)),
            ]))
            self.assertEqual(r2.code, 0, r2.err)
            self.assertEqual(len(json.loads(r2.out)['saved_files']), 2)

            named = Path(tmp) / 'cat.png'
            named.write_bytes(b'OLD')
            old_manifest = Path(tmp) / 'cat.png.run.json'
            old_manifest.write_text(json.dumps({'request_id': 'old-req'}) + '\n', encoding='utf-8')
            res_diff = run_cli(['modelzoo-status', 'new-req', '-o', str(named)], FakeNet({
                'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/new-req': {'data': {'status': 'Success', 'outputs': {'images': ['https://files.test/new.png']}}},
                'https://files.test/new.png': (200, PNG),
            }))
            self.assertEqual(res_diff.code, 1)
            self.assertTrue(json.loads(res_diff.out)['download_errors'])
            self.assertEqual(named.read_bytes(), b'OLD')
            self.assertEqual(json.loads(old_manifest.read_text(encoding='utf-8'))['request_id'], 'old-req')

            orphan = Path(tmp) / 'photo.png'
            orphan.write_bytes(b'KEEP')
            res_err = run_cli(['modelzoo-status', 'req-500', '-o', str(orphan)], FakeNet({
                'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/req-500': {'data': {'status': 'Success', 'outputs': {'images': ['https://files.test/new.png']}}},
                'https://files.test/new.png': (500, {'message': 'temp'}),
            }))
            self.assertEqual(res_err.code, 1)
            self.assertFalse((Path(tmp) / 'photo.png.run.json').exists())
            self.assertEqual(orphan.read_bytes(), b'KEEP')

            stale_target = Path(tmp) / 'stale.png'
            stale_manifest = Path(tmp) / 'stale.png.run.json'
            stale_manifest.write_text(json.dumps({'request_id': 'old-stale'}) + '\n', encoding='utf-8')
            stale_net = FakeNet({
                'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/new-stale': {'data': {'status': 'Success', 'outputs': {'images': ['https://files.test/stale-new.png']}}},
                'https://files.test/stale-new.png': (200, PNG),
            })
            res_stale = run_cli(['modelzoo-status', 'new-stale', '-o', str(stale_target)], stale_net)
            self.assertEqual(res_stale.code, 1)
            stale_payload = json.loads(res_stale.out)
            self.assertEqual(stale_payload['saved_files'], [])
            self.assertIsNone(stale_payload['manifest_path'])
            self.assertTrue(stale_payload['download_errors'])
            self.assertFalse(stale_target.exists())
            self.assertEqual(json.loads(stale_manifest.read_text(encoding='utf-8'))['request_id'], 'old-stale')
            self.assertFalse(any(r[1] == 'https://files.test/stale-new.png' for r in stale_net.requests))

            multi_target = Path(tmp) / 'multi.png'
            multi_target.write_bytes(b'OLD-MULTI')
            multi_manifest = Path(tmp) / 'multi.png.run.json'
            multi_manifest.write_text(json.dumps({'request_id': 'old-multi'}) + '\n', encoding='utf-8')
            multi_net = FakeNet({
                'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/new-multi': {
                    'data': {'status': 'Success', 'outputs': {'images': ['https://files.test/m1.png', 'https://files.test/m2.png']}}
                },
                'https://files.test/m1.png': (200, PNG),
                'https://files.test/m2.png': (200, PNG),
            })
            res_multi = run_cli(['modelzoo-status', 'new-multi', '-o', str(multi_target)], multi_net)
            self.assertEqual(res_multi.code, 1)
            multi_payload = json.loads(res_multi.out)
            self.assertEqual(multi_payload['saved_files'], [])
            self.assertIsNone(multi_payload['manifest_path'])
            self.assertTrue(multi_payload['download_errors'])
            self.assertEqual(multi_target.read_bytes(), b'OLD-MULTI')
            self.assertFalse((Path(tmp) / 'multi-01.png').exists())
            self.assertFalse((Path(tmp) / 'multi-02.png').exists())
            self.assertEqual(json.loads(multi_manifest.read_text(encoding='utf-8'))['request_id'], 'old-multi')
            self.assertFalse(any(r[1].startswith('https://files.test/m') for r in multi_net.requests))

    def test_redownload_preserves_manifest_metadata_and_outputs_surfaces_comfy_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            named = Path(tmp) / 'cup.png'
            named.write_bytes(PNG)
            manifest_path = Path(tmp) / 'cup.png.run.json'
            manifest_path.write_text(json.dumps({
                'slug': '59315',
                'endpoint': 'bizyair/z-image-turbo/text-to-image',
                'request_id': 'same-req',
                'status': 'Success',
                'prompt': 'minimalist matcha bowl',
                'params': {'image_size': '512x512'},
                'source_files': ['/tmp/in.png'],
            }) + '\n', encoding='utf-8')
            res_same = run_cli(['outputs', 'same-req', '-o', str(named)], FakeNet([
                (lambda _m, u: u.endswith('/outputs'), (200, envelope({'outputs': [{'object_url': 'https://files.test/cup.png', 'output_ext': '.png', 'error_type': 'NOT_ERROR'}]}))),
                (lambda _m, u: u == 'https://files.test/cup.png', (200, PNG)),
            ]))
            self.assertEqual(res_same.code, 0, res_same.err)
            preserved = json.loads(manifest_path.read_text(encoding='utf-8'))
            self.assertEqual(preserved['slug'], '59315')
            self.assertEqual(preserved['endpoint'], 'bizyair/z-image-turbo/text-to-image')
            self.assertEqual(preserved['prompt'], 'minimalist matcha bowl')
            self.assertEqual(preserved['params'], {'image_size': '512x512'})
            self.assertEqual(preserved['source_files'], ['/tmp/in.png'])

            failed_out = Path(tmp) / 'failed.png'
            res_comfy = run_cli(['outputs', 'fail-req', '-o', str(failed_out)], FakeNet([
                (lambda _m, u: u.endswith('/outputs'), (200, envelope({'outputs': [{'cost_time': 1087, 'error_type': 'COMFY_ERROR', 'error_msg': 'model not in list'}]}))),
            ]))
            self.assertEqual(res_comfy.code, 1)
            self.assertIn('COMFY_ERROR', res_comfy.out)
            self.assertIn('model not in list', res_comfy.out)
            self.assertNotIn('The task itself succeeded', res_comfy.out)
            self.assertFalse(failed_out.exists())
            self.assertFalse((Path(tmp) / 'failed.png.run.json').exists())


if __name__ == '__main__':
    unittest.main()
