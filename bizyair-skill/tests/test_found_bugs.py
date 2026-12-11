from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, run_cli  # noqa: E402
import api  # noqa: E402
import batch  # noqa: E402
import gallery  # noqa: E402


class HubSortTest(unittest.TestCase):
    def _sort_sent(self, *flags: str) -> str:
        net = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/community': envelope({'list': [], 'total': 0})})
        result = run_cli(['models', *flags], net)
        self.assertEqual(result.code, 0, result.err)
        return net.query_values('sort')[0]

    def test_most_liked_is_accepted(self) -> None:
        self.assertEqual(self._sort_sent('--sort', 'Most Liked'), 'Most Liked')
        self.assertEqual(self._sort_sent('--sort', 'liked'), 'Most Liked')

    def test_unknown_sort_still_rejected(self) -> None:
        net = FakeNet()
        result = run_cli(['models', '--sort', 'Trending'], net)
        self.assertEqual(result.code, 2)
        self.assertEqual(net.requests, [])


class FindRemoteModelByIdTest(unittest.TestCase):
    def setUp(self) -> None:
        api.find_remote_model_by_id.cache_clear()

    def _catalog_net(self, total: int, target_index: int) -> tuple[dict, FakeNet]:
        rows = [{'id': 1000 + i, 'versions': [{'id': 5000 + i}]} for i in range(total)]

        def answer(_method: str, url: str, _body):
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            if qs.get('model_types') != ['Application']:
                return envelope({'list': [], 'total': 0})
            page = int(qs.get('current', ['1'])[0])
            size = int(qs.get('page_size', ['100'])[0])
            start = (page - 1) * size
            return envelope({'list': rows[start:start + size], 'total': total})

        return rows[target_index], FakeNet({'https://meta.bizyair.ai/v1/bizy_models/community': answer})

    def test_finds_an_app_beyond_the_first_page(self) -> None:
        target, net = self._catalog_net(275, 270)
        with mock.patch.object(urllib.request, 'urlopen', side_effect=net):
            self.assertEqual(api.find_remote_model_by_id(str(target['id'])), target)

    def test_missing_id_stops_at_total(self) -> None:
        _, net = self._catalog_net(275, 0)
        with mock.patch.object(urllib.request, 'urlopen', side_effect=net):
            self.assertIsNone(api.find_remote_model_by_id('999999'))
        self.assertLessEqual(len(net.requests), 1 + 3 + 1)

    def test_same_lookup_is_fetched_once(self) -> None:
        target, net = self._catalog_net(150, 120)
        with mock.patch.object(urllib.request, 'urlopen', side_effect=net):
            api.find_remote_model_by_id(str(target['id']))
            calls = len(net.requests)
            api.find_remote_model_by_id(str(target['id']))
        self.assertEqual(len(net.requests), calls)


class BatchUnknownFieldTest(unittest.TestCase):
    def test_misspelled_field_is_rejected(self) -> None:
        with self.assertRaises(ValueError) as caught:
            batch.parse_batch_payload(json.dumps([{'prompt': 'a boat', 'durration': 4}]))
        self.assertIn('durration', str(caught.exception))

    def test_nested_params_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            batch.parse_batch_payload(json.dumps([{'prompt': 'a boat', 'params': {'duration': 4}}]))

    def test_documented_fields_pass(self) -> None:
        task = {
            'label': 'Boat', 'model': 'm', 'prompt': 'a boat', 'image': ['a.png'], 'audio': 'a.mp3', 'video': 'v.mp4',
            'image_urls': ['https://x/a.png'], 'aspect_ratio': '16:9', 'resolution': '720p', 'duration': 4,
            'seed': 1, 'width': 512, 'height': 512, 'steps': 20, 'param': ['k=v'], 'output': './out.mp4',
        }
        tasks, _ = batch.parse_batch_payload(json.dumps({'tasks': [task, 'a bare prompt']}))
        self.assertEqual(tasks[0], task)


class GalleryCacheLocationTest(unittest.TestCase):
    def test_cache_stays_out_of_the_working_directory(self) -> None:
        with tempfile.TemporaryDirectory() as workdir, tempfile.TemporaryDirectory() as state:
            env = {k: v for k, v in os.environ.items() if k != 'BIZYAIR_CACHE_DIR'}
            env['BIZYAIR_STATE_DIR'] = state
            cwd = os.getcwd()
            try:
                os.chdir(workdir)
                with mock.patch.dict(os.environ, env, clear=True):
                    gallery.save_resource_cache({'entries': {}})
            finally:
                os.chdir(cwd)
            self.assertEqual(os.listdir(workdir), [])
            self.assertTrue(os.listdir(state))


if __name__ == '__main__':
    unittest.main()
