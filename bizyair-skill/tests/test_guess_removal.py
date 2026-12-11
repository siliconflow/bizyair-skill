from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, run_cli  # noqa: E402
import api  # noqa: E402
import remote  # noqa: E402
import search  # noqa: E402

NODES = [
    {'variable_name': '1:LoadImage.image', 'node_name': 'LoadImage', 'field_name': 'image', 'field_label': 'Face', 'field_type': 'hidden', 'field_value': 'https://x/face.png'},
    {'variable_name': '2:Text.text', 'node_name': 'FluxText', 'field_name': 'text', 'field_label': 'Prompt', 'field_type': 'customtext', 'field_value': 'a cat'},
    {'variable_name': '3:Sampler.seed', 'node_name': 'Sampler', 'field_name': 'seed', 'field_label': 'Seed', 'field_type': 'number', 'field_value': 0},
]


class OutputsKeepAllTest(unittest.TestCase):
    def test_every_output_is_listed_in_api_order(self) -> None:
        urls = ['https://f.test/a_temp_00001.png', 'https://f.test/rgthree.compare_temp_x.png', 'https://f.test/result.png']
        with tempfile.TemporaryDirectory() as tmp:
            saved = []
            for index, url in enumerate(urls):
                path = Path(tmp) / f'o{index}.png'
                path.write_bytes(b'x')
                saved.append({'file': str(path), 'output': {'object_url': url}})
            out = io.StringIO()
            with redirect_stdout(out):
                api.emit_downloaded_outputs({'saved': saved})
        lines = out.getvalue().splitlines()
        self.assertEqual(lines[0], 'OUTPUT_COUNT:3')
        self.assertEqual([line[len('OUTPUT_URL:'):] for line in lines if line.startswith('OUTPUT_URL:')], urls)
        self.assertNotIn('AUX_OUTPUT', out.getvalue())


class InfoShowsRealFieldsTest(unittest.TestCase):
    def _summary(self, **kw):
        webapp = {'ok': True, 'data': {'data': {'id': 9, 'name': 'App', 'input_nodes': NODES}}}
        return remote.build_remote_info_summary(
            bizy_model_id='9', detail_result=None, webapp_detail=webapp, fallback_model=None,
            version_detail=None, workflow={'nodes': [{'type': 'FluxText'}, {'type': 'FluxText'}]},
            execution_target={'supported': True}, **kw,
        )

    def test_summary_has_card_rows_and_no_inferred_keys(self) -> None:
        summary = self._summary()
        self.assertEqual(set(summary), {'identity', 'workflow_summary', 'input_fields', 'execution_support'})
        self.assertEqual([f['key'] for f in summary['input_fields']], ['1:LoadImage.image', '2:Text.text', '3:Sampler.seed'])
        image, text, seed = summary['input_fields']
        self.assertEqual((image['media'], image['hidden_media'], image['value']), ('image', True, 'https://x/face.png'))
        self.assertEqual((text['field_type'], text['value']), ('customtext', 'a cat'))
        self.assertTrue(seed['random_seed'])
        self.assertIsNone(seed['value'])

    def test_workflow_summary_is_counts_only(self) -> None:
        self.assertEqual(self._summary()['workflow_summary'], {'node_count': 2, 'top_node_types': [{'type': 'FluxText', 'count': 2}]})

    def test_identity_kind_comes_from_the_api_type_only(self) -> None:
        self.assertEqual(remote.remote_identity_label({'type': 'Workflow', 'web_app_id': 1}), 'Workflow')
        self.assertEqual(remote.remote_identity_label({'type': None, 'web_app_id': 1, 'base_model': 'x'}), 'Object')


class PrefillCardTest(unittest.TestCase):
    def test_card_lists_the_api_fields_from_the_wrapped_webapp_detail(self) -> None:
        net = FakeNet({
            'https://meta.bizyair.ai/v1/webapp/9/detail': envelope({'id': 9, 'name': 'App', 'input_nodes': NODES}),
        })
        result = run_cli(['prefill', '9', '--param', '1:LoadImage.image=https://x/mine.png'], net)
        self.assertEqual(result.code, 0, result.err)
        self.assertIn('### Input fields (3)', result.out)
        self.assertIn('`2:Text.text`', result.out)


class NoRecommendationsTest(unittest.TestCase):
    def test_semantic_plan_has_no_route(self) -> None:
        self.assertEqual(set(search.build_semantic_plan('lip sync a photo', 'video')), {'query', 'modality', 'search_queries'})


if __name__ == '__main__':
    unittest.main()
