from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope as _http_envelope, run_cli  # noqa: E402
import api  # noqa: E402
import app  # noqa: E402
import remote  # noqa: E402
import search  # noqa: E402


def _resp(data):
    return {'ok': True, 'status': 200, 'data': _http_envelope(data)}


WEBAPP = _resp({
    'id': 56747, 'name': 'Replace White Background - QWen Image Edit 2511',
    'base_model': 'Qwen-Image', 'ref_bizy_model_id': 55650,
    'input_nodes': [{'variable_name': '76:TextEncode.prompt', 'field_name': 'prompt'}],
})
VERSION = _resp({'id': 56747, 'base_model': 'Qwen-Image', 'sign': 'abc', 'path': 'app.json'})
LORA = _resp({
    'id': 56747, 'name': 'minimax_h3_flf2v_lora_v1.safetensors', 'type': 'LoRA',
    'versions': [{'id': 57888, 'base_model': 'MiniMax H3'}],
})


class PrefillCallTest(unittest.TestCase):
    def test_app_asset_input_shows_executable_version_id(self) -> None:
        args = app.run_parser('prefill').parse_args(['56818'])
        summary = {
            'identity': {
                'name': 'Qwen Image 2.1 Turbo Text-to-Image Workflow',
                'type': 'Application', 'version_id': 57978, 'bizy_model_version_id': 57978,
            },
            'workflow_summary': {},
            'input_fields': [],
            'execution_support': {'supported': True},
        }
        text = remote.build_remote_prefilled_card(summary, args, resolved_object_id='56818')
        self.assertIn('`57978`', text)
        self.assertIn('`56818`', text)
        self.assertIn('Input ID', text)


