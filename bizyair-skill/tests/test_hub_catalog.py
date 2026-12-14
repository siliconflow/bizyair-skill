from __future__ import annotations

import json
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, run_cli  # noqa: E402


class ModelHubTest(unittest.TestCase):
    def test_known_types_and_unified_type_matching(self) -> None:
        net_types = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/community': envelope({'list': [], 'total': 0})})
        res_types = run_cli(['model-types', '--reply-format', 'json'], net_types)
        self.assertEqual(res_types.code, 0, res_types.err)
        known = json.loads(res_types.out)['known_types']
        for wrong in ('ControlNet', 'CLIP Vision', 'Embedding'):
            self.assertNotIn(wrong, known)
        for right in ('Controlnet', 'Detection'):
            self.assertIn(right, known)

        net_browse = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/community': envelope({'list': [], 'total': 0})})
        res_browse = run_cli(['browse', '--modality', 'controlnet'], net_browse)
        self.assertEqual(res_browse.code, 0, res_browse.err)
        self.assertEqual(net_browse.query_values('model_types'), ['Controlnet'])

        net_alias = FakeNet()
        res_alias = run_cli(['browse', '--modality', 'image'], net_alias)
        self.assertEqual(res_alias.code, 2)
        self.assertEqual(net_alias.requests, [])

        net_models = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/community': envelope({'list': [], 'total': 0})})
        res_models = run_cli(['models', '--type', 'lora,vae'], net_models)
        self.assertEqual(res_models.code, 0, res_models.err)
        self.assertEqual(net_models.query_values('model_types'), ['LoRA', 'VAE'])

    def test_repeated_filter_flags_and_sorts(self) -> None:
        net_type = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/community': envelope({'list': [], 'total': 0})})
        res_type = run_cli(['models', '--type', 'LoRA', '--type', 'VAE'], net_type)
        self.assertEqual(res_type.code, 0, res_type.err)
        self.assertEqual(set(net_type.query_values('model_types')), {'LoRA', 'VAE'})

        net_base = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/community': envelope({'list': [], 'total': 0})})
        res_base = run_cli(['models', '--base-model', 'FLUX.1 D', '--base-model', 'SDXL'], net_base)
        self.assertEqual(res_base.code, 0, res_base.err)
        self.assertEqual(set(net_base.query_values('base_models')), {'FLUX.1 D', 'SDXL'})

        for flag in ('Most Liked', 'liked'):
            net_sort = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/community': envelope({'list': [], 'total': 0})})
            res_sort = run_cli(['models', '--sort', flag], net_sort)
            self.assertEqual(res_sort.code, 0, res_sort.err)
            self.assertEqual(net_sort.query_values('sort'), ['Most Liked'])

        net_bad = FakeNet()
        res_bad = run_cli(['models', '--sort', 'Trending'], net_bad)
        self.assertEqual(res_bad.code, 2)
        self.assertEqual(net_bad.requests, [])

        net_bsort = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/community': envelope({'list': [], 'total': 0})})
        res_bsort = run_cli(['browse', '--modality', 'Application', '--sort', 'Most Used'], net_bsort)
        self.assertEqual(res_bsort.code, 0, res_bsort.err)
        self.assertEqual(net_bsort.query_values('sort'), ['Most Used'])

    def test_official_source_endpoint_and_missing_version_page_url(self) -> None:
        net_off = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/official': envelope({
            'list': [{'id': 123, 'name': 'Unpublished App', 'type': 'Application', 'versions': []}],
            'total': 1,
        })})
        res_off = run_cli(['models', '--source', 'official', '--keyword', 'flux', '--limit', '5', '--reply-format', 'json'], net_off)
        self.assertEqual(res_off.code, 0, res_off.err)
        self.assertEqual(len(net_off.requests), 1)
        parsed = urllib.parse.urlparse(net_off.urls()[0])
        self.assertTrue(parsed.path.endswith('/v1/bizy_models/official'))
        self.assertNotIn('mode', urllib.parse.parse_qs(parsed.query))
        self.assertIsNone(json.loads(res_off.out)['results'][0]['page_url'])

    def test_publish_and_repost_reject_unlisted_and_unpublishable_types(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            model = Path(tmp) / 'm.safetensors'
            model.write_bytes(b'x' * 16)
            for kind in ('Embedding', 'Workflow', 'Application'):
                with self.subTest(kind=kind):
                    net_repost = FakeNet()
                    res_repost = run_cli(['model-repost', '--source-url', 'https://civitai.com/models/1', '-t', kind], net_repost)
                    self.assertEqual(res_repost.code, 2)
                    self.assertEqual(net_repost.requests, [])

                    net_pub = FakeNet()
                    res_pub = run_cli(['model-publish', '--name', 'x', '-t', kind, '-p', str(model), '-b', 'FLUX.1 D'], net_pub)
                    self.assertEqual(res_pub.code, 2)
                    self.assertEqual(net_pub.requests, [])


class CatalogExportTest(unittest.TestCase):
    def test_api_key_flags_and_missing_key_refusal(self) -> None:
        net_mz = FakeNet({'https://meta.bizyair.ai/v1/modelzoo/list': envelope({'list': [], 'total': 0})})
        res_mz = run_cli(['modelzoo-md', '--api-key', 'sk-custom'], net_mz, env={'BIZYAIR_API_KEY': None})
        self.assertEqual(res_mz.code, 0, res_mz.err)
        self.assertEqual(net_mz.header(0, 'Authorization'), 'Bearer sk-custom')

        net_missing = FakeNet()
        missing = run_cli(['app-md'], net_missing, env={'BIZYAIR_API_KEY': None})
        self.assertEqual(missing.code, 1)
        self.assertIn('NO_API_KEY', missing.out)
        self.assertEqual(net_missing.requests, [])

        net_app = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/community': envelope({
            'list': [{'id': 10, 'name': 'Demo', 'versions': [{'id': 2, 'public': True, 'available': True}]}],
            'total': 1,
        })})
        res_app = run_cli(['app-md', '--api-key=sk-custom'], net_app, env={'BIZYAIR_API_KEY': None})
        self.assertEqual(res_app.code, 0, res_app.err)
        self.assertIn('Demo', res_app.out)

    def test_out_flag_saves_catalog_without_explicit_save(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/bizy_models/community': envelope({
                'list': [{'id': 10, 'name': 'Saved App', 'versions': [{'id': 2, 'public': True, 'available': True}]}],
                'total': 1,
            }),
            'https://meta.bizyair.ai/v1/modelzoo/list': envelope({
                'list': [{'endpoint': 'demo/saved', 'display_name': 'Saved Model', 'category': 'Text to Image', 'min_credits': 1}],
                'total': 1,
            }),
        }
        with tempfile.TemporaryDirectory() as tmp:
            apps_out = Path(tmp) / 'apps.md'
            res_apps = run_cli(['app-md', '--out', str(apps_out)], FakeNet(routes))
            self.assertEqual(res_apps.code, 0, res_apps.err)
            self.assertTrue(apps_out.is_file())
            self.assertIn('Saved App', apps_out.read_text(encoding='utf-8'))
            self.assertEqual(json.loads(res_apps.out.strip().splitlines()[-1])['saved_to'], str(apps_out.resolve()))

            mz_out = Path(tmp) / 'models.md'
            res_mz = run_cli(['modelzoo-md', '--out', str(mz_out)], FakeNet(routes))
            self.assertEqual(res_mz.code, 0, res_mz.err)
            self.assertTrue(mz_out.is_file())
            self.assertIn('demo/saved', mz_out.read_text(encoding='utf-8'))

    def test_modelzoo_md_groups_escapes_keeps_zero_price_and_marks_truncation(self) -> None:
        def _page(_m: str, url: str, _body):
            page = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get('current', ['1'])[0]
            rows = [{'endpoint': 'a/b', 'display_name': 'A | B', 'category': 'Text to Image', 'min_credits': 0}] if page == '1' else []
            return 200, envelope({'list': rows, 'total': 100})

        routes = [(lambda _m, u: '/v1/modelzoo/list' in u, _page)]
        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / 'm.md'
            res = run_cli(['modelzoo-md', '--out', str(out_file)], FakeNet(routes))
            self.assertEqual(res.code, 0, res.err)
            text = out_file.read_text(encoding='utf-8')
            self.assertIn('## Text to Image', text)
            self.assertIn('`a/b`', text)
            self.assertIn('A \\| B', text)
            self.assertIn('$0.000', text)
            meta = json.loads(res.out.strip().splitlines()[-1])
            self.assertTrue(meta['truncated'])

    def test_app_md_picks_public_version_and_excludes_private(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/bizy_models/community': envelope({
                'list': [{
                    'id': 50,
                    'name': 'Demo',
                    'versions': [
                        {'id': 1, 'public': False, 'version': 'v0', 'base_model': 'PRIVATE_BM'},
                        {'id': 2, 'public': True, 'available': True, 'base_model': 'FLUX', 'version': 'v1.0'},
                    ],
                }],
                'total': 1,
            }),
        }
        res = run_cli(['app-md'], FakeNet(routes))
        self.assertEqual(res.code, 0, res.err)
        self.assertIn('`2`', res.out)
        self.assertIn('FLUX', res.out)
        self.assertNotIn('PRIVATE_BM', res.out)
        self.assertNotIn('`1`', res.out)


if __name__ == '__main__':
    unittest.main()
