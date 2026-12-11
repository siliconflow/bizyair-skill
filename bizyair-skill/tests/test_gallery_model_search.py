from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, run_cli  # noqa: E402
import api  # noqa: E402
import gallery  # noqa: E402

SAMPLE_DETAIL = {
    'id': 478,
    'name': 'Blonde Maid Portrait',
    'resources_used': {
        'webapp': {
            'id': 58000, 'bizy_model_version_id': 58001, 'ref_bizy_model_id': 57000,
            'name': 'Qwen Image 2.1 Turbo Text-to-Image Workflow',
            'base_model': 'Qwen-Image', 'type': 'Application',
        },
        'models': [
            {'id': 57400, 'bizy_model_version_id': 57401, 'name': 'Qwen-Image 2.1',
             'base_model': 'Qwen-Image', 'type': 'PLAYGROUND'},
            {'id': 43059, 'name': 'FLUX2 VAE', 'base_model': 'FLUX.2 D', 'type': 'VAE'},
        ],
    },
}


class ResourceExtractTest(unittest.TestCase):
    def test_extracts_webapp_and_models(self) -> None:
        resources = gallery.extract_related_resources(SAMPLE_DETAIL)
        self.assertEqual(resources['webapp']['name'], 'Qwen Image 2.1 Turbo Text-to-Image Workflow')
        self.assertEqual(len(resources['models']), 2)
        self.assertEqual(resources['models'][0]['type'], 'PLAYGROUND')

    def test_missing_resources_is_empty(self) -> None:
        resources = gallery.extract_related_resources({'id': 1, 'name': 'x'})
        self.assertIsNone(resources['webapp'])
        self.assertEqual(resources['models'], [])

    def test_resource_labels(self) -> None:
        labels = gallery.resource_labels(gallery.extract_related_resources(SAMPLE_DETAIL))
        self.assertTrue(any('Qwen Image 2.1 Turbo' in label for label in labels))
        self.assertTrue(any('PLAYGROUND' in label for label in labels))


class MatchTest(unittest.TestCase):
    def setUp(self) -> None:
        self.resources = gallery.extract_related_resources(SAMPLE_DETAIL)

    def test_matches_exact_model_name(self) -> None:
        for query in ('qwen image 2.1', 'qwenimage2.1', 'Qwen-Image 2.1'):
            self.assertIsNotNone(gallery.match_resource(self.resources, query), query)

    def test_does_not_match_prefix_of_app_name(self) -> None:
        resources = {'webapp': {'id': 1, 'bizy_model_version_id': 2,
                                'name': 'Qwen Image 2.1 Turbo Text-to-Image Workflow'}, 'models': []}
        self.assertIsNone(gallery.match_resource(resources, 'Qwen Image 2.1'))
        self.assertIsNotNone(gallery.match_resource(resources, 'Qwen Image 2.1 Turbo Text-to-Image Workflow'))

    def test_matches_exact_ids(self) -> None:
        for query in ('58000', '58001', '57000', '57400', '57401'):
            self.assertIsNotNone(gallery.match_resource(self.resources, query), query)

    def test_does_not_match_base_model(self) -> None:
        self.assertIsNone(gallery.match_resource(self.resources, 'qwen-image'))

    def test_non_match(self) -> None:
        self.assertIsNone(gallery.match_resource(self.resources, 'flux3'))
        self.assertIsNone(gallery.match_resource(self.resources, ''))


class GalleryModelSearchCliTest(unittest.TestCase):
    def _routes(self) -> dict:
        def community(_method: str, _url: str, body):
            page = int((body or {}).get('current') or 1)
            items = [{'id': 478, 'name': 'Blonde Maid Portrait'}] if page == 1 else []
            return envelope({'list': items, 'total': 1})

        return {
            'https://meta.bizyair.ai/v1/creations/community': community,
            'https://meta.bizyair.ai/v1/creations/478/detail': envelope(SAMPLE_DETAIL),
        }

    def test_model_and_generated_by_flags_match_work(self) -> None:
        for flag in ('--model', '--generated-by'):
            with self.subTest(flag=flag):
                result = run_cli(['gallery', flag, 'qwen image 2.1', '--limit', '5', '--reply-format', 'json'], FakeNet(self._routes()))
                self.assertEqual(result.code, 0, result.err)
                payload = json.loads(result.out)
                self.assertEqual(payload['count'], 1)
                self.assertEqual(payload['results'][0]['id'], 478)
                self.assertEqual(payload['results'][0]['matched_resource'], 'Qwen-Image 2.1')

    def test_max_scan_and_refresh_control_detail_requests(self) -> None:
        with tempfile.TemporaryDirectory() as cache_dir:
            first_net = FakeNet(self._routes())
            first = run_cli(['gallery', '--model', 'qwen image 2.1', '--max-scan', '1', '--reply-format', 'json'],
                            first_net, env={'BIZYAIR_CACHE_DIR': cache_dir})
            self.assertEqual(first.code, 0, first.err)
            self.assertTrue(any('/creations/478/detail' in u for u in first_net.urls()))

            cached_net = FakeNet(self._routes())
            cached = run_cli(['gallery', '--model', 'qwen image 2.1', '--max-scan', '1', '--reply-format', 'json'],
                             cached_net, env={'BIZYAIR_CACHE_DIR': cache_dir})
            self.assertEqual(cached.code, 0, cached.err)
            self.assertFalse(any('/creations/478/detail' in u for u in cached_net.urls()))

            refreshed_net = FakeNet(self._routes())
            refreshed = run_cli(['gallery', '--model', 'qwen image 2.1', '--max-scan', '1', '--refresh', '--reply-format', 'json'],
                                refreshed_net, env={'BIZYAIR_CACHE_DIR': cache_dir})
            self.assertEqual(refreshed.code, 0, refreshed.err)
            self.assertTrue(any('/creations/478/detail' in u for u in refreshed_net.urls()))

    def test_max_scan_above_cap_exits_two(self) -> None:
        net = FakeNet()
        result = run_cli(['gallery', '--model', 'qwen', '--max-scan', '999'], net)
        self.assertEqual(result.code, 2)
        self.assertEqual(net.requests, [])

    def test_base_model_matches_family_across_base_model_and_name(self) -> None:
        result = run_cli(['gallery-search', '--base-model', 'Flux', '--max-scan', '1', '--reply-format', 'json'], FakeNet(self._routes()))
        self.assertEqual(result.code, 0, result.err)
        payload = json.loads(result.out)
        self.assertEqual(payload['count'], 1)
        self.assertEqual(payload['results'][0]['id'], 478)
        self.assertEqual(payload['results'][0]['matched_resource'], 'FLUX.2 D')

    def test_model_zero_match_hints_base_model_when_family_matches(self) -> None:
        result = run_cli(['gallery-search', '--model', 'Flux', '--max-scan', '1'], FakeNet(self._routes()))
        self.assertEqual(result.code, 0, result.err)
        self.assertIn('--base-model "Flux"', result.out)

    def test_model_and_base_model_together_exits_two(self) -> None:
        net = FakeNet()
        result = run_cli(['gallery-search', '--model', 'a', '--base-model', 'b'], net)
        self.assertEqual(result.code, 2)
        self.assertEqual(net.requests, [])


