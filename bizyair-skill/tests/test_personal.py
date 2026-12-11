from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, run_cli  # noqa: E402
import personal  # noqa: E402


class AssetKindTests(unittest.TestCase):
    def test_published_groups_assets_by_api_type_not_title(self) -> None:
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
        result = run_cli(['my-profile', 'published', '--reply-format', 'json'], FakeNet(routes))
        self.assertEqual(result.code, 0, result.err)
        groups = json.loads(result.out)['groups']
        self.assertEqual([item['name'] for item in groups['model']], ['Model A', 'Model B', 'Model C'])
        self.assertEqual([item['name'] for item in groups['app']], ['Qwen Workflow'])
        self.assertEqual([item['name'] for item in groups['workflow']], ['Anything'])


class HomepageTests(unittest.TestCase):
    def test_github(self) -> None:
        self.assertEqual(
            personal.parse_homepages(['github=https://github.com/foo']),
            [{'social_icon': 'github', 'social_url': 'https://github.com/foo'}],
        )

    def test_other_any_https(self) -> None:
        self.assertEqual(
            personal.parse_homepages(['other=https://example.com/me']),
            [{'social_icon': 'other', 'social_url': 'https://example.com/me'}],
        )

    def test_rejects_http(self) -> None:
        with self.assertRaises(ValueError):
            personal.parse_homepages(['github=http://github.com/foo'])

    def test_rejects_wrong_domain(self) -> None:
        with self.assertRaises(ValueError):
            personal.parse_homepages(['github=https://example.com/foo'])

    def test_rejects_unknown_platform(self) -> None:
        with self.assertRaises(ValueError):
            personal.parse_homepages(['myspace=https://myspace.com/foo'])


class EditCliTests(unittest.TestCase):
    def test_all_fields_submitted_with_confirm(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/user/info': envelope({'id': 'u1', 'nick_name': 'Old', 'description': '', 'avatar': '', 'homepages': []}),
            'https://meta.bizyair.ai/v1/userspace/update_user': envelope({}),
        }
        net = FakeNet(routes)
        result = run_cli([
            'my-profile', 'edit',
            '--nickname', 'New',
            '--description', 'Hi',
            '--avatar', 'https://x.test/a.png',
            '--homepage', 'github=https://github.com/foo',
            '--confirm',
        ], net)
        self.assertEqual(result.code, 0, result.err)
        puts = [body for m, u, body in net.requests if m == 'PUT' and '/userspace/update_user' in u]
        self.assertEqual(len(puts), 1)
        self.assertEqual(puts[0]['nick_name'], 'New')
        self.assertEqual(puts[0]['description'], 'Hi')
        self.assertEqual(puts[0]['avatar'], 'https://x.test/a.png')
        self.assertEqual(puts[0]['homepages'], [{'social_icon': 'github', 'social_url': 'https://github.com/foo'}])

    def test_unknown_flag_exits_2(self) -> None:
        net = FakeNet()
        result = run_cli(['my-profile', 'edit', '--nope'], net)
        self.assertEqual(result.code, 2)
        self.assertEqual(net.requests, [])


class MarkdownTests(unittest.TestCase):
    def _payload(self) -> dict:
        return {
            'scope': 'my-published',
            'sources': {
                'creations': {'requested': True, 'total': 12, 'count': 1},
                'assets': {'requested': True, 'total': 3, 'count': 3},
            },
            'counts': {},
            'query': {'limit': 20},
            'groups': {
                'creation': [{'name': 'A work', 'page_url': 'https://www.bizyair.ai/creation/1',
                              'created_at': '2026-11-03T00:00:00Z', 'counter': {'liked_count': 2, 'forked_count': 1}}],
                'app': [{'name': 'An app', 'asset_type': 'Application', 'page_url': 'https://www.bizyair.ai/community/app/2'}],
                'workflow': [{'name': 'A flow', 'asset_type': 'Workflow', 'page_url': 'https://www.bizyair.ai/community/models/publicity/3'}],
                'model': [{'name': 'A model', 'asset_type': 'UNet', 'base_models': ['FLUX.1 D'],
                           'page_url': 'https://www.bizyair.ai/community/models/my/4'}],
            },
        }

    def test_groups_and_links(self) -> None:
        text = personal.build_list_markdown(self._payload())
        self.assertNotIn('None', text)
        for expected in ['### Works', '### AI apps', '### Workflow', '### Models',
                         'https://www.bizyair.ai/creation/1', 'https://www.bizyair.ai/community/app/2']:
            self.assertIn(expected, text)

    def test_pagination_hint(self) -> None:
        text = personal.build_list_markdown(self._payload())
        self.assertNotIn('None', text)
        self.assertIn('Works: 12 in total', text)
        self.assertIn('--limit', text)

    def test_empty_forked_list_without_total_shows_zero(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/user/info': envelope({'id': 'u1', 'nick_name': 'me'}),
            'https://meta.bizyair.ai/v1/creations/my_fork': envelope({'list': []}),
        }
        res_md = run_cli(['my-profile', 'forked', '--kind', 'creation'], FakeNet(routes))
        self.assertEqual(res_md.code, 0, res_md.err)
        self.assertIn('Works 0', res_md.out)
        self.assertNotIn('not returned by the API', res_md.out)

        res_json = run_cli(['my-profile', 'forked', '--kind', 'creation', '--reply-format', 'json'], FakeNet(routes))
        self.assertEqual(res_json.code, 0, res_json.err)
        data = json.loads(res_json.out)
        self.assertEqual(data['counts']['creations'], 0)
        self.assertEqual(data['sources']['creations']['total'], 0)


class ProfileSummaryTests(unittest.TestCase):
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


if __name__ == '__main__':
    unittest.main()
