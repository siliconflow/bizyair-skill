from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, outputs_routes, run_cli  # noqa: E402


class TaskOutputDirTest(unittest.TestCase):
    def test_outputs_nests_files_under_request_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'missing'
            result = run_cli(['outputs', 'req-a', '-o', str(target)], FakeNet(outputs_routes({'req-a': [('a1.png', b'A1')]})))
            self.assertEqual(result.code, 0, result.err)
            self.assertEqual((target / 'req-a' / 'result.png').read_bytes(), b'A1')

    def test_outputs_with_extension_is_a_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'one.png'
            result = run_cli(['outputs', 'req-a', '-o', str(target)], FakeNet(outputs_routes({'req-a': [('a1.png', b'A1')]})))
            self.assertEqual(result.code, 0, result.err)
            self.assertEqual(target.read_bytes(), b'A1')

    def test_modelzoo_status_saves_into_missing_dir_with_manifest(self) -> None:
        routes = [
            (lambda _m, u: u.endswith('/tasks/openapi/req-z'), (200, {'data': {'status': 'Success', 'outputs': {'images': ['https://f.test/a.png']}}})),
            (lambda _m, u: u == 'https://f.test/a.png', (200, b'IMG')),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'zoo'
            result = run_cli(['modelzoo-status', 'req-z', '-o', str(target)], FakeNet(routes))
            self.assertEqual(result.code, 0, result.err)
            root = (target / 'req-z').resolve()
            manifest_path = root / 'run.json'
            self.assertTrue(manifest_path.is_file())
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            self.assertTrue(manifest['saved_files'][0].startswith(str(root)))
            self.assertEqual(Path(manifest['saved_files'][0]).read_bytes(), b'IMG')


if __name__ == '__main__':
    unittest.main()
