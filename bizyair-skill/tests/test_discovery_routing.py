from __future__ import annotations

import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import capabilities  # noqa: E402
import common  # noqa: E402
import modelzoo  # noqa: E402


class DiscoveryIntentTest(unittest.TestCase):
    def test_question_is_discovery(self) -> None:
        self.assertTrue(common.is_discovery_query('I want image style transfer, what services are available'))
        self.assertTrue(common.is_discovery_query('are there image style transfer options'))
        self.assertTrue(common.is_discovery_query('can you do image style transfer'))

    def test_execution_is_not_discovery(self) -> None:
        self.assertFalse(common.is_discovery_query('make me an image style transfer image'))
        self.assertFalse(common.is_discovery_query('make me a cyberpunk image'))
        self.assertFalse(common.is_discovery_query('run it'))


class DiscoveryPayloadTest(unittest.TestCase):
    def test_style_transfer_capability(self) -> None:
        cap = capabilities.detect('I want image style transfer, what services are available')
        self.assertIsNotNone(cap)
        self.assertEqual(cap['name'], 'style_transfer')
        self.assertEqual(modelzoo.discovery_followup_query('I want image style transfer, what services are available', cap), 'image style transfer')

    def test_empty_result_still_offers_sources(self) -> None:
        text = modelzoo.build_modelzoo_reply_markdown(
            [], modality='image', query='image style transfer', capability={'label': 'Image style transfer'},
            discovery_mode=True, discovery_query='image style transfer',
        )
        self.assertIn('Want me to keep looking?', text)
        self.assertIn('ModelZoo', text)
        self.assertIn('AI apps', text)
        self.assertIn('Workflows', text)
        self.assertIn('pick-image "image style transfer"', text)
        self.assertIn('search-workflows "image style transfer"', text)

    def test_non_discovery_has_no_footer(self) -> None:
        text = modelzoo.build_modelzoo_reply_markdown([], modality='image', query='image style transfer')
        self.assertNotIn('Want me to keep looking?', text)
        self.assertNotIn('pick-image', text)
        self.assertNotIn('search-workflows', text)


if __name__ == '__main__':
    unittest.main(verbosity=2)
