from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import PNG, FakeNet, envelope, outputs_routes, run_cli  # noqa: E402


class HttpContractTest(unittest.TestCase):
    def test_download_file_sends_skill_user_agent(self) -> None:
        net = FakeNet(outputs_routes({'req-1': [('a.png', PNG)]}))
        with tempfile.TemporaryDirectory() as tmp:
            result = run_cli(['outputs', 'req-1', '-o', tmp], net)
        self.assertEqual(result.code, 0, result.err)
        download_idx = next(i for i, (_m, u, _b) in enumerate(net.requests) if u.endswith('/a.png'))
        self.assertEqual(net.header(download_idx, 'User-agent'), 'BizyAir-Skill/1.0')

    def test_model_types_are_repeated_query_keys(self) -> None:
        net = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/community': envelope({'list': [], 'total': 0})})
        result = run_cli(['models', '--type', 'Application,Workflow'], net)
        self.assertEqual(result.code, 0, result.err)
        url = net.urls()[0]
        self.assertIn('model_types=Application&model_types=Workflow', url)
        self.assertNotIn(',', url.split('?', 1)[1])


if __name__ == '__main__':
    unittest.main()
