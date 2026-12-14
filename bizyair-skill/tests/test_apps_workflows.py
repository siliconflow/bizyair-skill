from __future__ import annotations

import json
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import (  # noqa: E402
    PNG,
    FakeNet,
    envelope,
    fact_line,
    issues_of,
    load_fixture,
    run_cli,
)

RESPONSES_57656 = load_fixture('bugs', 'apps', 'responses_57656.json')
GPU_PRICING = load_fixture('gpu_pricing.json')
APP_57862_RUN = load_fixture('app_57862_run.json')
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
        return 200, envelope({'gift_balance_amount': next(it), 'recharge_balance_amount': 0})

    return answer


class AppValidationAndSafetyTest(unittest.TestCase):
    def test_ambiguous_prompt_and_param_errors_exit_2_without_submit(self) -> None:
        for cmd in ('prefill', 'run'):
            with self.subTest(cmd=cmd):
                net = FakeNet(RESPONSES_57656)
                res = run_cli([cmd, '57656', '--prompt', 'x'], net)
                self.assertEqual(res.code, 2, res.out + res.err)
                self.assertEqual(net.posts(), [])
                issues = issues_of(res)
                self.assertEqual(len(issues), 1)
                self.assertEqual((issues[0]['error'], issues[0]['param']), ('INVALID_PARAM', '--prompt'))
                self.assertEqual([f['key'] for f in issues[0]['text_fields']], ['7:CLIPTextEncode.text', '8:CLIPTextEncode.text'])

        for expected, flags in (
            ('AMBIGUOUS_PARAM', ('--param', 'text=hi')),
            ('UNKNOWN_PARAM', ('--param', 'bogus=hi')),
            ('FILE_NOT_FOUND', ('--image', './does-not-exist.png')),
        ):
            with self.subTest(expected=expected):
                net = FakeNet(RESPONSES_57656)
                res = run_cli(['run', '57656', *flags], net)
                self.assertEqual(res.code, 2, res.err)
                self.assertEqual(net.posts(), [])
                self.assertIn(expected, [i['error'] for i in issues_of(res)])

        routes_short = {
            'https://meta.bizyair.ai/v1/webapp/999/detail': envelope({
                'id': 999,
                'name': 'Expand',
                'input_nodes': [
                    {'variable_name': '78:easy mathInt.a', 'field_name': 'a', 'field_label': 'Left'},
                    {'variable_name': '80:easy mathInt.a', 'field_name': 'a', 'field_label': 'Top'},
                ],
            }),
        }
        res_amb = run_cli(['prefill', '999', '--param', 'a=100'], FakeNet(routes_short))
        self.assertEqual(res_amb.code, 2, res_amb.err)
        amb_issue = issues_of(res_amb)[0]
        self.assertEqual(amb_issue['error'], 'AMBIGUOUS_PARAM')
        self.assertIn('78:easy mathInt.a', amb_issue['candidates'])

        res_full = run_cli(['prefill', '999', '--param', '78:easy mathInt.a=100'], FakeNet(routes_short))
        self.assertEqual(res_full.code, 0, res_full.err)
        self.assertIn('100', res_full.out)

    def test_no_automatic_paid_retry_on_empty_create_response(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/webapp/57862/detail': envelope(APP_57862_DETAIL),
            'https://api.bizyair.ai/v1/webapp/task/openapi/create': (200, {}),
        }
        net = FakeNet(routes)
        res = run_cli(['run', '57862', '--prompt', 'a cat', '--confirm-run'], net)
        self.assertEqual(res.code, 1)
        self.assertEqual(len(net.submits()), 1)

    def test_model_detail_target_routing(self) -> None:
        net_app = FakeNet(RESPONSES_57656)
        res_app = run_cli(['model-detail', 'https://www.bizyair.ai/community/app/37774'], net_app)
        self.assertEqual(res_app.code, 2, res_app.err)
        self.assertEqual(net_app.requests, [])

        for target in ('https://www.bizyair.ai/community/models/publicity/57656', '57656'):
            with self.subTest(target=target):
                net = FakeNet(RESPONSES_57656)
                res = run_cli(['model-detail', target], net)
                self.assertEqual(res.code, 0, res.err)
                self.assertTrue(any('/bizy_models/57656/detail' in u for u in net.urls()))


