from __future__ import annotations

import copy
import io
import json
import sys
import tempfile
import unittest
import urllib.request
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FIXTURES, PNG, FakeNet, envelope, load_fixture, run_cli  # noqa: E402
import modelzoo  # noqa: E402

DETAIL = load_fixture('seedream_edit_detail.json')
PRICE = load_fixture('seedream_edit_price.json')
ENDPOINT = 'seedream-5-5-official/image-to-image/edit'


def _wallet_route(balances: list[int | None]):
    it = iter(balances)

    def answer(_method: str, _url: str, _body):
        bal = next(it, None)
        if bal is None:
            return 500, {'message': 'wallet unavailable'}
        return 200, envelope({'gift_balance_amount': bal, 'recharge_balance_amount': 0})

    return answer


class _ImageBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.image = Path(self._tmp.name) / 'a.png'
        self.image.write_bytes(PNG)
        self.base_args = ['modelzoo-run', ENDPOINT, '--param', 'prompt=a cat', '--image', str(self.image)]


class CardTest(_ImageBase):
    def _run(self, *, price=PRICE, detail=DETAIL, estimate: str | None = '53'):
        routes: dict = {
            f'https://meta.bizyair.ai/v1/modelzoo/detail/{ENDPOINT}': detail,
            f'https://pricing.bizyair.ai/v1/modelzoo/price_table/{ENDPOINT}': price,
        }
        if estimate is not None:
            routes[f'https://pricing.bizyair.ai/v1/modelzoo/indicative_price/{ENDPOINT}'] = {'data': {'result': estimate}}
        net = FakeNet(routes)
        result = run_cli(self.base_args, net)
        return result, net

    def test_card_shows_params_and_price(self) -> None:
        result, net = self._run()
        self.assertEqual(result.code, 3, result.err)
        self.assertEqual(net.submits(), [])
        self.assertIn('ByteDance Seedream 5.5 Image to Image Edit', result.out)
        self.assertEqual(result.out.count('PRICE: '), 1)
        self.assertIn('PRICE: {"basis":"estimate","usd":0.053,"usage_based":false}', result.out)
        self.assertIn('`prompt` = a cat (required)', result.out)
        self.assertIn('options: auto / transparent / opaque', result.out)
        self.assertIn('Change a value with `--param name=value`.', result.out)

    def test_usage_based_tables_add_suffix(self) -> None:
        for name in ('gemini-4-0-official__large-language-models', 'bizyair__ark-asr-3b__audio-to-text'):
            price = json.loads((FIXTURES / 'prices' / f'{name}.json').read_text(encoding='utf-8'))['price']
            result, _ = self._run(price=envelope(price))
            self.assertEqual(result.code, 3, result.err)
            self.assertIn('"usage_based":true', result.out, name)

    def test_estimate_failure_falls_back_to_price_table(self) -> None:
        result, _ = self._run(estimate=None)
        self.assertEqual(result.code, 3, result.err)
        self.assertIn('"basis":"price_table"', result.out)
        self.assertIn('{"when":"pixels <= 2610000","usd":0.025}', result.out)

    def test_both_failures_print_unknown(self) -> None:
        result, net = self._run(price=(500, {'message': 'boom'}), estimate=None)
        self.assertEqual(result.code, 3, result.err)
        self.assertEqual(net.submits(), [])
        self.assertIn('**Parameters**', result.out)
        self.assertIn('PRICE: {"basis":"unknown"}', result.out)

    def test_optional_field_without_default_is_listed(self) -> None:
        detail = copy.deepcopy(DETAIL)
        detail['data']['input_params'].append({'field_name': 'seed', 'field_label': 'Seed', 'field_tooltip': 'Random seed', 'sort': 40})
        result, _ = self._run(detail=detail)
        self.assertEqual(result.code, 3, result.err)
        self.assertIn('`seed` = (not set) — Random seed', result.out)

    def test_confirm_run_skips_price(self) -> None:
        routes = {
            f'https://meta.bizyair.ai/v1/modelzoo/detail/{ENDPOINT}': DETAIL,
            'https://api.bizyair.ai/v1/wallet': (500, {'message': 'down'}),
            f'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/{ENDPOINT}': (200, {}),
        }
        net = FakeNet(routes)
        result = run_cli([*self.base_args, '--confirm-run'], net)
        self.assertEqual(result.code, 1)
        self.assertFalse(any('/price_table/' in u or '/indicative_price/' in u for u in net.urls()))


