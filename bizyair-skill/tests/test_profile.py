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


class ProfileSummaryTest(unittest.TestCase):
    def test_profile_and_share_link(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/user/info': envelope({
                'id': 'u1', 'nick_name': 'N', 'description': 'hello',
                'homepages': [{'social_icon': 'github', 'social_url': 'https://github.com/x'}],
            }),
        }
        res_profile = run_cli(['my-profile', '--reply-format', 'json'], FakeNet(routes))
        self.assertEqual(res_profile.code, 0, res_profile.err)
        profile = json.loads(res_profile.out)['profile']
        self.assertEqual(profile['description'], 'hello')
        self.assertEqual(profile['homepages'][0]['platform'], 'github')

        res_share = run_cli(['my-profile', 'share'], FakeNet(routes))
        self.assertEqual(res_share.code, 0, res_share.err)
        self.assertIn('https://www.bizyair.ai/userspace/u1', res_share.out)


class ProfileEditTest(unittest.TestCase):
    def _edit(self, *flags: str, profile: dict = CURRENT_PROFILE):
        routes = {
            'https://meta.bizyair.ai/v1/user/info': envelope(profile),
            'https://meta.bizyair.ai/v1/userspace/update_user': envelope({}),
        }
        net = FakeNet(routes)
        result = run_cli(['my-profile', 'edit', *flags], net)
        puts = [body for m, u, body in net.requests if m == 'PUT' and '/userspace/update_user' in u]
        return result, puts, net

    def _sent_links(self, *flags: str) -> list[tuple[str, str]]:
        result, puts, _ = self._edit(*flags, '--confirm')
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(len(puts), 1)
        return [(item['social_icon'], item['social_url']) for item in puts[0]['homepages']]

    def test_changing_adding_removing_and_clearing_homepages(self) -> None:
        self.assertEqual(
            self._sent_links('--homepage', 'github=https://github.com/new'),
            [('github', 'https://github.com/new'), ('x', 'https://x.com/me')],
        )
        self.assertEqual(
            self._sent_links('--homepage', 'youtube=https://www.youtube.com/@me'),
            [('github', 'https://github.com/old'), ('x', 'https://x.com/me'), ('youtube', 'https://www.youtube.com/@me')],
        )
        self.assertEqual(
            self._sent_links('--homepage', 'other=https://example.com/me'),
            [('github', 'https://github.com/old'), ('x', 'https://x.com/me'), ('other', 'https://example.com/me')],
        )
        self.assertEqual(self._sent_links('--homepage', 'x='), [('github', 'https://github.com/old')])
        self.assertEqual(self._sent_links('--clear-homepages'), [])
        self.assertEqual(
            self._sent_links('--clear-homepages', '--homepage', 'github=https://github.com/new'),
            [('github', 'https://github.com/new')],
        )

    def test_preview_and_confirm_submit_all_fields(self) -> None:
        preview, preview_puts, _ = self._edit('--homepage', 'github=https://github.com/new')
        self.assertEqual(preview.code, 3)
        self.assertEqual(preview_puts, [])
        for url in ('https://x.com/me', 'https://github.com/old', 'https://github.com/new'):
            self.assertIn(url, preview.out)

        empty_profile = {'id': 'u1', 'nick_name': 'Old', 'description': '', 'avatar': '', 'homepages': []}
        result, puts, _ = self._edit(
            '--nickname', 'New',
            '--description', 'Hi',
            '--avatar', 'https://x.test/a.png',
            '--homepage', 'github=https://github.com/foo',
            '--confirm',
            profile=empty_profile,
        )
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(len(puts), 1)
        self.assertEqual(puts[0]['nick_name'], 'New')
        self.assertEqual(puts[0]['description'], 'Hi')
        self.assertEqual(puts[0]['avatar'], 'https://x.test/a.png')
        self.assertEqual(puts[0]['homepages'], [{'social_icon': 'github', 'social_url': 'https://github.com/foo'}])

    def test_invalid_homepage_and_unknown_flag_exit_2_without_request(self) -> None:
        for argv in (
            ['my-profile', 'edit', '--homepage', 'github=http://github.com/foo'],
            ['my-profile', 'edit', '--homepage', 'github=https://example.com/foo'],
            ['my-profile', 'edit', '--homepage', 'myspace=https://myspace.com/foo'],
            ['my-profile', 'edit', '--nope'],
        ):
            with self.subTest(argv=argv):
                net = FakeNet()
                result = run_cli(argv, net)
                self.assertEqual(result.code, 2, result.err)
                self.assertEqual(net.requests, [])


