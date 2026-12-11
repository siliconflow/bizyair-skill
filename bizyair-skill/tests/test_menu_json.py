from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, run_cli  # noqa: E402

HAN = re.compile(r'[\u4e00-\u9fff]')


class MenuJsonTest(unittest.TestCase):
    def test_image_menu_payload(self) -> None:
        result = run_cli(['image-menu', '--reply-format', 'json'], FakeNet())
        self.assertEqual(result.code, 0, result.err)
        payload = json.loads(result.out)
        self.assertEqual(payload['menu_type'], 'image')
        self.assertFalse({'recommended_option', 'recommended_scene_number', 'reason'} & set(payload))
        self.assertEqual(len(payload['options']), 7)
        self.assertTrue(any(item.get('type') == 'modelzoo_search' for item in payload['options']))
        self.assertFalse(HAN.search(str(payload)))

    def test_video_menu_payload(self) -> None:
        result = run_cli(['video-menu', '--reply-format', 'json'], FakeNet())
        self.assertEqual(result.code, 0, result.err)
        payload = json.loads(result.out)
        self.assertEqual(payload['menu_type'], 'video')
        self.assertEqual(len(payload['options']), 7)
        self.assertFalse(HAN.search(str(payload)))


if __name__ == '__main__':
    unittest.main()