class CacheTest(unittest.TestCase):
    def test_roundtrip_and_ttl(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {'BIZYAIR_CACHE_DIR': tmp}):
                now = time.time()
                cache = {
                    '478': {'resources_used': SAMPLE_DETAIL['resources_used'], 'cached_at': now,
                            'work': {'id': 478, 'name': 'Blonde Maid Portrait'}},
                    '479': {'resources_used': {}, 'cached_at': now - gallery.RESOURCE_CACHE_TTL_SECONDS - 10},
                }
                gallery.save_resource_cache(cache)
                loaded = gallery.load_resource_cache()
                self.assertIn('478', loaded)
                self.assertNotIn('479', loaded)
                self.assertEqual(loaded['478']['resources_used']['models'][0]['name'], 'Qwen-Image 2.1')
                self.assertEqual(loaded['478']['work']['name'], 'Blonde Maid Portrait')
                raw = json.loads(Path(tmp, 'creation_resources.json').read_text(encoding='utf-8'))
                self.assertIn('478', raw)


class AppWorksTest(unittest.TestCase):
    def setUp(self) -> None:
        api.find_remote_model_by_id.cache_clear()

    def test_page_dict(self) -> None:
        page = gallery.app_works_page({'ok': True, 'status': 200, 'data': {
            'code': 20000, 'data': {'total': 25, 'list': [{'id': 1, 'name': 'w'}]}}})
        self.assertEqual(page['total'], 25)
        self.assertEqual(page['list'][0]['name'], 'w')

    def test_page_array(self) -> None:
        page = gallery.app_works_page({'ok': True, 'status': 200, 'data': {
            'code': 20000, 'data': [{'id': 1, 'name': 'w'}, {'id': 2, 'name': 'v'}]}})
        self.assertEqual(page['total'], 2)
        self.assertEqual(len(page['list']), 2)

    def test_resolve_version_input(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/webapp/58001/detail': envelope({'id': 58001, 'name': 'App', 'ref_bizy_model_id': 1}),
            'https://meta.bizyair.ai/v1/creations/bizy_model_version/58001': envelope({'list': [], 'total': 0}),
        }
        result = run_cli(['gallery-app-works', '58001', '--reply-format', 'json'], FakeNet(routes))
        self.assertEqual(result.code, 0, result.err)
        app_info = json.loads(result.out)['app']
        self.assertEqual(app_info['bizy_model_version_id'], '58001')
        self.assertEqual(app_info['resolved_from'], 'webapp-detail')

    def test_resolve_model_id_to_version(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/webapp/58000/detail': (404, {'message': 'not found'}),
            'https://meta.bizyair.ai/v1/webapp/58001/detail': (404, {'message': 'not found'}),
            'https://meta.bizyair.ai/v1/bizy_models/community': envelope({
                'list': [{'id': 58000, 'name': 'App', 'type': 'Application', 'versions': [{'id': 58001}]}],
                'total': 1,
            }),
            'https://meta.bizyair.ai/v1/creations/bizy_model_version/58001': envelope({'list': [], 'total': 0}),
        }
        result = run_cli(['gallery-app-works', '58000', '--reply-format', 'json'], FakeNet(routes))
        self.assertEqual(result.code, 0, result.err)
        app_info = json.loads(result.out)['app']
        self.assertEqual(app_info['bizy_model_version_id'], '58001')
        self.assertEqual(app_info['bizy_model_id'], '58000')
        self.assertEqual(app_info['resolved_from'], 'model-list')


if __name__ == '__main__':
    unittest.main()