class SummaryTest(_ImageBase):
    def _result(self, final: dict, balances: list[int | None], *, extra_patches=()):
        routes = {
            f'https://meta.bizyair.ai/v1/modelzoo/detail/{ENDPOINT}': DETAIL,
            'https://api.bizyair.ai/v1/wallet': _wallet_route(balances),
            f'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/{ENDPOINT}': envelope({'request_id': 'r1'}),
            'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/r1': envelope(final),
        }
        result = run_cli([*self.base_args, '--confirm-run'], FakeNet(routes), patches=extra_patches)
        self.assertEqual(result.out.count('RESULT: '), 1, result.out + result.err)
        facts = json.loads(result.out[result.out.index('RESULT: ') + 8:].splitlines()[0])
        return result.code, facts

    def test_success_summary(self) -> None:
        code, facts = self._result({'status': 'Success', 'cost_times': {'total_cost_time': 7432}, 'outputs': {}}, [67, 64])
        self.assertEqual(code, 0)
        self.assertEqual(facts['model'], 'ByteDance Seedream 5.5 Image to Image Edit')
        self.assertEqual((facts['id'], facts['seconds'], facts['balance_change_usd']), (ENDPOINT, 7.4, -0.003))

    def test_failure_unchanged_balance(self) -> None:
        final = {'status': 'Failed', 'message': 'bad input', 'error_code': 'E42', 'cost_times': {'total_cost_time': 2000}}
        code, facts = self._result(final, [68, 68])
        self.assertEqual(code, 1)
        self.assertEqual((facts['message'], facts['error_code'], facts['balance_change_usd']), ('bad input', 'E42', 0))

    def test_failure_balance_unreadable(self) -> None:
        code, facts = self._result({'status': 'Failed', 'message': 'x', 'error_code': 1}, [68, None])
        self.assertEqual(code, 1)
        self.assertNotIn('balance_change_usd', facts)
        self.assertEqual(facts['notes'], ['balance_unreadable'])

    def test_timeout_flags_a_possible_later_charge(self) -> None:
        code, facts = self._result(
            {'status': 'Running'},
            [68, 68],
            extra_patches=(mock.patch.object(modelzoo, 'MAX_POLL_SECONDS', 0),),
        )
        self.assertEqual(code, 1)
        self.assertEqual(facts['notes'], ['timeout_may_still_charge'])
        self.assertIn('posted later', facts['balance_note'])

    def test_failure_without_error_code(self) -> None:
        code, facts = self._result({'status': 'Failed', 'message': 'Server error', 'cost_times': {'total_cost_time': 1000}}, [68, 68])
        self.assertEqual(code, 1)
        self.assertNotIn('error_code', facts)


class PollTest(unittest.TestCase):
    def test_sleep_schedule(self) -> None:
        clock = [0.0]
        sleeps = []
        polls = [0]

        def sleep(n: float) -> None:
            sleeps.append(n)
            clock[0] += n

        def status_answer(_method: str, _url: str, _body):
            polls[0] += 1
            return envelope({'status': 'Success' if polls[0] > 40 else 'Running'})

        net = FakeNet({'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/r': status_answer})
        with mock.patch.object(urllib.request, 'urlopen', side_effect=net), \
                mock.patch.object(modelzoo.time, 'sleep', sleep), \
                mock.patch.object(modelzoo.time, 'time', lambda: clock[0]), \
                redirect_stderr(io.StringIO()):
            result = modelzoo.poll_until_done('k', 'r')
        self.assertEqual(result['status'], 'Success')
        self.assertEqual(sleeps[:15], [1] * 15)
        self.assertEqual(sleeps[15:38], [2] * 23)
        self.assertEqual(sleeps[38:], [5, 5])


class ModelzooStatusDownloadTest(unittest.TestCase):
    URL = 'https://storage.bizyair.ai/outputs/a.png'

    def _status(self, rest: list[str], *, status: str = 'Success'):
        with tempfile.TemporaryDirectory() as tmp:
            argv = ['modelzoo-status', *[tmp if a == 'DIR' else a for a in rest]]
            routes = {
                'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/r1': envelope({
                    'request_id': 'r1', 'status': status, 'outputs': {'images': [self.URL]},
                }),
                self.URL: (200, PNG),
            }
            net = FakeNet(routes)
            result = run_cli(argv, net)
            data = json.loads(result.out)
            fetched = [u for _m, u, _b in net.requests if u == self.URL]
            manifest_exists = bool(data.get('manifest_path') and Path(data['manifest_path']).exists())
            saved_parents = [Path(p).parent for p in data.get('saved_files') or []]
            expected_parent = Path(tmp).resolve() / 'r1'
        return result.code, data, fetched, manifest_exists, saved_parents, expected_parent

    def test_output_downloads_success(self) -> None:
        code, _data, fetched, manifest_exists, saved_parents, expected_parent = self._status(['r1', '-o', 'DIR'])
        self.assertEqual((code, fetched), (0, [self.URL]))
        self.assertEqual(saved_parents, [expected_parent])
        self.assertTrue(manifest_exists)

    def test_without_output_downloads_nothing(self) -> None:
        code, data, fetched, *_ = self._status(['r1'])
        self.assertEqual((code, fetched), (0, []))
        self.assertNotIn('saved_files', data)

    def test_unfinished_task_downloads_nothing(self) -> None:
        code, _data, fetched, *_ = self._status(['r1', '-o', 'DIR'], status='Running')
        self.assertEqual((code, fetched), (0, []))

    def test_option_before_id_still_finds_the_id(self) -> None:
        code, _data, fetched, *_ = self._status(['-o', 'DIR', 'r1'])
        self.assertEqual((code, fetched), (0, [self.URL]))


if __name__ == '__main__':
    unittest.main()
