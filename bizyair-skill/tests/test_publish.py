from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, PNG, run_cli  # noqa: E402
import api  # noqa: E402
import cover  # noqa: E402

# Known checksum vector observed from official bizyair-cli --verbose
P4_BYTES = bytes((i * 13) % 253 for i in range(4096))
P4_SIGN = 'b1feb9d67a33a90c316061c0a469b790ff113fc908f667fc8b4e17c38ba8ace6'
P4_MD5_B64 = '/x6yyWxySYslabTKdblWjQ=='


class SignatureTest(unittest.TestCase):
    def test_matches_official_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'p4.safetensors'
            path.write_bytes(P4_BYTES)
            result = api.model_file_signature(str(path))
        self.assertEqual(result['sign'], P4_SIGN)
        self.assertEqual(result['md5_b64'], P4_MD5_B64)
        self.assertEqual(result['size'], len(P4_BYTES))

    def test_crc64_known_vector(self) -> None:
        self.assertEqual(api.crc64_ecma(b'123456789'), 0x995DC9BBDF1939FA)


class ValidationTest(unittest.TestCase):
    def _file(self, tmp: str, name: str = 'a.safetensors', data: bytes = b'1234') -> str:
        path = Path(tmp) / name
        path.write_bytes(data)
        return str(path)

    def _cover(self, tmp: str, name: str = 'cover.png') -> str:
        path = Path(tmp) / name
        path.write_bytes(PNG)
        return str(path)

    def test_bad_type_exits_2(self) -> None:
        net = FakeNet()
        with tempfile.TemporaryDirectory() as tmp:
            result = run_cli(['model-publish', '-n', 'x', '-t', 'Nope', '-p', self._file(tmp), '-b', 'FLUX.1 D', '-cover', self._cover(tmp)], net)
        self.assertEqual(result.code, 2)
        self.assertEqual(net.requests, [])

    def test_missing_cover_uses_auto(self) -> None:
        net = FakeNet()
        with tempfile.TemporaryDirectory() as tmp:
            result = run_cli(['model-publish', '-n', 'x', '-t', 'LoRA', '-p', self._file(tmp), '-b', 'FLUX.1 D'], net)
        self.assertEqual(result.code, 3, result.err)
        self.assertEqual(net.requests, [])
        payload = json.loads(result.out)
        self.assertEqual(payload['request_body']['versions'][0]['cover'], '(placeholder cover auto-generated)')

    def test_bad_extension_exits_2(self) -> None:
        net = FakeNet()
        with tempfile.TemporaryDirectory() as tmp:
            result = run_cli(['model-publish', '-n', 'x', '-t', 'LoRA', '-p', self._file(tmp, 'a.exe'), '-b', 'FLUX.1 D', '-cover', self._cover(tmp)], net)
        self.assertEqual(result.code, 2)
        self.assertEqual(net.requests, [])

    def test_misaligned_versions_exits_2(self) -> None:
        net = FakeNet()
        with tempfile.TemporaryDirectory() as tmp:
            result = run_cli([
                'model-publish', '-n', 'x', '-t', 'LoRA',
                '-p', self._file(tmp, 'a.safetensors'), '-p', self._file(tmp, 'b.safetensors'),
                '-p', self._file(tmp, 'c.safetensors'),
                '-b', 'FLUX.1 D', '-v', 'v1.0', '-v', 'v2.0', '-cover', self._cover(tmp),
            ], net)
        self.assertEqual(result.code, 2)
        self.assertEqual(net.requests, [])

    def test_gate_returns_3_with_repeated_flags_aligned_and_no_network(self) -> None:
        net = FakeNet()
        with tempfile.TemporaryDirectory() as tmp:
            a = self._file(tmp, 'a.safetensors')
            b = self._file(tmp, 'b.safetensors')
            cov = self._cover(tmp, 'c.jpg')
            result = run_cli([
                'model-publish', '-n', 'm', '-t', 'LoRA',
                '-p', a, '-p', b,
                '-b', 'FLUX.1 D', '-cover', cov,
                '-i', 'one', '-i', 'two', '--public',
            ], net)
            self.assertEqual(result.code, 3, result.err)
            self.assertEqual(net.requests, [])
            versions = json.loads(result.out)['request_body']['versions']
            self.assertEqual([item['file'] for item in versions], [str(Path(a).resolve()), str(Path(b).resolve())])
            self.assertEqual([item['base_model'] for item in versions], ['FLUX.1 D', 'FLUX.1 D'])
            self.assertEqual([item['cover'] for item in versions], [str(Path(cov).resolve()), str(Path(cov).resolve())])
            self.assertEqual([item['intro_chars'] for item in versions], [3, 3])
            self.assertTrue(all(item['public'] for item in versions))


class AutoCoverTest(unittest.TestCase):
    def test_renders_valid_png(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = cover.render_cover(Path(tmp) / 'c.png', name='My Anime LoRA v2', model_type='LoRA', base_model='FLUX.1 D')
            data = path.read_bytes()
        self.assertTrue(data.startswith(b'\x89PNG\r\n\x1a\n'))
        width, height = int.from_bytes(data[16:20], 'big'), int.from_bytes(data[20:24], 'big')
        self.assertEqual((width, height), (1024, 1024))
        self.assertLess(len(data), 400_000)

    def test_deterministic_per_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            a = cover.render_cover(Path(tmp) / 'a.png', name='same', model_type='LoRA')
            b = cover.render_cover(Path(tmp) / 'b.png', name='same', model_type='LoRA')
            c = cover.render_cover(Path(tmp) / 'c.png', name='other', model_type='LoRA')
            self.assertEqual(a.read_bytes(), b.read_bytes())
            self.assertNotEqual(a.read_bytes(), c.read_bytes())


if __name__ == '__main__':
    unittest.main()
