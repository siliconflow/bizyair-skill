from __future__ import annotations

import json
import sys
import tempfile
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

    def test_out_flag_saves_file_without_explicit_save(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/bizy_models/community': envelope({'list': [], 'total': 0}),
            'https://meta.bizyair.ai/v1/modelzoo/list': envelope({'list': [], 'total': 0}),
        }
        with tempfile.TemporaryDirectory() as tmp:
            apps_out = Path(tmp) / 'apps.md'
            res_apps = run_cli(['app-md', '--out', str(apps_out)], FakeNet(routes))
            self.assertEqual(res_apps.code, 0, res_apps.err)
            self.assertTrue(apps_out.is_file())
            self.assertIn('# BizyAir community AI apps', apps_out.read_text(encoding='utf-8'))
            self.assertEqual(json.loads(res_apps.out.strip().splitlines()[-1])['saved_to'], str(apps_out.resolve()))

            mz_out = Path(tmp) / 'models.md'
            res_mz = run_cli(['modelzoo-md', '--out', str(mz_out)], FakeNet(routes))
            self.assertEqual(res_mz.code, 0, res_mz.err)
            self.assertTrue(mz_out.is_file())
            self.assertIn('# BizyAir ModelZoo catalog', mz_out.read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