class ProfileListsTest(unittest.TestCase):
    def test_published_groups_by_api_type_and_keeps_repeated_kinds(self) -> None:
        items = [
            {'id': 1, 'name': 'Model A', 'type': 'UNet', 'versions': [{'id': 101}]},
            {'id': 2, 'name': 'Model B', 'type': 'Checkpoint', 'versions': [{'id': 102}]},
            {'id': 3, 'name': 'Model C', 'type': 'VAE', 'versions': [{'id': 103}]},
            {'id': 4, 'name': 'Qwen Workflow', 'type': 'Application', 'versions': [{'id': 104}]},
            {'id': 5, 'name': 'Anything', 'type': 'Workflow', 'versions': [{'id': 105}]},
        ]
        routes = {
            'https://meta.bizyair.ai/v1/user/info': envelope({'id': 'u1', 'nick_name': 'me'}),
            'https://meta.bizyair.ai/v1/creations/my': envelope({'list': [], 'total': 0}),
            'https://meta.bizyair.ai/v1/userspace/u1/bizy_models': envelope({'list': items, 'total': len(items)}),
        }
        res_all = run_cli(['my-profile', 'published', '--reply-format', 'json'], FakeNet(routes))
        self.assertEqual(res_all.code, 0, res_all.err)
        groups = json.loads(res_all.out)['groups']
        self.assertEqual([item['name'] for item in groups['model']], ['Model A', 'Model B', 'Model C'])
        self.assertEqual([item['name'] for item in groups['app']], ['Qwen Workflow'])
        self.assertEqual([item['name'] for item in groups['workflow']], ['Anything'])

        res_filtered = run_cli(['my-profile', 'published', '--kind', 'app', '--kind', 'workflow', '--reply-format', 'json'], FakeNet(routes))
        self.assertEqual(res_filtered.code, 0, res_filtered.err)
        filtered = json.loads(res_filtered.out)['groups']
        self.assertTrue(filtered['app'])
        self.assertTrue(filtered['workflow'])
        self.assertEqual(filtered['model'], [])

    def test_published_sort_validation_per_source(self) -> None:
        for argv in (
            ['my-profile', 'published', '--sort', 'Recommend'],
            ['my-profile', 'published', '--sort', 'Most Used'],
            ['my-profile', 'published', '--kind', 'app', '--sort', 'Recommend'],
        ):
            with self.subTest(argv=argv):
                net = FakeNet()
                result = run_cli(argv, net)
                self.assertEqual(result.code, 2, result.err)
                self.assertEqual(json.loads(result.err)['error'], 'SORT_NOT_SUPPORTED')
                self.assertEqual(net.requests, [])

        routes = {
            'https://meta.bizyair.ai/v1/user/info': envelope({'id': 7, 'nick_name': 'me'}),
            'https://meta.bizyair.ai/v1/creations/my': envelope({'list': [], 'total': 0}),
            'https://meta.bizyair.ai/v1/userspace/7/bizy_models': envelope({'list': [], 'total': 0}),
        }
        for argv, expected_sort, expected_calls in (
            (['my-profile', 'published', '--kind', 'creation', '--sort', 'Recommend'], 'Recommend', 1),
            (['my-profile', 'published', '--sort', 'Recently'], 'Recently', 2),
        ):
            with self.subTest(argv=argv):
                net = FakeNet(routes)
                result = run_cli(argv, net)
                self.assertEqual(result.code, 0, result.err)
                self.assertEqual(net.query_values('sort'), [expected_sort] * expected_calls)

    def test_empty_forked_and_missing_total_never_render_none(self) -> None:
        routes_forked = {
            'https://meta.bizyair.ai/v1/user/info': envelope({'id': 'u1', 'nick_name': 'me'}),
            'https://meta.bizyair.ai/v1/creations/my_fork': envelope({'list': []}),
        }
        res_json = run_cli(['my-profile', 'forked', '--kind', 'creation', '--reply-format', 'json'], FakeNet(routes_forked))
        self.assertEqual(res_json.code, 0, res_json.err)
        data = json.loads(res_json.out)
        self.assertEqual(data['counts']['creations'], 0)
        self.assertEqual(data['sources']['creations']['total'], 0)

        res_md = run_cli(['my-profile', 'forked', '--kind', 'creation'], FakeNet(routes_forked))
        self.assertEqual(res_md.code, 0, res_md.err)
        self.assertNotIn('None', res_md.out)
        self.assertIn('0', res_md.out)

        routes_missing_total = {
            'https://meta.bizyair.ai/v1/user/info': envelope({'id': 'u1', 'nick_name': 'me'}),
            'https://meta.bizyair.ai/v1/creations/my': envelope({'list': [{'id': 1, 'name': 'W'}]}),
            'https://meta.bizyair.ai/v1/userspace/u1/bizy_models': envelope({'list': []}),
        }
        res_missing = run_cli(['my-profile', 'published'], FakeNet(routes_missing_total))
        self.assertEqual(res_missing.code, 0, res_missing.err)
        self.assertNotIn('None', res_missing.out)

    def test_published_kind_filter_scans_past_first_page_before_slicing(self) -> None:
        page1 = [{'id': i, 'name': f'Model {i}', 'type': 'Lora', 'versions': [{'id': 100 + i}]} for i in range(1, 51)]
        page2 = [
            {'id': 51, 'name': 'App One', 'type': 'Application', 'versions': [{'id': 201}]},
            {'id': 52, 'name': 'App Two', 'type': 'Application', 'versions': [{'id': 202}]},
            {'id': 53, 'name': 'App Three', 'type': 'Application', 'versions': [{'id': 203}]},
        ]

        def models_answer(_method: str, url: str, _body):
            page = int((urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get('current') or ['1'])[0])
            return envelope({'list': page1 if page == 1 else page2, 'total': 53})

        routes = {
            'https://meta.bizyair.ai/v1/user/info': envelope({'id': 'u1', 'nick_name': 'me'}),
            'https://meta.bizyair.ai/v1/userspace/u1/bizy_models': models_answer,
        }
        res_all = run_cli(['my-profile', 'published', '--kind', 'app', '--limit', '50', '--reply-format', 'json'], FakeNet(routes))
        self.assertEqual(res_all.code, 0, res_all.err)
        data_all = json.loads(res_all.out)
        self.assertEqual([a['name'] for a in data_all['groups']['app']], ['App One', 'App Two', 'App Three'])
        self.assertNotIn('raise --limit for more', data_all['reply_markdown'])

        res_cap = run_cli(['my-profile', 'published', '--kind', 'app', '--limit', '2', '--reply-format', 'json'], FakeNet(routes))
        self.assertEqual(res_cap.code, 0, res_cap.err)
        data_cap = json.loads(res_cap.out)
        self.assertEqual([a['name'] for a in data_cap['groups']['app']], ['App One', 'App Two'])
        self.assertIn('raise --limit for more', data_cap['reply_markdown'])


if __name__ == '__main__':
    unittest.main()
