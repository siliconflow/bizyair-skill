from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, run_cli  # noqa: E402


class FixAccountTest(unittest.TestCase):
    def test_sort_rejected_per_source(self) -> None:
        for argv in (
            ['my-profile', 'published', '--sort', 'Recommend'],
            ['my-profile', 'published', '--sort', 'Most Used'],
            ['my-profile', 'published', '--kind', 'app', '--sort', 'Recommend'],
        ):
            with self.subTest(argv=argv):
                net = FakeNet()
                result = run_cli(argv, net)
                self.assertEqual(result.code, 2, result.err)
                self.assertIn('SORT_NOT_SUPPORTED', result.err)
                self.assertEqual(net.requests, [])

        routes = {
            'https://meta.bizyair.ai/v1/user/info': envelope({'id': 7, 'nick_name': 'me'}),
            'https://meta.bizyair.ai/v1/creations/my': envelope({'list': [], 'total': 0}),
            'https://meta.bizyair.ai/v1/userspace/7/bizy_models': envelope({'list': [], 'total': 0}),
        }
        for argv, expected_sort in (
            (['my-profile', 'published', '--kind', 'creation', '--sort', 'Recommend'], 'Recommend'),
            (['my-profile', 'published', '--sort', 'Recently'], 'Recently'),
        ):
            with self.subTest(argv=argv):
                net = FakeNet(routes)
                result = run_cli(argv, net)
                self.assertEqual(result.code, 0, result.err)
                self.assertIn(expected_sort, net.query_values('sort'))

    def test_check_reads_env_only_and_ignores_config_json_credentials(self) -> None:
        net_env = FakeNet({'https://api.bizyair.ai/v1/wallet': (401, {'code': 40100, 'message': 'invalid'})})
        res_env = run_cli(['check'], net_env, env={'BIZYAIR_API_KEY': 'sk-stale1234'})
        self.assertEqual(res_env.code, 1)
        payload_env = json.loads(res_env.out)
        self.assertEqual(payload_env['status'], 'invalid_key')
        self.assertEqual(payload_env['source'], 'env')
        self.assertIn('BIZYAIR_API_KEY', payload_env['message'])
        self.assertNotIn('config.json', payload_env['message'])

        net_cfg = FakeNet()
        res_cfg = run_cli(
            ['check'],
            net_cfg,
            env={'BIZYAIR_API_KEY': None},
            config={'credentials': {'api_key': 'sk-cfg1234'}},
        )
        self.assertEqual(res_cfg.code, 1)
        self.assertEqual(net_cfg.requests, [])
        payload_cfg = json.loads(res_cfg.out)
        self.assertEqual(payload_cfg['status'], 'no_key')
        self.assertIn('BIZYAIR_API_KEY', payload_cfg['recommended'])
        self.assertNotIn('config.json', res_cfg.out)

    def test_wallet_normal_has_no_canned_verdict(self) -> None:
        net = FakeNet({'https://api.bizyair.ai/v1/wallet': envelope({'recharge_balance_amount': 100000, 'gift_balance_amount': 0})})
        result = run_cli(['wallet', '--reply-format', 'json'], net)
        self.assertEqual(result.code, 0, result.err)
        self.assertNotIn('verdict', json.loads(result.out))

    def test_wallet_sums_recharged_and_gift_in_usd_only(self) -> None:
        net = FakeNet({'https://api.bizyair.ai/v1/wallet': envelope({'recharge_balance_amount': 20000, 'gift_balance_amount': 6379})})
        result = run_cli(['wallet'], net)
        self.assertEqual(result.code, 0, result.err)
        self.assertIn('$26.379', result.out)
        self.assertIn('recharged $20.000, gift $6.379', result.out)
        self.assertNotIn('26,379', result.out)
        self.assertNotIn('credits', result.out.lower())

    def test_plan_sums_recharged_and_gift_shows_expiry_and_hides_credits(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/user/plan_overview': envelope({
                'wallet': {
                    'recharge_balance': 20000,
                    'gift_balance': 6379,
                    'next_gift_expire_at': '2027-01-08T00:00:00Z',
                    'credits_expire_days': 372,
                    'gift_credits_expire_days': 31,
                },
                'plan': {'effective_level': 2, 'effective_display_name': 'Pro'},
            }),
        }
        res_json = run_cli(['plan', '--reply-format', 'json'], FakeNet(routes))
        self.assertEqual(res_json.code, 0, res_json.err)
        plan = json.loads(res_json.out)['plan']
        self.assertEqual(plan['wallet_total_usd'], '$26.379')
        self.assertEqual(plan['wallet_recharged_usd'], '$20.000')
        self.assertEqual(plan['wallet_gift_usd'], '$6.379')

        res_md = run_cli(['plan'], FakeNet(routes))
        self.assertEqual(res_md.code, 0, res_md.err)
        self.assertIn('$26.379', res_md.out)
        self.assertNotIn('credits', res_md.out.lower())
        self.assertIn('next gift expiry 2027-01-08', res_md.out)
        self.assertIn('recharged validity 372 days', res_md.out)
        self.assertIn('gift validity 31 days', res_md.out)

    def test_credits_history_displays_usd_without_comma_credits(self) -> None:
        routes = {
            'https://finance.bizyair.ai/v1/credits': envelope({
                'total': 1,
                'list': [{'total_amount': 26379, 'gift_amount': 6379, 'created_at': '2026-12-01'}],
            }),
        }
        result = run_cli(['credits'], FakeNet(routes))
        self.assertEqual(result.code, 0, result.err)
        self.assertIn('$26.379', result.out)
        self.assertIn('$6.379', result.out)
        self.assertNotIn('26,379', result.out)
        self.assertNotIn('credits', result.out.lower())


if __name__ == '__main__':
    unittest.main()
