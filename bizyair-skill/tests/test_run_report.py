from __future__ import annotations

import argparse
import io
import json
import os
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

from _harness import PNG, FakeNet, envelope, load_fixture, run_cli  # noqa: E402
import api  # noqa: E402
import common  # noqa: E402
import remote  # noqa: E402
import run_report  # noqa: E402

DETAIL = load_fixture('seedream_edit_detail.json')
PRICE = load_fixture('seedream_edit_price.json')
GPU_PRICING = load_fixture('gpu_pricing.json')
APP_57862_RUN = load_fixture('app_57862_run.json')
ENDPOINT = 'seedream-5-5-official/image-to-image/edit'
APP_57862_DETAIL = {
    'id': 57862,
    'name': 'Cool App',
    'input_nodes': [
        {'variable_name': '1:Prompt.text', 'node_name': 'Prompt', 'field_name': 'text',
         'field_label': 'Prompt', 'field_type': 'text', 'field_value': 'default'},
    ],
}


def _wallet_route(balances: list[int]):
    it = iter(balances)

    def answer(_method: str, _url: str, _body):
        bal = next(it)
        return 200, envelope({'gift_balance_amount': bal, 'recharge_balance_amount': 0})

    return answer


class FactsTest(unittest.TestCase):
    def test_price_estimate(self) -> None:
        self.assertEqual(
            run_report.price_facts(estimate_credits='53', price_data=PRICE['data'], payload={}),
            {'basis': 'estimate', 'usd': 0.053, 'usage_based': False},
        )
        self.assertTrue(run_report.price_facts(estimate_credits='53', price_data={'price_tables': [{'unit_name': 'M Tokens'}]})['usage_based'])

    def test_price_table(self) -> None:
        facts = run_report.price_facts(price_data=PRICE['data'], payload={})
        self.assertEqual(facts['basis'], 'price_table')
        self.assertEqual(facts['tables'][0], {'name': 'Input', 'unit': 'image', 'tiers': [{'when': 'Count(image_urls) > 0', 'usd': 0.01}]})
        self.assertEqual(
            facts['tables'][1]['tiers'],
            [{'when': 'pixels <= 2610000', 'usd': 0.025}, {'when': 'pixels > 2610000 && pixels <= 4630000', 'usd': 0.043}],
        )

    def test_price_runtime_and_unknown(self) -> None:
        facts = run_report.price_facts(app=True, rates=GPU_PRICING['data'])
        self.assertEqual(facts['gpu_usd_per_hour'], {'RTX 4090': 0.5, 'RTX 5090': 0.85, 'H200': 2.5})
        self.assertEqual(facts['gpu_usd_per_minute']['H200'], 0.042)
        self.assertEqual(run_report.price_facts(app=True, rates=None), {'basis': 'runtime'})
        self.assertEqual(run_report.price_facts(price_data={}), {'basis': 'unknown'})

    def test_result_facts(self) -> None:
        base = dict(model='M', id='e', request_id='r')
        ok = run_report.result_facts(status='Success', millis=7432, before=67, after=64, **base)
        self.assertEqual(
            ok,
            {'status': 'Success', 'model': 'M', 'id': 'e', 'seconds': 7.4, 'request_id': 'r',
             'balance_change_usd': -0.003, 'balance_before_usd': 0.067, 'balance_usd': 0.064,
             'balance_note': run_report.BALANCE_NOTE},
        )
        fail = run_report.result_facts(status='Failed', message='bad', error_code='E1', before=68, after=68, **base)
        self.assertEqual((fail['balance_change_usd'], fail['message'], fail['error_code']), (0, 'bad', 'E1'))
        timeout = run_report.result_facts(status='Timeout', before=68, after=60, **base)
        self.assertEqual(timeout['notes'], ['timeout_may_still_charge'])
        unreadable = run_report.result_facts(status='Success', before=68, after=None, **base)
        self.assertEqual(unreadable['notes'], ['balance_unreadable'])
        self.assertNotIn('balance_change_usd', unreadable)
        self.assertEqual(run_report.result_facts(status='Success', before=60, after=68, **base)['balance_change_usd'], 0.008)
        child = run_report.result_facts(status='Success', batch_child=True, **base)
        self.assertEqual(child['notes'], ['batch_task_cost_in_batch_total'])
        self.assertNotIn('balance_usd', child)

    def test_batch_facts(self) -> None:
        self.assertEqual(
            run_report.batch_facts(tasks=3, succeeded=2, before=500, after=120),
            {'status': 'BatchDone', 'tasks': 3, 'succeeded': 2, 'balance_change_usd': -0.38,
             'balance_before_usd': 0.5, 'balance_usd': 0.12, 'balance_note': run_report.BALANCE_NOTE},
        )
        self.assertEqual(run_report.batch_facts(tasks=2, succeeded=0, before=500, after=500)['balance_change_usd'], 0)

    def test_in_batch_child(self) -> None:
        with mock.patch.dict(os.environ, {run_report.BATCH_CHILD_ENV: '1'}):
            self.assertTrue(run_report.in_batch_child())
        with mock.patch.dict(os.environ, {run_report.BATCH_CHILD_ENV: ''}):
            self.assertFalse(run_report.in_batch_child())


