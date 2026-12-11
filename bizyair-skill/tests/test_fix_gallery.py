from __future__ import annotations

import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, run_cli  # noqa: E402
import api  # noqa: E402


class GalleryFixTest(unittest.TestCase):
    def setUp(self) -> None:
        api.find_remote_model_by_id.cache_clear()

    def _app_works(self, *argv: str, works_data: dict):
        routes = {
            'https://meta.bizyair.ai/v1/webapp/58000/detail': (404, {'message': 'not found'}),
            'https://meta.bizyair.ai/v1/webapp/58718/detail': (404, {'message': 'not found'}),
            'https://meta.bizyair.ai/v1/bizy_models/community': envelope({
                'list': [{'id': 58000, 'name': 'Cool App', 'type': 'Application', 'versions': [{'id': 58718}]}],
                'total': 1,
            }),
            'https://meta.bizyair.ai/v1/creations/bizy_model_version/58718': envelope(works_data),
        }
        net = FakeNet(routes)
        return run_cli(['gallery-app-works', *argv], net), net

    def test_app_works_markdown_names_app(self) -> None:
        result, _ = self._app_works('58000', works_data={'list': [], 'total': 0})
        self.assertEqual(result.code, 0, result.err)
        self.assertIn('Cool App', result.out)
        self.assertIn('model-list', result.out)

    def test_page_one_total_zero_says_no_public_works(self) -> None:
        result, _ = self._app_works('58000', works_data={'list': [], 'total': 0})
        self.assertEqual(result.code, 0, result.err)
        self.assertIn('no public works', result.out)

    def test_bad_sort_lists_valid_values_before_any_request(self) -> None:
        net = FakeNet()
        result = run_cli(['gallery-app-works', '58718', '--sort', 'Hot'], net)
        self.assertEqual(result.code, 2)
        self.assertEqual(net.requests, [])
        self.assertIn('Recently', result.err)
        self.assertIn('Recommend', result.err)

    def test_gallery_unfavorite_help_and_favorite_note_name_original_work_id(self) -> None:
        help_res = run_cli(['gallery-unfavorite', '--help'], FakeNet())
        self.assertEqual(help_res.code, 0, help_res.err)
        self.assertIn('Original work ID', help_res.out)

        fav_net = FakeNet({'https://meta.bizyair.ai/v1/creations/538/fork': envelope({})})
        fav_res = run_cli(['gallery-favorite', '538'], fav_net)
        self.assertEqual(fav_res.code, 0, fav_res.err)
        self.assertIn('gallery-unfavorite 538', fav_res.out)
        self.assertIn('original work ID', fav_res.out)


if __name__ == '__main__':
    unittest.main()
