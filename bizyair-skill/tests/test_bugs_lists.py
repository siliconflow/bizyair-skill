from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, run_cli  # noqa: E402


def _publish_argv(tmp: str, *extra: str) -> list[str]:
    model = Path(tmp) / 'm.safetensors'
    model.write_bytes(b'x' * 16)
    return ['model-publish', '-n', 'my-model', '-t', 'LoRA', '-p', str(model), '-b', 'FLUX.1 D', *extra]


class B03KnownTypesTest(unittest.TestCase):
    def test_known_types_use_server_spelling(self) -> None:
        net = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/community': envelope({'list': [], 'total': 0})})
        result = run_cli(['model-types', '--reply-format', 'json'], net)
        self.assertEqual(result.code, 0, result.err)
        known = json.loads(result.out)['known_types']
        for wrong in ('ControlNet', 'CLIP Vision', 'Embedding'):
            self.assertNotIn(wrong, known)
        for right in ('Controlnet', 'Detection'):
            self.assertIn(right, known)


class B04AppWorksPastLastPageTest(unittest.TestCase):
    def test_empty_page_with_total_is_not_no_public_works(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/webapp/58718/detail': envelope({'id': 58718, 'name': 'App'}),
            'https://meta.bizyair.ai/v1/creations/bizy_model_version/58718': envelope({'list': [], 'total': 12}),
        }
        result = run_cli(['gallery-app-works', '58718'], FakeNet(routes))
        self.assertEqual(result.code, 0, result.err)
        text = result.out.lower()
        self.assertIn('12', text)
        self.assertNotIn('no public works', text)


class B05ProfileSortTest(unittest.TestCase):
    def test_mixed_published_rejects_sorts_unsupported_by_either_source(self) -> None:
        for sort in ('Recommend', 'Most Used'):
            with self.subTest(sort=sort):
                net = FakeNet()
                result = run_cli(['my-profile', 'published', '--sort', sort, '--reply-format', 'json'], net)
                self.assertEqual(result.code, 2, result.err)
                self.assertIn('SORT_NOT_SUPPORTED', result.err)
                self.assertEqual(net.requests, [])


class B06RepeatedFlagsTest(unittest.TestCase):
    def test_repeated_type_not_dropped(self) -> None:
        net = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/community': envelope({'list': [], 'total': 0})})
        result = run_cli(['models', '--type', 'LoRA', '--type', 'VAE'], net)
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(set(net.query_values('model_types')), {'LoRA', 'VAE'})

    def test_repeated_base_model_not_dropped(self) -> None:
        net = FakeNet({'https://meta.bizyair.ai/v1/bizy_models/community': envelope({'list': [], 'total': 0})})
        result = run_cli(['models', '--base-model', 'FLUX.1 D', '--base-model', 'SDXL'], net)
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(set(net.query_values('base_models')), {'FLUX.1 D', 'SDXL'})

    def test_repeated_kind_not_dropped(self) -> None:
        items = [
            {'id': 1, 'name': 'A', 'type': 'Application', 'versions': [{'id': 11}]},
            {'id': 2, 'name': 'W', 'type': 'Workflow', 'versions': [{'id': 22}]},
        ]
        routes = {
            'https://meta.bizyair.ai/v1/user/info': envelope({'id': 7, 'nick_name': 'n'}),
            'https://meta.bizyair.ai/v1/userspace/7/bizy_models': envelope({'list': items, 'total': 2}),
        }
        result = run_cli(['my-profile', 'published', '--kind', 'app', '--kind', 'workflow', '--reply-format', 'json'], FakeNet(routes))
        self.assertEqual(result.code, 0, result.err)
        groups = json.loads(result.out)['groups']
        self.assertTrue(groups['app'])
        self.assertTrue(groups['workflow'])


class B07NameCheckFailureTest(unittest.TestCase):
    def test_lookup_failure_stops_before_upload(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/dict': envelope({'base_models': ['FLUX.1 D']}),
            'https://meta.bizyair.ai/v1/bizy_models/exists': (500, {'message': 'boom'}),
        }
        net = FakeNet(routes)
        with tempfile.TemporaryDirectory() as tmp:
            result = run_cli(_publish_argv(tmp, '--confirm-publish'), net)
        self.assertEqual(result.code, 1)
        self.assertIn('REMOTE_REQUEST_FAILED', result.err)
        self.assertFalse(any('/v1/files' in u or '/v1/bizy_models' == u.split('?')[0][-15:] for u in net.urls()))


class B14WalletTest(unittest.TestCase):
    def test_negative_balance_is_overdrawn(self) -> None:
        net = FakeNet({'https://api.bizyair.ai/v1/wallet': envelope({'recharge_balance_amount': -500, 'gift_balance_amount': 0})})
        result = run_cli(['wallet', '--reply-format', 'json'], net)
        self.assertEqual(result.code, 0, result.err)
        verdict = json.loads(result.out)['verdict'].lower()
        self.assertNotIn('tight', verdict)
        self.assertTrue('overdrawn' in verdict or 'overdraft' in verdict, verdict)

    def test_unreadable_balance_is_not_ok_in_check(self) -> None:
        net = FakeNet({'https://api.bizyair.ai/v1/wallet': envelope({'recharge_balance_amount': '12.5', 'gift_balance_amount': 'n/a'})})
        result = run_cli(['check'], net)
        self.assertEqual(result.code, 1)
        self.assertNotEqual(json.loads(result.out)['status'], 'ok')


class B16DuplicateNameMessageTest(unittest.TestCase):
    def test_does_not_suggest_adding_a_version(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/dict': envelope({'base_models': ['FLUX.1 D']}),
            'https://meta.bizyair.ai/v1/bizy_models/exists': envelope({'exists': True}),
        }
        with tempfile.TemporaryDirectory() as tmp:
            result = run_cli(_publish_argv(tmp, '--confirm-publish'), FakeNet(routes))
        self.assertEqual(result.code, 1)
        self.assertNotIn('version', (result.out + result.err).lower())


class B17RepostTypeTest(unittest.TestCase):
    def test_bad_type_exits_2_without_confirm(self) -> None:
        net = FakeNet()
        result = run_cli(['model-repost', '--source-url', 'https://civitai.com/models/1', '-t', 'Embedding'], net)
        self.assertEqual(result.code, 2)
        self.assertEqual(net.requests, [])


if __name__ == '__main__':
    unittest.main()
