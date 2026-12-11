from __future__ import annotations

import sys
import unittest
import urllib.parse
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, run_cli  # noqa: E402


class OfficialSourceTest(unittest.TestCase):
    def test_official_uses_official_endpoint_without_mode_param(self) -> None:
        net = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/official': envelope({'list': [], 'total': 0})})
        result = run_cli(['models', '--source', 'official', '--keyword', 'flux', '--limit', '5'], net)
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(len(net.requests), 1)
        parsed = urllib.parse.urlparse(net.urls()[0])
        self.assertTrue(parsed.path.endswith('/v1/bizy_models/official'))
        self.assertNotIn('mode', urllib.parse.parse_qs(parsed.query))


class BrowseSortTest(unittest.TestCase):
    def test_browse_passes_explicit_sort(self) -> None:
        net = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/community': envelope({'list': [], 'total': 0})})
        result = run_cli(['browse', '--modality', 'Application', '--sort', 'Most Used'], net)
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(net.query_values('sort'), ['Most Used'])


if __name__ == '__main__':
    unittest.main()