class PollScheduleTest(unittest.TestCase):
    def test_shared_schedule(self) -> None:
        self.assertEqual([common.poll_delay(t) for t in (0, 14, 15, 59, 60, 900)], [1, 1, 2, 2, 5, 5])

    def test_api_poller_uses_it(self) -> None:
        clock = [0.0]
        sleeps = []

        def sleep(n: float) -> None:
            sleeps.append(n)
            clock[0] += n

        net = FakeNet({'https://api.bizyair.ai/v1/webapp/task/openapi/r': envelope({'status': 'Running'})})
        with mock.patch.object(urllib.request, 'urlopen', side_effect=net), \
                mock.patch.object(api, 'MAX_POLL_SECONDS', 70), \
                mock.patch.object(api.time, 'sleep', sleep), \
                mock.patch.object(api.time, 'time', lambda: clock[0]), \
                redirect_stderr(io.StringIO()):
            result = api.poll_until_done('k', 'r')
        self.assertEqual(result['error'], 'TIMEOUT')
        self.assertEqual(sleeps[:15], [1] * 15)
        self.assertEqual(sleeps[15:38], [2] * 23)
        self.assertEqual(sleeps[38:], [5, 5])


class ModelzooBatchChildTest(unittest.TestCase):
    def test_batch_child_reads_no_balance(self) -> None:
        routes = {
            f'https://meta.bizyair.ai/v1/modelzoo/detail/{ENDPOINT}': DETAIL,
            f'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/{ENDPOINT}': envelope({'request_id': 'r1'}),
            'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/r1': envelope({'status': 'Success', 'outputs': {}}),
        }
        net = FakeNet(routes)
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / 'a.png'
            image.write_bytes(PNG)
            result = run_cli(
                ['modelzoo-run', ENDPOINT, '--param', 'prompt=a cat', '--image', str(image), '--confirm-run'],
                net,
                env={run_report.BATCH_CHILD_ENV: '1'},
            )
        self.assertEqual(result.code, 0, result.err)
        self.assertFalse(any('/v1/wallet' in u for u in net.urls()))
        facts = json.loads(result.out[result.out.index('RESULT: ') + 8:].splitlines()[0])
        self.assertEqual(facts['notes'], ['batch_task_cost_in_batch_total'])