class ExecutionMappingAndCollisionTest(unittest.TestCase):
    def _collision_routes(self) -> dict:
        return {
            'https://meta.bizyair.ai/v1/webapp/57548/detail': envelope({
                'id': 57548, 'name': 'LTX 2.5 Image-to-Video', 'base_model': 'LTX-2',
                'ref_bizy_model_id': 56416,
                'input_nodes': [{'variable_name': '10:Prompt.text', 'node_name': 'Prompt', 'field_label': 'Prompt', 'field_type': 'STRING', 'field_value': 'demo'}],
            }),
            'https://meta.bizyair.ai/v1/bizy_models/57548/detail': envelope({
                'id': 57548, 'name': 'FIBO2_DEV_t2i', 'type': 'Workflow',
                'versions': [{'id': 58715, 'version': 'v1.0', 'base_model': 'FIBO', 'public': True, 'available': True}],
            }),
            'https://meta.bizyair.ai/v1/bizy_models/versions/57548': envelope({
                'id': 57548, 'version': 'v1.0', 'base_model': 'LTX-2', 'public': True, 'available': True, 'file_name': 'ltx.json',
            }),
            'https://meta.bizyair.ai/v1/bizy_models/versions/58715': envelope({
                'id': 58715, 'version': 'v1.0', 'base_model': 'FIBO', 'public': True, 'available': True, 'file_name': 'fibo.json',
            }),
            'https://meta.bizyair.ai/v1/resolve/BizyModelVersion/57548': envelope({'nodes': [{'id': 1, 'type': 'LTXNode'}], 'links': []}),
            'https://meta.bizyair.ai/v1/resolve/BizyModelVersion/58715': envelope({'nodes': [{'id': 1, 'type': 'FiboNode'}], 'links': []}),
            'https://pricing.bizyair.ai/v1/modelzoo/gpu_pricing': GPU_PRICING,
        }

    def test_model_asset_id_maps_to_executable_app_while_workflow_stays_info_only(self) -> None:
        routes_app = {
            'https://meta.bizyair.ai/v1/bizy_models/56818/detail': (400, {'code': 20015, 'message': 'invalid param'}),
            'https://meta.bizyair.ai/v1/webapp/56818/detail': (404, {'code': 20224, 'message': 'not found'}),
            'https://meta.bizyair.ai/v1/bizy_models/community': envelope({
                'list': [{'id': 56818, 'name': 'Qwen Workflow App', 'type': 'Application', 'versions': [{'id': 57978}]}],
                'total': 1,
            }),
            'https://meta.bizyair.ai/v1/webapp/57978/detail': envelope({'id': 57978, 'name': 'Qwen Workflow App', 'input_nodes': [{'variable_name': 'prompt'}]}),
            'https://meta.bizyair.ai/v1/bizy_models/versions/57978': envelope({'id': 57978}),
            'https://meta.bizyair.ai/v1/resolve/BizyModelVersion/57978': envelope({'nodes': [{'type': 'LoadImage'}, {'type': 'CLIPTextEncode'}]}),
        }
        res_info = run_cli(['info', '56818'], FakeNet(routes_app))
        self.assertEqual(res_info.code, 0, res_info.err)
        payload = json.loads(res_info.out)
        self.assertEqual(payload['execution_object_id'], '57978')
        summary = payload['result']['summary']
        self.assertTrue(summary['execution_support']['supported'])
        self.assertEqual(summary['execution_support']['mode'], 'direct_webapp')
        self.assertEqual(summary['identity']['web_app_id'], 57978)
        self.assertEqual([f['key'] for f in summary['input_fields']], ['prompt'])
        self.assertEqual(summary['workflow_summary']['node_count'], 2)

        res_prefill = run_cli(['prefill', '56818'], FakeNet(routes_app))
        self.assertEqual(res_prefill.code, 0, res_prefill.err)
        self.assertIn('57978', res_prefill.out)
        self.assertIn('56818', res_prefill.out)

        routes_wf = {
            'https://meta.bizyair.ai/v1/bizy_models/56900/detail': envelope({
                'id': 56900, 'name': 'Pure Workflow', 'type': 'Workflow', 'versions': [{'id': 57900}],
            }),
            'https://meta.bizyair.ai/v1/webapp/56900/detail': (404, {'message': 'not found'}),
            'https://meta.bizyair.ai/v1/bizy_models/versions/57900': envelope({'id': 57900}),
        }
        net_wf = FakeNet(routes_wf)
        res_wf = run_cli(['info', '56900'], net_wf)
        self.assertEqual(res_wf.code, 0, res_wf.err)
        wf_support = json.loads(res_wf.out)['result']['summary']['execution_support']
        self.assertFalse(wf_support['supported'])
        self.assertEqual(wf_support['mode'], 'workflow_info_only')
        self.assertFalse(any('/v1/webapp/57900/detail' in u for u in net_wf.urls()))

    def test_multipage_catalog_lookup_finds_deep_app_and_stops_at_total(self) -> None:
        total = 275
        rows = [{'id': 1000 + i, 'name': f'App {i}', 'type': 'Application', 'versions': [{'id': 5000 + i}]} for i in range(total)]

        def community(_m: str, url: str, _b):
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            if qs.get('model_types') != ['Application']:
                return envelope({'list': [], 'total': 0})
            page = int(qs.get('current', ['1'])[0])
            size = int(qs.get('page_size', ['100'])[0])
            start = (page - 1) * size
            return envelope({'list': rows[start:start + size], 'total': total})

        net_found = FakeNet({
            'https://meta.bizyair.ai/v1/bizy_models/community': community,
            'https://meta.bizyair.ai/v1/webapp/5270/detail': envelope({'id': 5270, 'name': 'App 270', 'input_nodes': []}),
            'https://meta.bizyair.ai/v1/bizy_models/versions/5270': envelope({'id': 5270}),
        })
        res_found = run_cli(['info', '1270'], net_found)
        self.assertEqual(res_found.code, 0, res_found.err)
        self.assertEqual(json.loads(res_found.out)['execution_object_id'], '5270')

        net_missing = FakeNet({
            'https://meta.bizyair.ai/v1/bizy_models/community': community,
            'https://meta.bizyair.ai/v1/bizy_models/official': envelope({'list': [], 'total': 0}),
        })
        res_missing = run_cli(['info', '999999'], net_missing)
        self.assertEqual(res_missing.code, 2)
        app_pages = [
            int(urllib.parse.parse_qs(urllib.parse.urlparse(u).query).get('current', ['1'])[0])
            for u in net_missing.urls()
            if '/bizy_models/community' in u and 'model_types=Application' in u
        ]
        self.assertEqual(max(app_pages), 3)

    def test_cross_type_id_collision_respects_link_kind_for_info_prefill_and_download(self) -> None:
        routes = self._collision_routes()
        res_app = run_cli(['info', 'https://www.bizyair.ai/community/app/57548'], FakeNet(routes))
        self.assertEqual(res_app.code, 0, res_app.err)
        p_app = json.loads(res_app.out)
        self.assertEqual(p_app['result']['summary']['identity']['name'], 'LTX 2.5 Image-to-Video')
        self.assertEqual(p_app['result']['summary']['identity']['type'], 'Application')
        self.assertEqual(p_app['page_url'], 'https://www.bizyair.ai/community/app/57548')
        self.assertEqual(p_app['result']['summary']['id_collision']['resolution'], 'webapp_app_version')
        self.assertEqual(p_app['result']['summary']['id_collision']['model']['name'], 'FIBO2_DEV_t2i')

        res_pre_app = run_cli(['prefill', 'https://www.bizyair.ai/community/app/57548'], FakeNet(routes))
        self.assertEqual(res_pre_app.code, 0, res_pre_app.err)
        self.assertIn('LTX 2.5 Image-to-Video', res_pre_app.out)
        self.assertIn('/community/models/publicity/57548', res_pre_app.out)

        for target in ('57548', 'https://www.bizyair.ai/community/models/publicity/57548'):
            res_wf = run_cli(['info', target], FakeNet(routes))
            self.assertEqual(res_wf.code, 0, res_wf.err)
            summary = json.loads(res_wf.out)['result']['summary']
            self.assertEqual(summary['identity']['name'], 'FIBO2_DEV_t2i')
            self.assertEqual(summary['id_collision']['resolution'], 'model_workflow')
            self.assertIn('https://www.bizyair.ai/community/app/57548', summary['id_collision']['hint'])

        res_pre_wf = run_cli(['prefill', '57548'], FakeNet(routes))
        self.assertEqual(res_pre_wf.code, 0, res_pre_wf.err)
        self.assertIn('FIBO2_DEV_t2i', res_pre_wf.out)
        self.assertIn('https://www.bizyair.ai/community/app/57548', res_pre_wf.out)

        with tempfile.TemporaryDirectory() as tmp:
            app_json = Path(tmp) / 'ltx.json'
            dl_app = run_cli(['download-workflow', 'https://www.bizyair.ai/community/app/57548', '-o', str(app_json)], FakeNet(routes))
            self.assertEqual(dl_app.code, 0, dl_app.err)
            self.assertEqual(json.loads(app_json.read_text(encoding='utf-8'))['nodes'][0]['type'], 'LTXNode')

            wf_json = Path(tmp) / 'fibo.json'
            dl_wf = run_cli(['download-workflow', 'https://www.bizyair.ai/community/models/publicity/57548', '-o', str(wf_json)], FakeNet(routes))
            self.assertEqual(dl_wf.code, 0, dl_wf.err)
            self.assertEqual(json.loads(wf_json.read_text(encoding='utf-8'))['nodes'][0]['type'], 'FiboNode')
            self.assertEqual(json.loads(dl_wf.out)['id_collision']['resolution'], 'model_workflow')

    def test_lora_collision_and_prefill_model_detail_hint_pairing(self) -> None:
        lora_routes = {
            'https://meta.bizyair.ai/v1/webapp/56747/detail': envelope({
                'id': 56747, 'name': 'Replace White Background', 'base_model': 'Qwen-Image',
                'ref_bizy_model_id': 55650, 'input_nodes': [],
            }),
            'https://meta.bizyair.ai/v1/bizy_models/versions/56747': envelope({'id': 56747, 'base_model': 'Qwen-Image'}),
            'https://meta.bizyair.ai/v1/bizy_models/56747/detail': envelope({
                'id': 56747, 'name': 'minimax_lora.safetensors', 'type': 'LoRA', 'versions': [{'id': 57888}],
            }),
        }
        bare = run_cli(['info', '56747'], FakeNet(lora_routes))
        self.assertEqual(bare.code, 0, bare.err)
        self.assertEqual(json.loads(bare.out)['result']['summary']['identity']['type'], 'Application')

        model_url = run_cli(['info', 'https://www.bizyair.ai/community/models/publicity/56747'], FakeNet(lora_routes))
        self.assertEqual(model_url.code, 0, model_url.err)
        self.assertEqual(json.loads(model_url.out)['result']['summary']['identity']['type'], 'LoRA')

        pre_col = run_cli(['prefill', '56747'], FakeNet(lora_routes))
        self.assertEqual(pre_col.code, 0, pre_col.err)
        self.assertIn('model-detail 56747', pre_col.out)

        no_col_routes = {k: v for k, v in lora_routes.items() if 'bizy_models/56747/detail' not in k}
        pre_clean = run_cli(['prefill', '56747'], FakeNet(no_col_routes))
        self.assertEqual(pre_clean.code, 0, pre_clean.err)
        self.assertNotIn('model-detail', pre_clean.out)