class CollisionTest(unittest.TestCase):
    def test_prefers_webapp_over_colliding_lora(self) -> None:
        self.assertTrue(remote.should_prefer_webapp_identity(LORA, WEBAPP))
        detail = remote.build_webapp_app_detail('56747', WEBAPP, VERSION)
        data = api.extract_result_data(detail)
        self.assertEqual(data['type'], 'Application')
        self.assertEqual(data['bizy_model_version_id'], 56747)
        self.assertEqual(data['versions'][0]['id'], 56747)
        collision = remote.detect_model_webapp_collision(LORA, WEBAPP)
        self.assertEqual(collision['model']['type'], 'LoRA')
        self.assertEqual(collision['webapp']['id'], 56747)

    def test_workflow_keeps_model_identity_for_bare_number_but_app_url_wins(self) -> None:
        workflow = _resp({'id': 56747, 'name': 'WF', 'type': 'Workflow'})
        self.assertFalse(remote.should_prefer_webapp_identity(workflow, WEBAPP))
        self.assertFalse(remote.should_prefer_webapp_identity(workflow, WEBAPP, target_kind='number'))
        self.assertFalse(remote.should_prefer_webapp_identity(workflow, WEBAPP, target_kind='model'))
        self.assertTrue(remote.should_prefer_webapp_identity(workflow, WEBAPP, target_kind='app'))
        self.assertFalse(remote.should_prefer_webapp_identity(LORA, WEBAPP, target_kind='model'))

    def _collision_routes(self) -> dict:
        return {
            'https://meta.bizyair.ai/v1/webapp/57548/detail': _http_envelope({
                'id': 57548, 'name': 'LTX 2.5 Image-to-Video', 'base_model': 'LTX-2',
                'ref_bizy_model_id': 56416,
                'input_nodes': [{'variable_name': '10:Prompt.text', 'node_name': 'Prompt', 'field_label': 'Prompt', 'field_type': 'STRING', 'field_value': 'demo'}],
            }),
            'https://meta.bizyair.ai/v1/bizy_models/57548/detail': _http_envelope({
                'id': 57548, 'name': 'FIBO2_DEV_t2i', 'type': 'Workflow',
                'versions': [{'id': 58715, 'version': 'v1.0', 'base_model': 'FIBO', 'public': True, 'available': True}],
            }),
            'https://meta.bizyair.ai/v1/bizy_models/versions/57548': _http_envelope({
                'id': 57548, 'version': 'v1.0', 'base_model': 'LTX-2', 'public': True, 'available': True, 'file_name': 'ltx.json',
            }),
            'https://meta.bizyair.ai/v1/bizy_models/versions/58715': _http_envelope({
                'id': 58715, 'version': 'v1.0', 'base_model': 'FIBO', 'public': True, 'available': True, 'file_name': 'fibo.json',
            }),
            'https://meta.bizyair.ai/v1/resolve/BizyModelVersion/57548': _http_envelope({'nodes': [{'id': 1, 'type': 'LTXNode'}], 'links': []}),
            'https://meta.bizyair.ai/v1/resolve/BizyModelVersion/58715': _http_envelope({'nodes': [{'id': 1, 'type': 'FiboNode'}], 'links': []}),
            'https://api.bizyair.ai/w/v1/webapp/task/openapi/gpu_pricing': _http_envelope({'NVIDIA_RTX_4090.1': 0.5}),
        }

    def test_app_url_resolves_ai_app_even_when_workflow_shares_id(self) -> None:
        routes = self._collision_routes()
        res_info = run_cli(['info', 'https://www.bizyair.ai/community/app/57548'], FakeNet(routes))
        self.assertEqual(res_info.code, 0, res_info.err)
        payload = json.loads(res_info.out)
        summary = payload['result']['summary']
        self.assertEqual(summary['identity']['name'], 'LTX 2.5 Image-to-Video')
        self.assertEqual(summary['identity']['type'], 'Application')
        self.assertEqual(payload['page_url'], 'https://www.bizyair.ai/community/app/57548')
        self.assertEqual(summary['id_collision']['resolution'], 'webapp_app_version')
        self.assertEqual(summary['id_collision']['model']['name'], 'FIBO2_DEV_t2i')

        res_prefill = run_cli(['prefill', 'https://www.bizyair.ai/community/app/57548'], FakeNet(routes))
        self.assertEqual(res_prefill.code, 0, res_prefill.err)
        self.assertIn('LTX 2.5 Image-to-Video', res_prefill.out)
        self.assertIn('ID collision', res_prefill.out)
        self.assertIn('/community/models/publicity/57548', res_prefill.out)

    def test_bare_id_and_publicity_url_report_colliding_app_link(self) -> None:
        routes = self._collision_routes()
        for target in ('57548', 'https://www.bizyair.ai/community/models/publicity/57548'):
            res_info = run_cli(['info', target], FakeNet(routes))
            self.assertEqual(res_info.code, 0, res_info.err)
            summary = json.loads(res_info.out)['result']['summary']
            self.assertEqual(summary['identity']['name'], 'FIBO2_DEV_t2i')
            self.assertEqual(summary['id_collision']['resolution'], 'model_workflow')
            self.assertEqual(summary['id_collision']['webapp']['name'], 'LTX 2.5 Image-to-Video')
            self.assertIn('https://www.bizyair.ai/community/app/57548', summary['id_collision']['hint'])

        res_prefill = run_cli(['prefill', '57548'], FakeNet(routes))
        self.assertEqual(res_prefill.code, 0, res_prefill.err)
        self.assertIn('FIBO2_DEV_t2i', res_prefill.out)
        self.assertIn('ID collision', res_prefill.out)
        self.assertIn('https://www.bizyair.ai/community/app/57548', res_prefill.out)

    def test_download_workflow_respects_app_vs_publicity_url_on_collision(self) -> None:
        routes = self._collision_routes()
        with tempfile.TemporaryDirectory() as tmp:
            app_json = Path(tmp) / 'ltx.json'
            res_app = run_cli(['download-workflow', 'https://www.bizyair.ai/community/app/57548', '-o', str(app_json)], FakeNet(routes))
            self.assertEqual(res_app.code, 0, res_app.err)
            self.assertEqual(json.loads(app_json.read_text(encoding='utf-8'))['nodes'][0]['type'], 'LTXNode')

            wf_json = Path(tmp) / 'fibo.json'
            res_wf = run_cli(['download-workflow', 'https://www.bizyair.ai/community/models/publicity/57548', '-o', str(wf_json)], FakeNet(routes))
            self.assertEqual(res_wf.code, 0, res_wf.err)
            self.assertEqual(json.loads(wf_json.read_text(encoding='utf-8'))['nodes'][0]['type'], 'FiboNode')
            out_data = json.loads(res_wf.out)
            self.assertEqual(out_data['id_collision']['resolution'], 'model_workflow')
            self.assertIn('https://www.bizyair.ai/community/app/57548', out_data['id_collision']['hint'])


class CandidateIdTest(unittest.TestCase):
    def test_app_id_matches_page_url(self) -> None:
        item = {
            'id': 55649, 'name': 'Replace White Background', 'type': 'Application',
            'versions': [{'id': 56747, 'base_model': 'Qwen-Image', 'available': True}],
        }
        candidate = search.summarize_remote_candidate(item)
        self.assertEqual(candidate['id'], 56747)
        self.assertEqual(candidate['bizy_model_id'], 55649)
        self.assertEqual(candidate['bizy_model_version_id'], 56747)
        self.assertTrue(candidate['page_url'].endswith('/community/app/56747'))
        text = search.build_candidate_reply_markdown([candidate])
        self.assertIn('App execution ID', text)
        self.assertIn('`56747`', text)
        self.assertIn('Model hub asset ID', text)
        self.assertIn('`55649`', text)


class WorkflowCandidateTest(unittest.TestCase):
    def test_page_url_matches_source_url(self) -> None:
        item = {
            'id': 56975, 'name': 'WF', 'type': 'Workflow',
            'versions': [{'id': 58144, 'version': 'v1.0'}],
        }
        candidate = search.summarize_workflow_candidate(item)
        self.assertTrue(candidate['page_url'].endswith('/community/models/publicity/56975'))
        self.assertEqual(candidate['page_url'], candidate['source_url'])


if __name__ == '__main__':
    unittest.main()