class AppTest(unittest.TestCase):
    def _app_routes(self, *, task_resp, outputs_resp, balances=None, request_id='r1') -> list:
        output_urls = {
            item['object_url']
            for item in ((outputs_resp.get('data') or {}).get('outputs') or [])
            if item.get('object_url')
        }
        routes: list = [
            (lambda _m, u: u.split('?')[0] == 'https://meta.bizyair.ai/v1/webapp/57862/detail', (200, envelope(APP_57862_DETAIL))),
            (lambda _m, u: u.split('?')[0] == 'https://pricing.bizyair.ai/v1/modelzoo/gpu_pricing', (200, GPU_PRICING)),
            (lambda m, u: m == 'POST' and u.split('?')[0] == 'https://api.bizyair.ai/v1/webapp/task/openapi/create', (200, {'requestId': request_id})),
            (lambda _m, u: u.split('?')[0] == f'https://api.bizyair.ai/v1/webapp/task/openapi/{request_id}', (200, task_resp)),
            (lambda _m, u: u.split('?')[0] == f'https://api.bizyair.ai/v1/webapp/task/openapi/{request_id}/outputs', (200, outputs_resp)),
            (lambda _m, u: u in output_urls, (200, PNG)),
        ]
        if balances is not None:
            routes.append((lambda _m, u: u.split('?')[0] == 'https://api.bizyair.ai/v1/wallet', _wallet_route(balances)))
        return routes

    def _run_app(self, *, task_resp, outputs_resp, balances=None, env=None, request_id='r1'):
        net = FakeNet(self._app_routes(task_resp=task_resp, outputs_resp=outputs_resp, balances=balances, request_id=request_id))
        with tempfile.TemporaryDirectory() as tmp:
            result = run_cli(['run', '57862', '--prompt', 'a cat', '-o', tmp, '--confirm-run'], net, env=env)
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(result.out.count('RESULT: '), 1)
        return json.loads(result.out[result.out.index('RESULT: ') + 8:].splitlines()[0]), net

    def test_card_prints_price_line(self) -> None:
        args = argparse.Namespace(
            prompt='a cat', image=None, audio=None, video=None, param=[], seed=None, random_seed=False,
            steps=None, duration=None, width=None, height=None, aspect_ratio=None, resolution=None, model_name=None,
        )
        summary = {'identity': {'name': 'Cool App', 'type': 'Application'}, 'execution_support': {'supported': True}}
        price = run_report.price_facts(app=True, rates=GPU_PRICING['data'])
        text = remote.build_remote_prefilled_card(summary, args, resolved_object_id='57862', price=price)
        self.assertEqual(text.count('PRICE: '), 1)
        self.assertIn('"gpu_usd_per_minute":{"RTX 4090":0.008,"RTX 5090":0.014,"H200":0.042}', text)

    def test_success_prints_result(self) -> None:
        facts, _ = self._run_app(
            task_resp=envelope({'status': 'Success'}),
            outputs_resp=envelope({'request_id': 'r1', 'status': 'Success', 'outputs': [{'object_url': 'https://files.test/a.png', 'output_ext': '.png', 'cost_time': 5200}]}),
            balances=[67, 64],
        )
        self.assertEqual(
            facts,
            {'status': 'Success', 'model': 'Cool App', 'id': '57862', 'seconds': 5.2, 'request_id': 'r1',
             'balance_change_usd': -0.003, 'balance_before_usd': 0.067, 'balance_usd': 0.064,
             'balance_note': run_report.BALANCE_NOTE},
        )

    def test_app_57862_worked_out_charge(self) -> None:
        rid = APP_57862_RUN['outputs']['data']['request_id']
        facts, _ = self._run_app(
            task_resp=APP_57862_RUN['task'],
            outputs_resp=APP_57862_RUN['outputs'],
            balances=[APP_57862_RUN['balance_before'], APP_57862_RUN['balance_after']],
            request_id=rid,
        )
        self.assertEqual((facts['balance_change_usd'], facts['balance_usd'], facts['seconds']), (-0.079, -0.016, 112.8))
        self.assertIn('overdrawn', facts['notes'])

    def test_batch_child_prints_no_balance(self) -> None:
        facts, net = self._run_app(
            task_resp=envelope({'status': 'Success'}),
            outputs_resp=envelope({'request_id': 'r1', 'status': 'Success', 'outputs': [{'object_url': 'https://files.test/a.png', 'output_ext': '.png'}]}),
            env={run_report.BATCH_CHILD_ENV: '1'},
        )
        self.assertFalse(any('/v1/wallet' in u for u in net.urls()))
        self.assertEqual(facts['notes'], ['batch_task_cost_in_batch_total'])
        self.assertNotIn('balance_usd', facts)

    def test_run_without_confirm_shows_card_and_does_not_submit(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/webapp/57862/detail': envelope(APP_57862_DETAIL),
            'https://pricing.bizyair.ai/v1/modelzoo/gpu_pricing': GPU_PRICING,
        }
        net = FakeNet(routes)
        result = run_cli(['run', '57862', '--prompt', 'a cat'], net)
        self.assertEqual(result.code, 3, result.err)
        self.assertEqual(net.submits(), [])
        self.assertIn('Cool App', result.out)
        self.assertIn('PRICE: ', result.out)

    def test_check_reports_negative_balance(self) -> None:
        net = FakeNet({'https://api.bizyair.ai/v1/wallet': envelope({'gift_balance': -16})})
        result = run_cli(['check', '--api-key', 'sk-test'], net)
        self.assertEqual(result.code, 1)
        payload = json.loads(result.out)
        self.assertEqual((payload['status'], payload['balance_usd']), ('no_balance', '-$0.016'))
        self.assertIn('-$0.016', payload['message'])


