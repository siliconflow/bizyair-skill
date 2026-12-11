from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, run_cli  # noqa: E402


class B31DryRunNameCheckTest(unittest.TestCase):
    def test_failed_lookup_is_not_reported_as_false(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/dict': envelope({'base_models': ['FLUX.1 D']}),
            'https://meta.bizyair.ai/v1/bizy_models/exists': (500, {'message': 'boom'}),
        }
        with tempfile.TemporaryDirectory() as tmp:
            model = Path(tmp) / 'm.safetensors'
            model.write_bytes(b'x' * 16)
            result = run_cli(
                ['model-publish', '-n', 'my-model', '-t', 'LoRA', '-p', str(model), '-b', 'FLUX.1 D', '--dry-run'],
                FakeNet(routes),
            )
        self.assertEqual(result.code, 1)
        self.assertEqual(result.out, '')
        self.assertIn('REMOTE_REQUEST_FAILED', result.err)


if __name__ == '__main__':
    unittest.main()
