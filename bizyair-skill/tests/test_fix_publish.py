from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, run_cli  # noqa: E402


def _publish_argv(tmp: str, *extra: str) -> list[str]:
    model = Path(tmp) / 'm.safetensors'
    model.write_bytes(b'x' * 16)
    return ['model-publish', '-n', 'my-model', '-t', 'LoRA', '-p', str(model), '-b', 'FLUX.1 D', *extra]


class UploadFailureHintTest(unittest.TestCase):
    def test_failure_prints_resume_hint(self) -> None:
        routes = [
            (lambda _m, u: '/v1/dict' in u, (200, envelope({'base_models': ['FLUX.1 D']}))),
            (lambda _m, u: '/bizy_models/exists' in u, (404, {'message': 'not found'})),
            (lambda _m, u: '/v1/files/' in u, (500, {'message': 'upload token boom'})),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            result = run_cli(_publish_argv(tmp, '--confirm-publish'), FakeNet(routes))
        self.assertEqual(result.code, 1)
        text = result.out + result.err
        for flag in ('--confirm-publish', '--restart-upload', '--upload-concurrency'):
            self.assertIn(flag, text)


class DuplicateNameAdviceTest(unittest.TestCase):
    def test_says_pick_other_name_or_delete(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/dict': envelope({'base_models': ['FLUX.1 D']}),
            'https://meta.bizyair.ai/v1/bizy_models/exists': envelope({'exists': True}),
        }
        with tempfile.TemporaryDirectory() as tmp:
            result = run_cli(_publish_argv(tmp, '--confirm-publish'), FakeNet(routes))
        self.assertEqual(result.code, 1)
        self.assertIn('--name', result.err)
        self.assertIn('delete', result.err)


if __name__ == '__main__':
    unittest.main()