class RunSummaryCardTest(unittest.TestCase):
    def _card_block(self, output: str) -> str:
        self.assertIn('**Run summary · ', output, output)
        return output[output.index('**Run summary · '):]

    def test_modelzoo_success_prints_summary_card_without_request_id_or_base64(self) -> None:
        routes = {
            f'https://meta.bizyair.ai/v1/modelzoo/detail/{ENDPOINT}': DETAIL,
            'https://api.bizyair.ai/v1/wallet': _wallet_route([67, 64]),
            f'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/{ENDPOINT}': envelope({'request_id': 'req-mz-1'}),
            'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/req-mz-1': envelope({
                'status': 'Success',
                'cost_times': {'total_cost_time': 7432},
                'outputs': {'images': ['https://files.test/out.png']},
            }),
            'https://files.test/out.png': (200, PNG),
        }
        with tempfile.TemporaryDirectory() as tmp:
            pic = Path(tmp) / 'cat.png'
            pic.write_bytes(PNG)
            out_dir = Path(tmp) / 'out'
            result = run_cli(
                ['modelzoo-run', ENDPOINT, '--param', 'prompt=sunny cat', '--image', str(pic), '-o', str(out_dir), '--confirm-run'],
                FakeNet(routes),
            )
        self.assertEqual(result.code, 0, result.err)
        card = self._card_block(result.out)
        self.assertIn('**Run summary · ByteDance Seedream 5.5 Image to Image Edit**', card)
        self.assertIn(f'- Model: `{ENDPOINT}`', card)
        self.assertIn('- Prompt: `sunny cat`', card)
        self.assertIn('- Inputs: `cat.png`', card)
        self.assertIn('- Time & cost: 7.4s · balance change -$0.003 (balance $0.064)', card)
        self.assertIn('https://files.test/out.png', card)
        non_output = '\n'.join(line for line in card.splitlines() if not line.startswith('- Output:'))
        self.assertNotIn('req-mz-1', non_output)
        self.assertNotIn('request_id', card.lower())
        self.assertNotIn('data:image/', card)
        self.assertNotIn('credits', card.lower())

    def test_app_success_prints_human_labels_without_request_id_or_expiry(self) -> None:
        detail = {
            'id': 57862,
            'name': 'Cool App',
            'input_nodes': [
                {'variable_name': '1:Prompt.text', 'node_name': 'Prompt', 'field_name': 'text',
                 'field_label': 'Prompt', 'field_type': 'customtext', 'field_value': 'default'},
                {'variable_name': '2:Sampler.seed', 'node_name': 'KSampler', 'field_name': 'seed',
                 'field_label': 'Seed', 'field_type': 'number', 'field_value': 42},
                {'variable_name': '3:LoadImage.image', 'node_name': 'LoadImage', 'field_name': 'image',
                 'field_label': 'Reference', 'field_type': 'hidden', 'field_value': 'https://demo/a.png'},
            ],
        }
        routes = {
            'https://meta.bizyair.ai/v1/webapp/57862/detail': envelope(detail),
            'https://api.bizyair.ai/v1/wallet': _wallet_route([67, 64]),
            'https://api.bizyair.ai/v1/upload/token': envelope({
                'file': {'object_key': 'in/face.png', 'access_key_id': 'ak', 'access_key_secret': 'sk', 'security_token': 'st'},
                'storage': {'bucket': 'b', 'endpoint': 'oss-cn.aliyuncs.com'},
            }),
            'https://b.oss-cn.aliyuncs.com/in/face.png': (200, b''),
            'https://meta.bizyair.ai/v1/input_resource/commit': envelope({'url': 'https://storage.bizyair.ai/in/face.png'}),
            'https://api.bizyair.ai/v1/webapp/task/openapi/create': {'requestId': 'req-app-9'},
            'https://api.bizyair.ai/v1/webapp/task/openapi/req-app-9': envelope({
                'status': 'Success',
                'expired_at': '2026-12-23T00:00:00Z',
                'cost_times': {'total_cost_time': 5200},
            }),
            'https://api.bizyair.ai/v1/webapp/task/openapi/req-app-9/outputs': envelope({
                'request_id': 'req-app-9',
                'status': 'Success',
                'outputs': [{'object_url': 'https://files.test/app-out.png', 'output_ext': '.png', 'cost_time': 5200}],
            }),
            'https://files.test/app-out.png': (200, PNG),
        }
        with tempfile.TemporaryDirectory() as tmp:
            pic = Path(tmp) / 'face.png'
            pic.write_bytes(PNG)
            out_file = Path(tmp) / 'final.png'
            result = run_cli(
                ['run', '57862', '--prompt', 'portrait', '--image', str(pic), '--seed', '7', '-o', str(out_file), '--confirm-run'],
                FakeNet(routes),
            )
        self.assertEqual(result.code, 0, result.err)
        card = self._card_block(result.out)
        self.assertIn('**Run summary · Cool App**', card)
        self.assertIn('- Model: `57862`', card)
        self.assertIn('- Prompt: `portrait`', card)
        self.assertIn('- Parameters: `Seed=7`', card)
        self.assertIn('- Inputs: `face.png`', card)
        self.assertIn('- Time & cost: 5.2s · balance change -$0.003 (balance $0.064)', card)
        self.assertIn('https://files.test/app-out.png', card)
        self.assertNotIn('req-app-9', card)
        self.assertNotIn('2026-12-23', card)
        self.assertNotIn('2:Sampler.seed', card)
        self.assertNotIn('https://storage.bizyair.ai/in/face.png', card)


if __name__ == '__main__':
    unittest.main()
