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


class CheckAuthTest(unittest.TestCase):
    def test_check_key_precedence_and_ignores_config_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            key_file = Path(tmp) / 'bizyair' / 'api_key'
            key_file.parent.mkdir(parents=True)
            key_file.write_text('\ufeff# local key\nsk-file1234\n', encoding='utf-8')

            net_file = FakeNet({'https://api.bizyair.ai/v1/wallet': (401, {'code': 40100, 'message': 'invalid'})})
            res_file = run_cli(['check'], net_file, env={'BIZYAIR_API_KEY': None, 'XDG_CONFIG_HOME': tmp})
            self.assertEqual(res_file.code, 1)
            payload_file = json.loads(res_file.out)
            self.assertEqual((payload_file['status'], payload_file.get('source')), ('invalid_key', 'file'))
            self.assertEqual(net_file.header(0, 'Authorization'), 'Bearer sk-file1234')

            net_env = FakeNet({'https://api.bizyair.ai/v1/wallet': (401, {'code': 40100, 'message': 'invalid'})})
            res_env = run_cli(['check'], net_env, env={'BIZYAIR_API_KEY': 'sk-stale1234', 'XDG_CONFIG_HOME': tmp})
            self.assertEqual(res_env.code, 1)
            payload_env = json.loads(res_env.out)
            self.assertEqual((payload_env['status'], payload_env['source']), ('invalid_key', 'env'))
            self.assertEqual(net_env.header(0, 'Authorization'), 'Bearer sk-stale1234')

            key_file.write_text('  \n# empty\n', encoding='utf-8')
            net_cfg = FakeNet()
            res_cfg = run_cli(
                ['check'],
                net_cfg,
                env={'BIZYAIR_API_KEY': None, 'XDG_CONFIG_HOME': tmp},
                config={'credentials': {'api_key': 'sk-cfg1234'}},
            )
            self.assertEqual(res_cfg.code, 1)
            self.assertEqual(net_cfg.requests, [])
            payload_cfg = json.loads(res_cfg.out)
            self.assertEqual(payload_cfg['status'], 'no_key')
            self.assertIn('file', payload_cfg['supported_inputs'])

    def test_check_reports_unreadable_and_negative_balances(self) -> None:
        bad_net = FakeNet({'https://api.bizyair.ai/v1/wallet': envelope({'recharge_balance_amount': '12.5', 'gift_balance_amount': 'n/a'})})
        bad_res = run_cli(['check'], bad_net)
        self.assertEqual(bad_res.code, 1)
        self.assertEqual(json.loads(bad_res.out)['status'], 'balance_unreadable')

        neg_net = FakeNet({'https://api.bizyair.ai/v1/wallet': envelope({'gift_balance': -16})})
        neg_res = run_cli(['check', '--api-key', 'sk-test'], neg_net)
        self.assertEqual(neg_res.code, 1)
        payload = json.loads(neg_res.out)
        self.assertEqual((payload['status'], payload['balance_usd']), ('no_balance', '-$0.016'))


class WalletPlanCreditsTest(unittest.TestCase):
    def test_wallet_sums_recharged_and_gift_variants_in_usd_only(self) -> None:
        cases = (
            ({'recharge_balance_amount': 20000, 'gift_balance_amount': 6379}, 26379, '$26.379'),
            ({'recharge_balance': 8982, 'gift_balance': 0}, 8982, '$8.982'),
            ({'charge_balance': 100, 'gift_balance': 23}, 123, '$0.123'),
        )
        for wallet_data, expected_total, expected_usd in cases:
            with self.subTest(wallet_data=wallet_data):
                res_json = run_cli(['wallet', '--reply-format', 'json'], FakeNet({'https://api.bizyair.ai/v1/wallet': envelope(wallet_data)}))
                self.assertEqual(res_json.code, 0, res_json.err)
                payload = json.loads(res_json.out)
                self.assertNotIn('verdict', payload)
                wallet = payload['wallet']
                self.assertEqual(wallet['total_balance'], expected_total)
                self.assertEqual(wallet['total_usd'], expected_usd)

        overdrawn = run_cli(
            ['wallet', '--reply-format', 'json'],
            FakeNet({'https://api.bizyair.ai/v1/wallet': envelope({'recharge_balance_amount': -500, 'gift_balance_amount': 0})}),
        )
        self.assertEqual(overdrawn.code, 0, overdrawn.err)
        od_payload = json.loads(overdrawn.out)
        self.assertEqual(od_payload['wallet']['total_usd'], '-$0.500')
        self.assertIn('verdict', od_payload)
        self.assertTrue('overdrawn' in od_payload['verdict'].lower() or 'overdraft' in od_payload['verdict'].lower(), od_payload['verdict'])

        res_md = run_cli(
            ['wallet'],
            FakeNet({'https://api.bizyair.ai/v1/wallet': envelope({'recharge_balance_amount': 20000, 'gift_balance_amount': 6379})}),
        )
        self.assertEqual(res_md.code, 0, res_md.err)
        for usd in ('$26.379', '$20.000', '$6.379'):
            self.assertIn(usd, res_md.out)
        self.assertNotIn('26,379', res_md.out)
        self.assertNotIn('credits', res_md.out.lower())

    def test_plan_sums_recharged_and_gift_with_expiry_and_hides_credits(self) -> None:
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
        for token in ('$26.379', '2027-01-08', '372', '31'):
            self.assertIn(token, res_md.out)
        self.assertNotIn('credits', res_md.out.lower())

        routes_override = {
            'https://meta.bizyair.ai/v1/user/plan_overview': envelope({
                'wallet': {'recharge_balance': 0, 'gift_balance': 1000},
                'plan': {
                    'effective_level': 30,
                    'effective_display_name': 'Silver',
                    'auto_level': 1,
                    'auto_display_name': 'Basic',
                },
                'next_tier': {'level': 10, 'display_name': 'Iron', 'min_amount_usd_cents': 5000, 'need_recharge_usd_cents': 5000},
            }),
        }
        res_override = run_cli(['plan'], FakeNet(routes_override))
        self.assertEqual(res_override.code, 0, res_override.err)
        self.assertIn('Next auto tier: Iron', res_override.out)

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

    def test_notifications_markdown_shows_unread_breakdown_by_type(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/notifications': envelope({
                'list': [{'id': 1, 'type': 102, 'title': 'Forked your model', 'created_at': '2026-12-24T00:00:00Z'}],
                'total': 1,
            }),
            'https://meta.bizyair.ai/v1/notifications/unread_count': envelope({
                'types': [102, 101, 2, 1],
                'counts': [2, 1, 1, 0],
            }),
        }
        result = run_cli(['notifications'], FakeNet(routes))
        self.assertEqual(result.code, 0, result.err)
        self.assertIn('4 unread (Favorite 2, Like 1, Credits 1)', result.out)
        self.assertNotIn('System 0', result.out)


if __name__ == '__main__':
    unittest.main()
