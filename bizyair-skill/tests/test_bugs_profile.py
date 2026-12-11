from __future__ import annotations

import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, run_cli  # noqa: E402

CURRENT_PROFILE = {
    'id': 7,
    'nick_name': 'me',
    'description': '',
    'avatar': '',
    'homepages': [
        {'social_icon': 'github', 'social_url': 'https://github.com/old'},
        {'social_icon': 'x', 'social_url': 'https://x.com/me'},
    ],
}


class B27HomepageEditKeepsOtherLinksTest(unittest.TestCase):
    def _edit(self, *flags: str):
        routes = {
            'https://meta.bizyair.ai/v1/user/info': envelope(CURRENT_PROFILE),
            'https://meta.bizyair.ai/v1/userspace/update_user': envelope({}),
        }
        net = FakeNet(routes)
        result = run_cli(['my-profile', 'edit', *flags], net)
        puts = [body for m, u, body in net.requests if m == 'PUT' and '/userspace/update_user' in u]
        return result, puts

    def _sent_links(self, *flags: str) -> list[tuple[str, str]]:
        result, puts = self._edit(*flags, '--confirm')
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(len(puts), 1)
        return [(item['social_icon'], item['social_url']) for item in puts[0]['homepages']]

    def test_changing_one_platform_keeps_the_others(self) -> None:
        self.assertEqual(
            self._sent_links('--homepage', 'github=https://github.com/new'),
            [('github', 'https://github.com/new'), ('x', 'https://x.com/me')],
        )

    def test_adding_a_platform_keeps_the_others(self) -> None:
        self.assertEqual(
            self._sent_links('--homepage', 'youtube=https://www.youtube.com/@me'),
            [('github', 'https://github.com/old'), ('x', 'https://x.com/me'), ('youtube', 'https://www.youtube.com/@me')],
        )

    def test_empty_url_removes_only_that_platform(self) -> None:
        self.assertEqual(self._sent_links('--homepage', 'x='), [('github', 'https://github.com/old')])

    def test_clear_still_clears_everything(self) -> None:
        self.assertEqual(self._sent_links('--clear-homepages'), [])
        self.assertEqual(
            self._sent_links('--clear-homepages', '--homepage', 'github=https://github.com/new'),
            [('github', 'https://github.com/new')],
        )

    def test_preview_shows_the_kept_link_and_the_removed_one(self) -> None:
        result, puts = self._edit('--homepage', 'github=https://github.com/new')
        self.assertEqual(result.code, 3)
        self.assertEqual(puts, [])
        self.assertIn('https://x.com/me', result.out)
        self.assertIn('https://github.com/old', result.out)
        self.assertIn('https://github.com/new', result.out)


if __name__ == '__main__':
    unittest.main()
