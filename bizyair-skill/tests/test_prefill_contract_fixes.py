from __future__ import annotations

import argparse
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, run_cli  # noqa: E402
import capabilities  # noqa: E402
import remote  # noqa: E402


class RemoteParamAmbiguityTest(unittest.TestCase):
    NODES = [
        {'variable_name': '78:easy mathInt.a', 'field_name': 'a', 'field_label': '3. Extend size to the left'},
        {'variable_name': '80:easy mathInt.a', 'field_name': 'a', 'field_label': '4. Upward expansion size'},
    ]

    def test_ambiguous_short_name_is_rejected(self) -> None:
        issues = remote.app_input_issues(self.NODES, argparse.Namespace(param=['a=100']))
        self.assertEqual(issues[0]['error'], 'AMBIGUOUS_PARAM')
        self.assertIn('78:easy mathInt.a', issues[0]['candidates'])

    def test_variable_name_is_allowed(self) -> None:
        issues = remote.app_input_issues(self.NODES, argparse.Namespace(param=['78:easy mathInt.a=100']))
        self.assertEqual(issues, [])


class WorkflowSummaryTest(unittest.TestCase):
    def test_wrapped_workflow_is_unwrapped(self) -> None:
        summary = remote.build_remote_info_summary(
            bizy_model_id='1', detail_result=None, webapp_detail=None, fallback_model=None,
            version_detail=None,
            workflow={'ok': True, 'data': {'nodes': [{'type': 'LoadImage'}, {'type': 'CLIPTextEncode'}]}},
            execution_target={'supported': True},
        )
        self.assertEqual(summary['workflow_summary']['node_count'], 2)


class CostSafetyTest(unittest.TestCase):
    def test_no_automatic_paid_retry(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/webapp/57862/detail': envelope({
                'id': 57862,
                'name': 'App',
                'input_nodes': [
                    {'variable_name': '1:Prompt.text', 'node_name': 'Prompt', 'field_name': 'text',
                     'field_label': 'Prompt', 'field_type': 'text', 'field_value': 'default'},
                ],
            }),
            'https://api.bizyair.ai/v1/webapp/task/openapi/create': (200, {}),
        }
        net = FakeNet(routes)
        result = run_cli(['run', '57862', '--prompt', 'a cat', '--confirm-run'], net)
        self.assertEqual(result.code, 1)
        self.assertEqual(len(net.submits()), 1)


class OutpaintCapabilityTest(unittest.TestCase):
    def test_outpaint_aliases_and_terms(self) -> None:
        cap = capabilities.detect('outpaint 16:9')
        self.assertIsNotNone(cap)
        self.assertEqual(cap['name'], 'outpaint')
        self.assertIn('outpaint', capabilities.search_terms('outpaint 16:9', cap))
        self.assertIn('bizyair/image-tools/outpaint', capabilities.preferred_endpoints(cap))


if __name__ == '__main__':
    unittest.main()
