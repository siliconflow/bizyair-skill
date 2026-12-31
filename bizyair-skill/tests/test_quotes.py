from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import (  # noqa: E402
    BG,
    PNG,
    FakeNet,
    envelope,
    extract_quote_id,
    load_fixture,
    modelzoo_routes,
    oss_upload_routes,
    run_cli,
)

ENDPOINT = 'seedream-5-5-official/image-to-image/edit'
DETAIL = load_fixture('seedream_edit_detail.json')
PRICE = load_fixture('seedream_edit_price.json')
APP_DETAIL = {
    'id': 57862,
    'name': 'Cool App',
    'input_nodes': [
        {'variable_name': '1:Prompt.text', 'node_name': 'Prompt', 'field_name': 'text',
         'field_label': 'Prompt', 'field_type': 'text', 'field_value': 'default'},
    ],
}


class QuoteLifecycleTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.state = self.dir / 'state'
        self.state.mkdir()
        self.image = self.dir / 'cat.png'
        self.image.write_bytes(PNG)
        self.env = {'BIZYAIR_STATE_DIR': str(self.state)}

    def _mz_routes(self, *, estimate: str | None = '53', create_resp=None, final_resp=None) -> dict:
        routes: dict = {
            **oss_upload_routes(),
            f'https://meta.bizyair.ai/v1/modelzoo/detail/{ENDPOINT}': DETAIL,
            f'https://pricing.bizyair.ai/v1/modelzoo/price_table/{ENDPOINT}': PRICE,
            'https://api.bizyair.ai/v1/wallet': envelope({'recharge_balance_amount': 1000, 'gift_balance_amount': 0}),
            f'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/{ENDPOINT}': create_resp or envelope({'request_id': 'req-q1'}),
            'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/req-q1': final_resp or envelope({'status': 'Success', 'outputs': {'images': ['https://files.test/out.png']}}),
            'https://files.test/out.png': (200, PNG),
        }
        if estimate is not None:
            routes[f'https://pricing.bizyair.ai/v1/modelzoo/indicative_price/{ENDPOINT}'] = {'data': {'result': estimate}}
        return routes

    def test_unknown_expired_and_replayed_quotes_never_submit(self) -> None:
        for bad_id in ('q_00000000', '../escape', 'not-a-quote'):
            net = FakeNet()
            res = run_cli(['submit', bad_id], net, env=self.env)
            self.assertEqual(res.code, 2, bad_id)
            self.assertEqual(json.loads(res.err)['error'], 'QUOTE_NOT_FOUND')
            self.assertEqual(net.requests, [])

        q_res = run_cli(['modelzoo-run', ENDPOINT, '--param', 'prompt=cat', '--image', str(self.image)], FakeNet(self._mz_routes()), env=self.env)
        self.assertEqual(q_res.code, 3, q_res.err)
        qid = extract_quote_id(q_res.out)
        self.assertIsNotNone(qid)

        quote_file = self.state / 'quotes' / f'{qid}.json'
        raw = quote_file.read_text(encoding='utf-8')
        self.assertNotIn('offline-test-key', raw)
        if os.name != 'nt':
            self.assertEqual(stat.S_IMODE((self.state / 'quotes').stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(quote_file.stat().st_mode), 0o600)

        net_sub = FakeNet(self._mz_routes())
        sub1 = run_cli(['submit', f' {qid} '], net_sub, env=self.env)
        self.assertEqual(sub1.code, 0, sub1.err)
        self.assertEqual(len(net_sub.submits()), 1)

        net_replay = FakeNet(self._mz_routes())
        sub2 = run_cli(['submit', qid], net_replay, env=self.env)
        self.assertEqual(sub2.code, 2)
        self.assertEqual(json.loads(sub2.err)['error'], 'QUOTE_ALREADY_USED')
        self.assertEqual(net_replay.requests, [])

        q_exp = run_cli(['modelzoo-run', ENDPOINT, '--param', 'prompt=cat', '--image', str(self.image)], FakeNet(self._mz_routes()), env=self.env)
        qid_exp = extract_quote_id(q_exp.out)
        exp_path = self.state / 'quotes' / f'{qid_exp}.json'

        net_exp = FakeNet(self._mz_routes())
        with mock.patch('time.time', return_value=time.time() + 901):
            res_exp = run_cli(['submit', qid_exp], net_exp, env=self.env)
        self.assertEqual(res_exp.code, 2)
        self.assertEqual(json.loads(res_exp.err)['error'], 'QUOTE_EXPIRED')
        self.assertEqual(net_exp.requests, [])

        data = json.loads(exp_path.read_text(encoding='utf-8'))
        data['expires_at'] = 'never'
        exp_path.write_text(json.dumps(data), encoding='utf-8')
        net_bad_exp = FakeNet(self._mz_routes())
        res_bad_exp = run_cli(['submit', qid_exp], net_bad_exp, env=self.env)
        self.assertEqual(res_bad_exp.code, 2)
        self.assertEqual(json.loads(res_bad_exp.err)['error'], 'QUOTE_INVALID')
        self.assertEqual(net_bad_exp.requests, [])

    def test_price_increase_and_unavailable_abort_without_burning_quote(self) -> None:
        q_res = run_cli(['modelzoo-run', ENDPOINT, '--param', 'prompt=cat', '--image', str(self.image)], FakeNet(self._mz_routes(estimate='53')), env=self.env)
        qid = extract_quote_id(q_res.out)

        net_high = FakeNet(self._mz_routes(estimate='99'))
        res_high = run_cli(['submit', qid], net_high, env=self.env)
        self.assertEqual(res_high.code, 3)
        self.assertEqual(json.loads(res_high.err)['error'], 'QUOTE_PRICE_INCREASED')
        self.assertEqual(net_high.submits(), [])

        net_down = FakeNet(self._mz_routes(estimate=None))
        res_down = run_cli(['submit', qid], net_down, env=self.env)
        self.assertEqual(res_down.code, 1)
        self.assertEqual(json.loads(res_down.err)['error'], 'QUOTE_PRICE_UNAVAILABLE')
        self.assertEqual(net_down.submits(), [])

        net_ok = FakeNet(self._mz_routes(estimate='53'))
        res_ok = run_cli(['submit', qid], net_ok, env=self.env)
        self.assertEqual(res_ok.code, 0, res_ok.err)
        self.assertEqual(len(net_ok.submits()), 1)

        q_unquoted = extract_quote_id(run_cli(['modelzoo-run', ENDPOINT, '--param', 'prompt=cat', '--image', str(self.image)], FakeNet(self._mz_routes(estimate=None)), env=self.env).out)
        net_sudden = FakeNet(self._mz_routes(estimate='5000'))
        res_sudden = run_cli(['submit', q_unquoted], net_sudden, env=self.env)
        self.assertEqual(res_sudden.code, 3)
        self.assertEqual(json.loads(res_sudden.err)['error'], 'QUOTE_PRICE_INCREASED')
        self.assertEqual(net_sudden.submits(), [])

    def test_any_post_claim_submit_failure_keeps_quote_permanently_used(self) -> None:
        def _timeout(_m, _u, _b):
            raise urllib.error.URLError('timed out')

        for label, create_resp in (
            ('429', (429, {'message': 'rate limited'})),
            ('408', (408, {'message': 'request timeout'})),
            ('503', (503, {'message': 'service unavailable'})),
            ('timeout', _timeout),
        ):
            with self.subTest(kind='modelzoo', failure=label):
                qid = extract_quote_id(run_cli(['modelzoo-run', ENDPOINT, '--param', 'prompt=cat', '--image', str(self.image)], FakeNet(self._mz_routes()), env=self.env).out)
                net_fail = FakeNet(self._mz_routes(create_resp=create_resp))
                res_fail = run_cli(['submit', qid], net_fail, env=self.env)
                self.assertEqual(res_fail.code, 1)
                self.assertEqual(len(net_fail.submits()), 1)
                net_replay = FakeNet(self._mz_routes())
                res_replay = run_cli(['submit', qid], net_replay, env=self.env)
                self.assertEqual(res_replay.code, 2)
                self.assertEqual(json.loads(res_replay.err)['error'], 'QUOTE_ALREADY_USED')
                self.assertEqual(net_replay.requests, [])

        base = {
            'https://meta.bizyair.ai/v1/webapp/57862/detail': envelope(APP_DETAIL),
            'https://api.bizyair.ai/v1/wallet': envelope({'recharge_balance_amount': 1000, 'gift_balance_amount': 0}),
            'https://api.bizyair.ai/v1/webapp/task/openapi/r1': envelope({'status': 'Success'}),
            'https://api.bizyair.ai/v1/webapp/task/openapi/r1/outputs': envelope({'request_id': 'r1', 'status': 'Success', 'outputs': [{'object_url': 'https://files.test/a.png', 'output_ext': '.png'}]}),
            'https://files.test/a.png': (200, PNG),
        }
        for label, create_resp in (
            ('402', (402, {'message': 'no balance'})),
            ('503', (503, {'message': 'unavailable'})),
            ('empty_200', (200, {})),
        ):
            with self.subTest(kind='app', failure=label):
                qid = extract_quote_id(run_cli(['run', '57862', '--prompt', 'cat'], FakeNet(base), env=self.env).out)
                net_fail = FakeNet({**base, 'https://api.bizyair.ai/v1/webapp/task/openapi/create': create_resp})
                res_fail = run_cli(['submit', qid], net_fail, env=self.env)
                self.assertEqual(res_fail.code, 1)
                self.assertEqual(len(net_fail.submits()), 1)
                net_replay = FakeNet({**base, 'https://api.bizyair.ai/v1/webapp/task/openapi/create': {'requestId': 'r1'}})
                res_replay = run_cli(['submit', qid], net_replay, env=self.env)
                self.assertEqual(res_replay.code, 2)
                self.assertEqual(json.loads(res_replay.err)['error'], 'QUOTE_ALREADY_USED')
                self.assertEqual(net_replay.requests, [])

    def test_batch_two_step_quote_price_check_and_replay_block(self) -> None:
        routes_10 = modelzoo_routes((BG,), indicative='10')
        routes_50 = modelzoo_routes((BG,), indicative='50')
        tasks = json.dumps([{'image': str(self.image)}, {'image': str(self.image)}])

        bq = run_cli(['batch-run', '--model', BG, '--batch-json', tasks], FakeNet(routes_10), env=self.env)
        self.assertEqual(bq.code, 3, bq.err)
        payload = json.loads(bq.out)
        qid = payload['quote_id']
        self.assertEqual(payload['quoted_usd'], 0.02)
        self.assertNotIn('PRICE:', payload['reply_markdown'])
        self.assertNotIn('QUOTE_ID:', payload['reply_markdown'])
        self.assertNotIn('NEXT:', payload['reply_markdown'])
        self.assertIn('Estimated price**: `$0.010`', payload['reply_markdown'])
        self.assertIn(f'QUOTE_ID:{qid}', payload['next'])

        res_high = run_cli(['submit', qid], FakeNet(routes_50), env=self.env)
        self.assertEqual(res_high.code, 3)
        self.assertEqual(json.loads(res_high.err)['error'], 'QUOTE_PRICE_INCREASED')
        res_high.popen.assert_not_called()

        xdg = self.dir / 'xdg'
        (xdg / 'bizyair').mkdir(parents=True, exist_ok=True)
        (xdg / 'bizyair' / 'api_key').write_text('file-stored-key\n', encoding='utf-8')
        file_key_env = {**self.env, 'BIZYAIR_API_KEY': None, 'XDG_CONFIG_HOME': str(xdg)}
        res_ok = run_cli(['submit', qid], FakeNet(routes_10), env=file_key_env)
        self.assertEqual(res_ok.code, 0, res_ok.err)
        worker_calls = [call for call in res_ok.popen.call_args_list if '--batch-worker-file' in call.args[0]]
        self.assertEqual(len(worker_calls), 1)
        self.assertNotIn('BIZYAIR_API_KEY', worker_calls[0].kwargs['env'])
        submitted = json.loads(res_ok.out)
        self.assertEqual(len(submitted['tasks']), 2)
        for task in submitted['tasks']:
            self.assertEqual(task['command'][2:], ['submit', task['quote_id']])

        res_replay = run_cli(['submit', qid], FakeNet(routes_10), env=self.env)
        self.assertEqual(res_replay.code, 2)
        self.assertEqual(json.loads(res_replay.err)['error'], 'QUOTE_ALREADY_USED')
        res_replay.popen.assert_not_called()

    def test_mixed_batch_with_app_still_blocks_modelzoo_price_jump(self) -> None:
        app_route = {'https://meta.bizyair.ai/v1/webapp/57862/detail': envelope(APP_DETAIL)}
        routes_low = {**modelzoo_routes((BG,), indicative='10'), **app_route}
        routes_high = {**modelzoo_routes((BG,), indicative='5000'), **app_route}
        mixed_tasks = json.dumps([
            {'label': 'MZ', 'model': BG, 'image': str(self.image)},
            {'label': 'App', 'model': '57862', 'prompt': 'cat'},
        ])

        bq = run_cli(['batch-run', '--batch-json', mixed_tasks], FakeNet(routes_low), env=self.env)
        self.assertEqual(bq.code, 3, bq.err)
        payload = json.loads(bq.out)
        self.assertIsNone(payload['quoted_usd'])
        self.assertIn('per GPU minute', payload['reply_markdown'])
        self.assertNotIn('PRICE:', payload['reply_markdown'])
        qid = payload['quote_id']

        res_high = run_cli(['submit', qid], FakeNet(routes_high), env=self.env)
        self.assertEqual(res_high.code, 3)
        err = json.loads(res_high.err)
        self.assertEqual((err['error'], err['task_index'], err['live_usd']), ('QUOTE_PRICE_INCREASED', 1, 5.0))
        res_high.popen.assert_not_called()


if __name__ == '__main__':
    unittest.main()
