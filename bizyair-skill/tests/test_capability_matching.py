from __future__ import annotations

import json
import sys
import unittest
import urllib.parse
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, run_cli  # noqa: E402
import capabilities  # noqa: E402


class CapabilityDetectTest(unittest.TestCase):
    def test_background_removal_aliases(self) -> None:
        for query in ('remove background, keep the sofa', 'cutout', 'background remover', 'remove background'):
            cap = capabilities.detect(query)
            self.assertIsNotNone(cap, query)
            self.assertEqual(cap['name'], 'background_removal', query)

    def test_explicit_image_edit_is_not_background_removal(self) -> None:
        self.assertEqual(capabilities.detect('change background')['name'], 'image_edit')
        self.assertEqual(capabilities.detect('retouch the photo')['name'], 'image_edit')


class PickerCapabilityTest(unittest.TestCase):
    def _item(self, endpoint: str, name: str, category: str = 'Image to Image') -> dict:
        return {'endpoint': endpoint, 'display_name': name, 'category': category, 'description': name}

    def test_dedicated_background_remover_ranks_first(self) -> None:
        general = self._item('seedream-5-0-flash-official/image-to-image/edit', 'Seedream Edit')
        remover = self._item('bizyair/image-tools/background-remover', 'Background Remover', 'Image Tools')

        def list_answer(_method: str, url: str, _body):
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            keyword = (qs.get('keyword') or [''])[0]
            items = [general, remover] if 'background' in keyword.lower() else [general]
            return envelope({'list': items, 'total': len(items)})

        net = FakeNet({'https://meta.bizyair.ai/v1/modelzoo/list': list_answer})
        result = run_cli(['pick-modelzoo-image', 'remove background, keep the sofa', '--limit', '5', '--reply-format', 'json'], net)
        self.assertEqual(result.code, 0, result.err)
        payload = json.loads(result.out)
        self.assertEqual(payload['capability'], 'background_removal')
        self.assertEqual(payload['fallback_policy'], 'do_not_search_apps')
        self.assertEqual(payload['candidates'][0]['endpoint'], 'bizyair/image-tools/background-remover')
        self.assertEqual(payload['candidates'][0]['match_quality'], 'dedicated')
        self.assertFalse(payload['candidates'][0]['prompt_required'])
        self.assertFalse(payload['fallback_used'])

    def test_general_edit_fallback_exposes_prompt(self) -> None:
        general = self._item('seedream-5-0-flash-official/image-to-image/edit', 'Seedream Edit')
        net = FakeNet({'https://meta.bizyair.ai/v1/modelzoo/list': envelope({'list': [general], 'total': 1})})
        result = run_cli(['pick-modelzoo-image', 'remove background', '--limit', '5', '--reply-format', 'json'], net)
        self.assertEqual(result.code, 0, result.err)
        payload = json.loads(result.out)
        self.assertTrue(payload['suggested_prompt'])
        self.assertTrue(payload['fallback_used'])
        self.assertEqual(payload['candidates'][0]['match_quality'], 'general')
        self.assertTrue(payload['candidates'][0]['prompt_required'])
        self.assertIn('Do not switch to AI app search automatically', payload['reply_markdown'])


if __name__ == '__main__':
    unittest.main()
