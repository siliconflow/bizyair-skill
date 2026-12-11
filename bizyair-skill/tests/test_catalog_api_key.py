from __future__ import annotations

import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, run_cli  # noqa: E402


class CatalogApiKeyTest(unittest.TestCase):
    def test_modelzoo_md_sends_separate_api_key(self) -> None:
        net = FakeNet({'https://meta.bizyair.ai/v1/modelzoo/list': envelope({'list': [], 'total': 0})})
        result = run_cli(['modelzoo-md', '--api-key', 'sk-custom'], net, env={'BIZYAIR_API_KEY': None})
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(net.header(0, 'Authorization'), 'Bearer sk-custom')

    def test_app_md_honors_equals_api_key_without_env(self) -> None:
        net_missing = FakeNet()
        missing = run_cli(['app-md'], net_missing, env={'BIZYAIR_API_KEY': None})
        self.assertEqual(missing.code, 1)
        self.assertIn('NO_API_KEY', missing.out)
        self.assertEqual(net_missing.requests, [])

        net = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/community': envelope({'list': [], 'total': 0})})
        result = run_cli(['app-md', '--api-key=sk-custom'], net, env={'BIZYAIR_API_KEY': None})
        self.assertEqual(result.code, 0, result.err)
        self.assertIn('# BizyAir community AI apps', result.out)


if __name__ == '__main__':
    unittest.main()
