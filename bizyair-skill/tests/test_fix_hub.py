from __future__ import annotations

import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, run_cli  # noqa: E402


class OfficialNoteTest(unittest.TestCase):
    def _run_models(self, *argv: str) -> str:
        routes = {
            'https://meta.bizyair.ai/v1/bizy_models/official': envelope({'list': [], 'total': 7}),
            'https://meta.bizyair.ai/v1/bizy_models/community': envelope({'list': [], 'total': 7}),
        }
        result = run_cli(['models', *argv], FakeNet(routes))
        self.assertEqual(result.code, 0, result.err)
        return result.out

    def test_official_prints_note_with_total(self) -> None:
        out = self._run_models('--source', 'official')
        self.assertIn('small official list', out)
        self.assertIn('7 models in total', out)

    def test_community_has_no_note(self) -> None:
        self.assertNotIn('small official list', self._run_models())


class AppLinkTest(unittest.TestCase):
    def test_hint_points_to_info(self) -> None:
        net = FakeNet()
        result = run_cli(['model-detail', 'https://www.bizyair.ai/community/app/37774'], net)
        self.assertEqual(result.code, 2)
        self.assertIn('info', result.err)
        self.assertEqual(net.requests, [])


if __name__ == '__main__':
    unittest.main()
