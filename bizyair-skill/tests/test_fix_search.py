from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, load_fixture, run_cli  # noqa: E402

RESPONSES = load_fixture('bugs', 'apps', 'responses_57656.json')


class WorkflowSearchRunHintTest(unittest.TestCase):
    def test_search_points_to_run_card(self) -> None:
        result = run_cli(['search-workflows', 'flux2_klein_9b_v2', '--reply-format', 'markdown'], FakeNet(RESPONSES))
        self.assertEqual(result.code, 0, result.err)
        self.assertIn('run 57656', result.out)

    def test_json_has_no_linked_app_claim(self) -> None:
        result = run_cli(['search-workflows', 'flux2_klein_9b_v2', '--reply-format', 'json'], FakeNet(RESPONSES))
        self.assertEqual(result.code, 0, result.err)
        payload = json.loads(result.out)
        item = next(r for r in payload['results'] if r['id'] == 57656)
        self.assertNotIn('has_linked_app', item)


class CollisionCardTest(unittest.TestCase):
    def _prefill(self, *, colliding_model: bool) -> str:
        routes = {
            'https://meta.bizyair.ai/v1/webapp/123/detail': envelope({'id': 123, 'name': 'App', 'input_nodes': []}),
            'https://meta.bizyair.ai/v1/bizy_models/versions/123': envelope({'id': 123, 'base_model': 'SDXL'}),
        }
        if colliding_model:
            routes['https://meta.bizyair.ai/v1/bizy_models/123/detail'] = envelope({
                'id': 123, 'name': 'Asset', 'type': 'Checkpoint', 'versions': [{'id': 999}],
            })
        result = run_cli(['prefill', '123'], FakeNet(routes))
        self.assertEqual(result.code, 0, result.err)
        return result.out

    def test_collision_names_model_detail(self) -> None:
        self.assertIn('model-detail 123', self._prefill(colliding_model=True))

    def test_no_collision_omits_model_detail(self) -> None:
        self.assertNotIn('model-detail', self._prefill(colliding_model=False))


if __name__ == '__main__':
    unittest.main()