class AppRunCardAndSummaryTest(unittest.TestCase):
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

    def test_run_gate_prints_runtime_gpu_pricing_without_submitting(self) -> None:
        net = FakeNet({
            'https://meta.bizyair.ai/v1/webapp/57862/detail': envelope(APP_57862_DETAIL),
            'https://pricing.bizyair.ai/v1/modelzoo/gpu_pricing': GPU_PRICING,
        })
        res = run_cli(['run', '57862', '--prompt', 'a cat'], net)
        self.assertEqual(res.code, 3, res.err)
        self.assertEqual(net.submits(), [])
        self.assertIn('Cool App', res.out)
        price = fact_line(res.out, 'PRICE')
        self.assertEqual(price['basis'], 'runtime')
        self.assertEqual(price['gpu_usd_per_minute'], {'RTX 4090': 0.008, 'RTX 5090': 0.014, 'H200': 0.042})

        res_no_rates = run_cli(['run', '57862', '--prompt', 'a cat'], FakeNet({
            'https://meta.bizyair.ai/v1/webapp/57862/detail': envelope(APP_57862_DETAIL),
        }))
        self.assertEqual(res_no_rates.code, 3, res_no_rates.err)
        self.assertEqual(fact_line(res_no_rates.out, 'PRICE'), {'basis': 'runtime'})

    def test_app_run_result_facts_and_overdrawn_fixture(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            res_ok = run_cli(
                ['run', '57862', '--prompt', 'a cat', '-o', tmp, '--confirm-run'],
                FakeNet(self._app_routes(
                    task_resp=envelope({'status': 'Success'}),
                    outputs_resp=envelope({'request_id': 'r1', 'status': 'Success', 'outputs': [{'object_url': 'https://files.test/a.png', 'output_ext': '.png', 'cost_time': 5200}]}),
                    balances=[67, 64],
                )),
            )
        self.assertEqual(res_ok.code, 0, res_ok.err)
        f_ok = fact_line(res_ok.out, 'RESULT')
        self.assertEqual((f_ok['status'], f_ok['model'], f_ok['id'], f_ok['seconds']), ('Success', 'Cool App', '57862', 5.2))
        self.assertEqual((f_ok['balance_change_usd'], f_ok['balance_before_usd'], f_ok['balance_usd']), (-0.003, 0.067, 0.064))
        self.assertTrue(f_ok['balance_note'])

        rid = APP_57862_RUN['outputs']['data']['request_id']
        with tempfile.TemporaryDirectory() as tmp:
            res_od = run_cli(
                ['run', '57862', '--prompt', 'a cat', '-o', tmp, '--confirm-run'],
                FakeNet(self._app_routes(
                    task_resp=APP_57862_RUN['task'],
                    outputs_resp=APP_57862_RUN['outputs'],
                    balances=[APP_57862_RUN['balance_before'], APP_57862_RUN['balance_after']],
                    request_id=rid,
                )),
            )
        self.assertEqual(res_od.code, 0, res_od.err)
        f_od = fact_line(res_od.out, 'RESULT')
        self.assertEqual((f_od['balance_change_usd'], f_od['balance_usd'], f_od['seconds']), (-0.079, -0.016, 112.8))
        self.assertIn('overdrawn', f_od['notes'])

    def test_app_success_summary_card_uses_human_labels_without_request_id_or_expiry(self) -> None:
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
                'status': 'Success', 'expired_at': '2026-12-23T00:00:00Z', 'cost_times': {'total_cost_time': 5200},
            }),
            'https://api.bizyair.ai/v1/webapp/task/openapi/req-app-9/outputs': envelope({
                'request_id': 'req-app-9', 'status': 'Success',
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
        card = result.out[result.out.rindex('**Run summary'):]
        for token in ('57862', 'portrait', 'Seed=7', 'face.png', '5.2s', '-$0.003', '$0.064', 'https://files.test/app-out.png'):
            self.assertIn(token, card)
        for forbidden in ('req-app-9', '2026-12-23', '2:Sampler.seed', 'https://storage.bizyair.ai/in/face.png'):
            self.assertNotIn(forbidden, card)


class SearchAndWorkflowExportTest(unittest.TestCase):
    def test_search_and_search_workflows_candidate_urls_and_hints(self) -> None:
        routes_app = {
            'https://meta.bizyair.ai/v1/bizy_models/community': envelope({
                'list': [{'id': 55649, 'name': 'Replace | White', 'type': 'Application', 'versions': [{'id': 56747, 'base_model': 'Qwen-Image', 'available': True}]}],
                'total': 1,
            }),
        }
        res_s = run_cli(['search', 'replace', '--reply-format', 'json'], FakeNet(routes_app))
        self.assertEqual(res_s.code, 0, res_s.err)
        cand = json.loads(res_s.out)['candidates'][0]
        self.assertEqual((cand['id'], cand['bizy_model_id'], cand['bizy_model_version_id']), (56747, 55649, 56747))
        self.assertTrue(cand['page_url'].endswith('/community/app/56747'))

        res_s_md = run_cli(['search', 'replace'], FakeNet(routes_app))
        self.assertEqual(res_s_md.code, 0, res_s_md.err)
        self.assertIn('Replace \\| White', res_s_md.out)

        res_wf_md = run_cli(['search-workflows', 'flux2_klein_9b_v2', '--reply-format', 'markdown'], FakeNet(RESPONSES_57656))
        self.assertEqual(res_wf_md.code, 0, res_wf_md.err)
        self.assertIn('57656', res_wf_md.out)
        self.assertIn('run 57656', res_wf_md.out)
        self.assertNotRegex(res_wf_md.out, r'(?i)linked app:\s*no|view\s*/\s*export only|no linked app')

        res_wf_json = run_cli(['search-workflows', 'flux2_klein_9b_v2', '--reply-format', 'json'], FakeNet(RESPONSES_57656))
        self.assertEqual(res_wf_json.code, 0, res_wf_json.err)
        item = next(r for r in json.loads(res_wf_json.out)['results'] if r['id'] == 57656)
        self.assertTrue(item['page_url'].endswith('/community/models/publicity/57656'))
        self.assertEqual(item['page_url'], item['source_url'])
        self.assertNotIn('has_linked_app', item)

    def test_download_workflow_fallback_uses_selected_version_id(self) -> None:
        detail = {
            'id': 56975, 'name': 'Demo Workflow', 'type': 'Workflow',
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
            res = run_cli(['download-workflow', '56975', '--version', 'v2', '-o', str(out_file)], net)
            self.assertEqual(res.code, 0, res.err)
            self.assertEqual(json.loads(out_file.read_text(encoding='utf-8')), workflow_doc)
        self.assertTrue(any(u.endswith('/v1/webapp/222/detail') for u in net.urls()))
        self.assertFalse(any('/111/' in u or u.endswith('/111') for u in net.urls()))


if __name__ == '__main__':
    unittest.main()
