from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import PNG, FakeNet, envelope, run_cli  # noqa: E402
import api  # noqa: E402
import catalog  # noqa: E402
import common  # noqa: E402
import paths  # noqa: E402
import search  # noqa: E402


def _oss_upload_routes(public_url: str) -> list:
    return [
        (
            lambda m, u: m == 'GET' and '/upload/token' in u,
            (200, envelope({
                'file': {
                    'object_key': 'inputs/test.bin',
                    'access_key_id': 'ak',
                    'access_key_secret': 'sk',
                    'security_token': 'sts',
                },
                'storage': {'bucket': 'bk', 'endpoint': 'oss.test'},
            })),
        ),
        (lambda m, u: m == 'PUT' and 'oss.test' in u, (200, b'')),
        (lambda m, u: m == 'POST' and '/input_resource/commit' in u, (200, envelope({'url': public_url}))),
    ]


class MediaInputValueTest(unittest.TestCase):
    def test_small_image_uses_base64(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'tiny.png'
            path.write_bytes(PNG)
            net = FakeNet()
            with mock.patch('urllib.request.urlopen', net):
                value = api.media_input_value('sk-test', str(path), mode='auto', kind='image')
            self.assertTrue(value.startswith('data:image/png;base64,'))
            self.assertEqual(net.requests, [])

    def test_large_image_falls_back_to_oss(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'large.png'
            path.write_bytes(PNG)
            net = FakeNet(_oss_upload_routes('https://storage.bizyair.ai/a.png'))
            with mock.patch('urllib.request.urlopen', net), mock.patch.object(api, 'BASE64_IMAGE_MAX_BYTES', 1):
                value = api.media_input_value('sk-test', str(path), mode='auto', kind='image')
            self.assertEqual(value, 'https://storage.bizyair.ai/a.png')
            self.assertTrue(any(m == 'PUT' and 'oss.test' in u for m, u, _ in net.requests))

    def test_audio_always_uploads_to_oss(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'clip.mp3'
            path.write_bytes(b'ID3')
            net = FakeNet(_oss_upload_routes('https://storage.bizyair.ai/a.mp3'))
            with mock.patch('urllib.request.urlopen', net):
                value = api.media_input_value('sk-test', str(path), mode='auto', kind='audio')
            self.assertEqual(value, 'https://storage.bizyair.ai/a.mp3')
            self.assertTrue(any(m == 'PUT' and 'oss.test' in u for m, u, _ in net.requests))


class CatalogMarkdownTest(unittest.TestCase):
    def test_modelzoo_grouped_and_escaped(self) -> None:
        text = catalog.modelzoo_markdown([
            {'endpoint': 'a/b', 'display_name': 'A | B', 'category': 'Text to Image', 'min_credits': 1},
        ], 1)
        self.assertIn('## Text to Image', text)
        self.assertIn('`a/b`', text)
        self.assertIn('A \\| B', text)

    def test_apps_pick_public_version(self) -> None:
        text = catalog.apps_markdown([
            {'name': 'Demo', 'versions': [
                {'id': 1, 'public': False, 'version': 'v0'},
                {'id': 2, 'public': True, 'available': True, 'base_model': 'FLUX', 'version': 'v1.0'},
            ]},
        ], 1)
        self.assertIn('`2`', text)
        self.assertIn('FLUX', text)


class CompactSearchTest(unittest.TestCase):
    def test_table_has_core_fields(self) -> None:
        text = search.compact_candidates_markdown([
            {'name': 'App|One', 'type': 'Application', 'base_model': 'Qwen-Image',
             'id': 2, 'bizy_model_id': 1, 'version_id': 2},
        ], keyword='qwen')
        self.assertIn('| App\\|One | Application | Qwen-Image | 2 | 1 | 2 |', text)


class LangAndHostTest(unittest.TestCase):
    def test_default_lang_is_en_and_env_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing_cfg = Path(tmp) / 'config.json'
            with mock.patch.object(paths, 'resolve_config_path_for_read', return_value=missing_cfg), \
                    mock.patch.dict(os.environ, {}, clear=True):
                self.assertEqual(common.request_lang(), 'en')
            with mock.patch.object(paths, 'resolve_config_path_for_read', return_value=missing_cfg), \
                    mock.patch.dict(os.environ, {'BIZYAIR_LANG': 'zh'}, clear=True):
                self.assertEqual(common.request_lang(), 'zh')

    def test_host_override_applies_only_to_matching_host(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing_cfg = Path(tmp) / 'config.json'
            with mock.patch.object(paths, 'resolve_config_path_for_read', return_value=missing_cfg), \
                    mock.patch.dict(os.environ, {'BIZYAIR_META_HOST': 'https://meta.example.test'}, clear=True):
                self.assertEqual(
                    common.apply_host_override('https://meta.bizyair.ai/v1/user/info'),
                    'https://meta.example.test/v1/user/info',
                )
                self.assertEqual(
                    common.apply_host_override('https://api.bizyair.ai/v1/wallet'),
                    'https://api.bizyair.ai/v1/wallet',
                )


class TaskCommandsTest(unittest.TestCase):
    def test_status_markdown(self) -> None:
        net = FakeNet([(lambda _m, u: '/v1/webapp/task/openapi/abc' in u, (200, envelope({'status': 'Running'})))])
        result = run_cli(['status', 'abc', '--reply-format', 'markdown'], net)
        self.assertEqual(result.code, 0, result.err)
        self.assertIn('Running', result.out)

    def test_outputs_counts(self) -> None:
        net = FakeNet([(
            lambda _m, u: u.endswith('/v1/webapp/task/openapi/abc/outputs'),
            (200, envelope({'outputs': [{'object_url': 'https://storage.bizyair.ai/a.png', 'output_ext': '.png'}]})),
        )])
        result = run_cli(['outputs', 'abc', '--reply-format', 'markdown'], net)
        self.assertEqual(result.code, 0, result.err)
        self.assertIn('Task `abc` outputs: 1', result.out)
        self.assertIn('![output](https://storage.bizyair.ai/a.png)', result.out)


if __name__ == '__main__':
    unittest.main()
