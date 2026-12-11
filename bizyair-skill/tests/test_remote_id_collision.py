from __future__ import annotations

import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import envelope as _http_envelope  # noqa: E402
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

    def test_workflow_keeps_model_identity(self) -> None:
        workflow = _resp({'id': 56747, 'name': 'WF', 'type': 'Workflow'})
        self.assertFalse(remote.should_prefer_webapp_identity(workflow, WEBAPP))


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
