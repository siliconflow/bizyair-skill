from __future__ import annotations

import json
import re
import shlex
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import (  # noqa: E402
    APP,
    BG,
    KLING,
    PNG,
    FakeNet,
    envelope,
    fact_line,
    issues_of,
    load_fixture,
    modelzoo_routes,
    oss_upload_routes,
    run_cli,
    run_quoted,
)

BATCH_CONFIG = {'batch': {'max_concurrency': 3, 'max_tasks': 5}}
SEEDREAM_DETAIL = load_fixture('seedream_edit_detail.json')
SEEDREAM_ENDPOINT = 'seedream-5-5-official/image-to-image/edit'


def _routes(indicative=None, extra: dict | None = None) -> dict:
    routes = modelzoo_routes((BG, KLING), indicative=indicative, include_head_swap=True)
    if extra:
        routes.update(extra)
    return routes


class _BatchFiles(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        for name in ('a.png', 'b.png', 'c.png'):
            (self.dir / name).write_bytes(PNG)
        self.a, self.b, self.c = (str(self.dir / n) for n in ('a.png', 'b.png', 'c.png'))
        self.missing = str(self.dir / 'nope' / 'missing.png')


class BatchParityTest(_BatchFiles):
    def test_three_paths_report_the_same_issues_and_batch_names_bad_task(self) -> None:
        a, b, c, missing = self.a, self.b, self.c, self.missing
        cases = [
            ('example media left', 'modelzoo-run', BG, [], {}, ['SAMPLE_MEDIA_URL']),
            ('more images than field takes', 'modelzoo-run', KLING, ['--param', 'prompt=a boat', '--image', a, '--image', b], {'prompt': 'a boat', 'image': [a, b]}, ['TOO_MANY_MEDIA']),
            ('unknown --param key', 'modelzoo-run', BG, ['--image', a, '--param', 'bogus=1'], {'image': a, 'param': ['bogus=1']}, ['UNKNOWN_PARAM']),
            ('missing local file', 'modelzoo-run', BG, ['--image', missing], {'image': missing}, ['FILE_NOT_FOUND']),
            ('app demo media left', 'run', APP, ['--prompt', 'x'], {'prompt': 'x'}, ['SAMPLE_MEDIA_URL', 'SAMPLE_MEDIA_URL']),
            ('app more images than fields', 'run', APP, ['--image', a, '--image', b, '--image', c], {'image': [a, b, c]}, ['INVALID_PARAM']),
            ('app unknown --param key', 'run', APP, ['--image', a, '--image', b, '--param', 'nope=1'], {'image': [a, b], 'param': ['nope=1']}, ['UNKNOWN_PARAM']),
            ('app missing local file', 'run', APP, ['--image', missing, '--image', a], {'image': [missing, a]}, ['FILE_NOT_FOUND']),
        ]
        for name, command, target, argv, task, expected in cases:
            batch_json = json.dumps([task])
            paths = {
                'card': [command, target, *argv],
                'batch card': ['batch-prefill', '--model', target, '--batch-json', batch_json],
                'batch quote': ['batch-run', '--model', target, '--batch-json', batch_json],
            }
            seen = {}
            for path, path_argv in paths.items():
                with self.subTest(case=name, path=path):
                    net = FakeNet(_routes())
                    res = run_cli(path_argv, net)
                    self.assertEqual(res.code, 2, res.err[:400])
                    self.assertEqual(net.submits(), [])
                    res.popen.assert_not_called()
                    seen[path] = issues_of(res)
                    self.assertEqual([i['error'] for i in seen[path] or []], expected, res.err[:400])
            with self.subTest(case=name, compare='all paths'):
                self.assertEqual(len({json.dumps(v, sort_keys=True) for v in seen.values()}), 1, seen)

        bad_tasks = json.dumps([{'image': a}, {'label': 'bad-photo-task', 'image': missing}])
        for cmd, expected_phase in (('batch-prefill', 'batch_prefill'), ('batch-run', 'batch_run')):
            with self.subTest(bad_task_cmd=cmd):
                res_bad = run_cli([cmd, '--model', BG, '--batch-json', bad_tasks], FakeNet(_routes()))
                payload, _ = json.JSONDecoder().raw_decode(res_bad.err[res_bad.err.find('{'):])
                self.assertEqual((res_bad.code, payload['task_index'], payload['label'], payload['phase']), (2, 2, 'bad-photo-task', expected_phase))

    def _batch_child(self, target: str, task: dict, state_dir: Path, routes: dict | None = None) -> list[str]:
        res = run_quoted(
            ['batch-run', '--model', target, '--batch-json', json.dumps([task])],
            FakeNet(routes or _routes()),
            env={'BIZYAIR_STATE_DIR': str(state_dir)},
        )
        self.assertEqual(res.code, 0, res.err[:400])
        cmd = json.loads(res.out)['tasks'][0]['command'][2:]
        self.assertEqual(cmd[0], 'submit')
        return cmd

    def test_batch_child_sends_identical_payload_to_single_run_for_modelzoo_app_and_route(self) -> None:
        state_dir = self.dir / 'state'
        state_dir.mkdir()
        single_mz = ['modelzoo-run', BG, '--image', self.a, '--param', 'model=Portrait']
        child_mz = self._batch_child(BG, {'image': self.a, 'param': ['model=Portrait']}, state_dir)
        submits_mz = []
        net_s = FakeNet(_routes(extra={**oss_upload_routes(), f'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/{BG}': (500, {'message': 'stop'})}))
        self.assertEqual(run_quoted(single_mz, net_s).code, 1)
        submits_mz.extend(net_s.submits())
        net_c = FakeNet(_routes(extra={**oss_upload_routes(), f'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/{BG}': (500, {'message': 'stop'})}))
        self.assertEqual(run_cli(child_mz, net_c, env={'BIZYAIR_STATE_DIR': str(state_dir), 'BIZYAIR_BATCH_CHILD': '1'}).code, 1)
        submits_mz.extend(net_c.submits())
        self.assertEqual(len(submits_mz), 2)
        self.assertEqual((submits_mz[0][1], submits_mz[0][2]), (submits_mz[1][1], submits_mz[1][2]))
        self.assertEqual(submits_mz[0][2]['model'], 'Portrait')

        def token_answer(_m: str, url: str, _b):
            name = 'a.png' if 'a.png' in url else 'b.png'
            return envelope({
                'file': {'object_key': f'in/{name}', 'access_key_id': 'ak', 'access_key_secret': 'sk', 'security_token': 'st'},
                'storage': {'bucket': 'b', 'endpoint': 'oss-cn.aliyuncs.com'},
            })

        upload_routes = {
            'https://api.bizyair.ai/v1/upload/token': token_answer,
            'https://b.oss-cn.aliyuncs.com/in/a.png': (200, b''),
            'https://b.oss-cn.aliyuncs.com/in/b.png': (200, b''),
            'https://meta.bizyair.ai/v1/input_resource/commit': lambda _m, _u, b: envelope({'url': f"https://up/{(b or {}).get('name')}"}),
            'https://api.bizyair.ai/v1/webapp/task/openapi/create': (500, {'message': 'stop'}),
        }
        single_app = ['run', APP, '--prompt', 'a cat', '--image', self.a, '--image', self.b]
        child_app = self._batch_child(APP, {'prompt': 'a cat', 'image': [self.a, self.b]}, state_dir)
        bodies = []
        net_as = FakeNet(_routes(extra=upload_routes))
        self.assertEqual(run_quoted(single_app, net_as).code, 1)
        bodies.extend(body for _, _, body in net_as.submits())
        net_ac = FakeNet(_routes(extra=upload_routes))
        self.assertEqual(run_cli(child_app, net_ac, env={'BIZYAIR_STATE_DIR': str(state_dir), 'BIZYAIR_BATCH_CHILD': '1'}).code, 1)
        bodies.extend(body for _, _, body in net_ac.submits())
        self.assertEqual(len(bodies), 2)
        self.assertEqual((bodies[0]['web_app_id'], bodies[0]['input_values']), (bodies[1]['web_app_id'], bodies[1]['input_values']))
        self.assertEqual(bodies[0]['input_values']['475:LoadImage.image'], 'https://up/b.png')

        qwen_ep = 'qwen-image-2-1-official/text-to-image'
        qwen_routes = {
            f'https://meta.bizyair.ai/v1/modelzoo/detail/{qwen_ep}': {'data': {'input_params': [
                {'field_name': 'prompt', 'field_type': 'string', 'required': True},
                {'field_name': 'seed', 'field_type': 'seed', 'required': False},
            ]}},
            f'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/{qwen_ep}': (500, {'message': 'stop'}),
        }
        child_route = self._batch_child('bpro-t2i', {'prompt': 'a cat', 'seed': 0}, state_dir, routes=qwen_routes)
        net_route = FakeNet(qwen_routes)
        self.assertEqual(run_cli(child_route, net_route, env={'BIZYAIR_STATE_DIR': str(state_dir), 'BIZYAIR_BATCH_CHILD': '1'}).code, 1)
        self.assertEqual(len(net_route.submits()), 1)
        self.assertIn(qwen_ep, net_route.submits()[0][1])
        self.assertEqual(net_route.submits()[0][2], {'prompt': 'a cat', 'seed': 0})


class BatchValidationTest(_BatchFiles):
    def _task(self, name: str = 'task', **extra) -> dict:
        return {'label': name, 'model': BG, 'image': self.a, **extra}

    def test_file_and_at_path_inputs_succeed_and_mutual_exclusion_exits_2(self) -> None:
        qwen_ep = 'qwen-image-2-1-official/text-to-image'
        routes = {
            f'https://meta.bizyair.ai/v1/modelzoo/detail/{qwen_ep}': {'data': {'input_params': [{'field_name': 'prompt', 'field_type': 'string', 'required': True}]}},
            f'https://pricing.bizyair.ai/v1/modelzoo/indicative_price/{qwen_ep}': {'data': {'result': '10'}},
        }
        batch_file = self.dir / 'batch.json'
        batch_file.write_text(json.dumps([{'prompt': 'cat-from-file'}]), encoding='utf-8')
        for flag_argv in (['--batch-json-file', str(batch_file)], ['--batch-json', '@' + str(batch_file)]):
            with self.subTest(flag=flag_argv[0]):
                res = run_cli(['batch-prefill', '--model', 'bpro-t2i', *flag_argv], FakeNet(routes))
                self.assertEqual(res.code, 0, res.err)
                self.assertIn('cat-from-file', res.out)

        net_both = FakeNet()
        res_both = run_cli(['batch-prefill', '--batch-json', '[{"prompt": "cat"}]', '--batch-json-file', str(batch_file)], net_both)
        self.assertEqual(res_both.code, 2)
        self.assertEqual(net_both.requests, [])

    def test_unknown_fields_limits_and_duplicate_outputs_rejected(self) -> None:
        bad_payloads = (
            ('unknown_durration', ['batch-prefill', '--model', BG, '--batch-json', json.dumps([{'image': self.a, 'durration': 4}])], 'INVALID_BATCH_PAYLOAD', 'durration'),
            ('unknown_params', ['batch-prefill', '--model', BG, '--batch-json', json.dumps([{'image': self.a, 'params': {'duration': 4}}])], 'INVALID_BATCH_PAYLOAD', 'params'),
            ('json_concurrency_zero', ['batch-run', '--model', BG, '--batch-json', json.dumps({'tasks': [self._task()], 'concurrency': 0})], 'BATCH_CONCURRENCY_INVALID', None),
            ('prefill_cli_concurrency', ['batch-prefill', '--model', BG, '--batch-json', json.dumps([self._task()]), '--batch-concurrency', '5'], 'BATCH_CONCURRENCY_REQUIRES_APPROVAL', None),
            ('prefill_json_concurrency', ['batch-prefill', '--model', BG, '--batch-json', json.dumps({'tasks': [self._task()], 'concurrency': 5})], 'BATCH_CONCURRENCY_REQUIRES_APPROVAL', None),
            ('run_cli_concurrency', ['batch-run', '--model', BG, '--batch-json', json.dumps([self._task()]), '--batch-concurrency', '5'], 'BATCH_CONCURRENCY_REQUIRES_APPROVAL', None),
            ('task_count', ['batch-prefill', '--model', BG, '--batch-json', json.dumps([self._task(f't{i}') for i in range(6)])], 'BATCH_TASK_COUNT_REQUIRES_APPROVAL', None),
            ('duplicate_output', ['batch-prefill', '--model', BG, '--batch-json', json.dumps([self._task('one', output=str(self.dir / 'same')), self._task('two', output=str(self.dir / 'same'))])], 'BATCH_OUTPUT_PATH_DUPLICATE', None),
        )
        for case, argv, expected_error, field_hint in bad_payloads:
            with self.subTest(case=case):
                net = FakeNet()
                res = run_cli(argv, net, config=BATCH_CONFIG)
                self.assertEqual(res.code, 2, res.err)
                self.assertEqual(net.requests, [])
                err_payload = json.loads(res.err)
                self.assertEqual(err_payload['error'], expected_error)
                if field_hint:
                    self.assertIn(field_hint, err_payload['message'])


class BatchPrefillChildAndStatusTest(_BatchFiles):
    def test_batch_prefill_cards_and_space_quoted_status_command(self) -> None:
        routes_mz = {
            f'https://meta.bizyair.ai/v1/modelzoo/detail/{BG}': {
                'data': {'display_name': 'BG Remover', 'input_params': [{'field_name': 'model', 'field_type': 'combo', 'field_options': {'values': ['Light', 'Portrait']}}]},
            },
            f'https://pricing.bizyair.ai/v1/modelzoo/indicative_price/{BG}': {'data': {'result': '53'}},
        }
        res_mz = run_cli(['batch-prefill', '--model', BG, '--batch-json', json.dumps([{'model': BG, 'param': ['model=Portrait']}])], FakeNet(routes_mz))
        self.assertEqual(res_mz.code, 0, res_mz.err)
        task0 = json.loads(res_mz.out)['tasks'][0]
        self.assertEqual((task0['model'], task0['display_name']), (BG, 'BG Remover'))
        self.assertEqual(fact_line(task0['card_markdown'], 'PRICE'), {'basis': 'estimate', 'usd': 0.053, 'usage_based': False})
        self.assertIn('Portrait', task0['card_markdown'])

        res_app = run_cli(
            ['batch-prefill', '--model', 'https://www.bizyair.ai/community/app/57862', '--batch-json', json.dumps([{'prompt': 'x'}])],
            FakeNet({'https://meta.bizyair.ai/v1/webapp/57862/detail': envelope({'id': 57862, 'name': 'Cool App', 'input_nodes': [{'variable_name': '1:Prompt.text', 'field_type': 'customtext', 'field_name': 'text', 'field_label': 'prompt'}]})}),
        )
        self.assertEqual(res_app.code, 0, res_app.err)
        app_payload = json.loads(res_app.out)
        app_task = app_payload['tasks'][0]
        self.assertEqual(app_task['display_name'], 'Cool App')
        self.assertEqual(fact_line(app_task['card_markdown'], 'PRICE'), {'basis': 'runtime'})
        self.assertNotIn('Run `cli.py run`', app_task['card_markdown'])
        self.assertNotIn('PRICE:', app_payload['reply_markdown'])
        self.assertIn('Run `batch-run`', app_payload['reply_markdown'])

        spaced_dir = self.dir / 'my batch dir'
        spaced_dir.mkdir()
        status_path = spaced_dir / 'batch-status.json'
        status_path.write_text(json.dumps({
            'batch_dir': str(spaced_dir),
            'tasks': [{'index': 1, 'label': 'T1', 'status': 'running'}],
        }), encoding='utf-8')
        res_space = run_cli(['batch-status', str(status_path), '--reply-format', 'markdown'], FakeNet())
        self.assertEqual(res_space.code, 0, res_space.err)
        self.assertIn('batch-status', res_space.out)
        match = re.search(r'`([^`]*batch-status[^`]*)`', res_space.out)
        self.assertIsNotNone(match, res_space.out)
        self.assertIn(str(spaced_dir), shlex.split(match.group(1)))

    def test_batch_child_suppresses_wallet_and_emits_request_id(self) -> None:
        net_mz = FakeNet({
            **oss_upload_routes(),
            f'https://meta.bizyair.ai/v1/modelzoo/detail/{SEEDREAM_ENDPOINT}': SEEDREAM_DETAIL,
            f'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/{SEEDREAM_ENDPOINT}': envelope({'request_id': 'r-77'}),
            'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/r-77': envelope({'request_id': 'r-77', 'status': 'Failed', 'message': 'x'}),
        })
        res_mz = run_quoted(
            ['modelzoo-run', SEEDREAM_ENDPOINT, '--param', 'prompt=cat', '--image', self.a],
            net_mz,
            submit_env={'BIZYAIR_BATCH_CHILD': '1'},
        )
        self.assertEqual(res_mz.code, 1)
        self.assertFalse(any('/v1/wallet' in u for u in net_mz.urls()))
        combined = res_mz.out + res_mz.err
        self.assertIn('REQUEST_ID:r-77', combined)
        facts_mz = fact_line(combined, 'RESULT')
        self.assertEqual(facts_mz['notes'], ['batch_task_cost_in_batch_total'])
        self.assertNotIn('balance_usd', facts_mz)

        net_app = FakeNet([
            (lambda _m, u: u.split('?')[0] == 'https://meta.bizyair.ai/v1/webapp/57862/detail', (200, envelope({
                'id': 57862, 'name': 'Cool App',
                'input_nodes': [{'variable_name': '1:Prompt.text', 'field_name': 'text', 'field_type': 'text'}],
            }))),
            (lambda m, u: m == 'POST' and u.endswith('/webapp/task/openapi/create'), (200, {'requestId': 'r-app-1'})),
            (lambda _m, u: u.endswith('/webapp/task/openapi/r-app-1'), (200, envelope({'status': 'Success'}))),
            (lambda _m, u: u.endswith('/webapp/task/openapi/r-app-1/outputs'), (200, envelope({'request_id': 'r-app-1', 'status': 'Success', 'outputs': [{'object_url': 'https://files.test/a.png', 'output_ext': '.png'}]}))),
            (lambda _m, u: u == 'https://files.test/a.png', (200, PNG)),
        ])
        res_app = run_quoted(['run', '57862', '--prompt', 'cat', '-o', str(self.dir / 'out')], net_app, submit_env={'BIZYAIR_BATCH_CHILD': '1'})
        self.assertEqual(res_app.code, 0, res_app.err)
        self.assertFalse(any('/v1/wallet' in u for u in net_app.urls()))
        facts_app = fact_line(res_app.out, 'RESULT')
        self.assertEqual(facts_app['notes'], ['batch_task_cost_in_batch_total'])
        self.assertNotIn('balance_usd', facts_app)

    def test_batch_status_balances_fresh_reply_and_failed_request_id(self) -> None:
        status_path = self.dir / 'batch-status.json'

        status_path.write_text(json.dumps({
            'balance_before_credits': 1000,
            'balance_after_credits': 900,
            'tasks': [{'index': 1, 'status': 'completed'}],
        }), encoding='utf-8')
        net_rec = FakeNet({'https://api.bizyair.ai/v1/wallet': envelope({'gift_balance_amount': 500, 'recharge_balance_amount': 0})})
        res_rec = run_cli(['batch-status', str(status_path), '--reply-format', 'json'], net_rec)
        self.assertEqual(res_rec.code, 0, res_rec.err)
        self.assertFalse(any('/v1/wallet' in u for u in net_rec.urls()))
        f_rec = fact_line(res_rec.err, 'RESULT')
        self.assertEqual((f_rec['balance_change_usd'], f_rec['balance_usd']), (-0.1, 0.9))

        routes_live = {'https://api.bizyair.ai/v1/wallet': envelope({'recharge_balance_amount': 120, 'gift_balance_amount': 0})}
        status_path.write_text(json.dumps({
            'batch_dir': str(self.dir),
            'balance_before_credits': 500,
            'tasks': [{'index': 1, 'status': 'completed'}, {'index': 2, 'status': 'failed', 'request_id': 'req-9'}],
        }), encoding='utf-8')
        res_done = run_cli(['batch-status', str(status_path), '--reply-format', 'json'], FakeNet(routes_live))
        self.assertEqual(res_done.code, 0, res_done.err)
        self.assertEqual(json.loads(res_done.out)['tasks'][1]['request_id'], 'req-9')
        f_done = fact_line(res_done.err, 'RESULT')
        self.assertEqual((f_done['status'], f_done['tasks'], f_done['succeeded'], f_done['balance_change_usd'], f_done['balance_usd']), ('BatchDone', 2, 1, -0.38, 0.12))
        self.assertTrue(f_done['balance_note'])

        stale_reply = 'These tasks are queued. I have submitted these tasks.'
        status_path.write_text(json.dumps({
            'mode': 'batch_run', 'task_count': 1, 'scheduler_status': 'completed', 'batch_dir': str(self.dir),
            'reply_markdown': stale_reply,
            'tasks': [{'index': 1, 'label': 'Cat', 'model': BG, 'status': 'completed', 'exit_code': 0, 'request_id': 'r1',
                       'output_path': str(self.dir), 'saved_files': [str(self.dir / 'result.png')]}],
        }), encoding='utf-8')
        res_fresh = run_cli(['batch-status', str(status_path), '--reply-format', 'json'], FakeNet())
        self.assertEqual(res_fresh.code, 0, res_fresh.err)
        reply = json.loads(res_fresh.out)['reply_markdown'].lower()
        self.assertIn('completed', reply)
        self.assertNotIn('queued', reply)
        self.assertNotIn('i have submitted', reply)

        status_path.write_text(json.dumps({
            'batch_dir': str(self.dir),
            'balance_before_credits': 500,
            'balance_after_credits': 465,
            'tasks': [{'index': 1, 'status': 'failed'}, {'index': 2, 'status': 'failed'}],
        }), encoding='utf-8')
        res_all_fail = run_cli(['batch-status', str(status_path), '--reply-format', 'json'], FakeNet())
        self.assertEqual(res_all_fail.code, 0, res_all_fail.err)
        f_all_fail = fact_line(res_all_fail.err, 'RESULT')
        self.assertEqual((f_all_fail['succeeded'], f_all_fail['balance_usd']), (0, 0.465))
        self.assertNotIn('balance_change_usd', f_all_fail)

        status_path.write_text(json.dumps({
            'batch_dir': str(self.dir),
            'balance_before_credits': 500,
            'tasks': [{'index': 1, 'status': 'completed'}, {'index': 2, 'status': 'running'}],
        }), encoding='utf-8')
        res_running = run_cli(['batch-status', str(status_path), '--reply-format', 'json'], FakeNet(routes_live))
        self.assertEqual(res_running.code, 0, res_running.err)
        self.assertIsNone(fact_line(res_running.err, 'RESULT'))

    def test_inspect_task_run_manifest_rejects_mismatched_request_id(self) -> None:
        import batch

        named = self.dir / 'cat.png'
        named.write_bytes(b'OLD')
        (self.dir / 'cat.png.run.json').write_text(json.dumps({'request_id': 'old-req', 'saved_files': [str(named)]}), encoding='utf-8')
        manifest, err_code, _detail = batch.inspect_task_run_manifest(str(named), 'new-req')
        self.assertIsNone(manifest)
        self.assertEqual(err_code, 'run_manifest_request_id_mismatch')


if __name__ == '__main__':
    unittest.main()
