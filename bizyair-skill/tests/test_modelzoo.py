from __future__ import annotations

import copy
import json
import re
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import (  # noqa: E402
    BG,
    FIXTURES,
    KLING,
    PNG,
    FakeNet,
    envelope,
    extract_quote_id,
    fact_line,
    issues_of,
    oss_upload_routes,
    load_fixture,
    modelzoo_routes,
    run_cli,
    run_quoted,
)

DETAIL = load_fixture('seedream_edit_detail.json')
PRICE = load_fixture('seedream_edit_price.json')
ENDPOINT = 'seedream-5-5-official/image-to-image/edit'
EXAMPLE_BG = 'https://storage.bizyair.ai/inputs/KqlpMfqBlrUEoO7jOMHv4ywC2KQbklVp.jpg'
HAN = re.compile(r'[\u4e00-\u9fff]')


def _wallet_route(balances: list[int | None]):
    it = iter(balances)

    def answer(_method: str, _url: str, _body):
        bal = next(it, None)
        if bal is None:
            return 500, {'message': 'wallet unavailable'}
        return 200, envelope({'gift_balance_amount': bal, 'recharge_balance_amount': 0})

    return answer


def _oss_upload_routes(public_url: str) -> list:
    return [
        (lambda m, u: m == 'GET' and '/upload/token' in u, (200, envelope({
            'file': {'object_key': 'inputs/test.bin', 'access_key_id': 'ak', 'access_key_secret': 'sk', 'security_token': 'sts'},
            'storage': {'bucket': 'bk', 'endpoint': 'oss.test'},
        }))),
        (lambda m, u: m == 'PUT' and 'oss.test' in u, (200, b'')),
        (lambda m, u: m == 'POST' and '/input_resource/commit' in u, (200, envelope({'url': public_url}))),
    ]


class MenuContractTest(unittest.TestCase):
    def test_image_and_video_menu_json_contracts(self) -> None:
        cases = (
            ('image-menu', 'image', ['1', '2', '3', '4', '5']),
            ('video-menu', 'video', ['v1', 'v2', 'v3', 'v4', 'v5']),
        )
        for cmd, menu_type, scene_numbers in cases:
            with self.subTest(cmd=cmd):
                res = run_cli([cmd, '--reply-format', 'json'], FakeNet())
                self.assertEqual(res.code, 0, res.err)
                payload = json.loads(res.out)
                self.assertEqual(payload['menu_type'], menu_type)
                self.assertFalse(HAN.search(res.out))
                options = payload['options']
                self.assertEqual(len(options), 7)
                models = [opt for opt in options if opt.get('type') == 'model']
                self.assertEqual([opt.get('scene_number') for opt in models], scene_numbers)
                self.assertTrue(all(opt.get('endpoint') for opt in models), models)
                self.assertEqual(options[5].get('type'), 'modelzoo_search')
                self.assertEqual(options[6].get('type'), 'ai_app_search')


class CapabilityPickerTest(unittest.TestCase):
    def _item(self, endpoint: str, name: str, category: str = 'Image to Image') -> dict:
        return {'endpoint': endpoint, 'display_name': name, 'category': category, 'description': name}

    def test_dedicated_background_remover_and_outpaint_rank_first(self) -> None:
        general = self._item('seedream-5-0-flash-official/image-to-image/edit', 'Seedream Edit')
        remover = self._item('bizyair/image-tools/background-remover', 'Background Remover', 'Image Tools')
        outpaint = self._item('bizyair/image-tools/outpaint', 'Outpaint', 'Image Tools')

        def list_answer(_method: str, url: str, _body):
            kw = (urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get('keyword') or [''])[0].lower()
            if 'background' in kw:
                items = [general, remover]
            elif 'outpaint' in kw:
                items = [general, outpaint]
            else:
                items = [general]
            return envelope({'list': items, 'total': len(items)})

        res_bg = run_cli(
            ['pick-modelzoo-image', 'remove background, keep the sofa', '--limit', '5', '--reply-format', 'json'],
            FakeNet({'https://meta.bizyair.ai/v1/modelzoo/list': list_answer}),
        )
        self.assertEqual(res_bg.code, 0, res_bg.err)
        p_bg = json.loads(res_bg.out)
        self.assertEqual(p_bg['capability'], 'background_removal')
        self.assertEqual(p_bg['fallback_policy'], 'do_not_search_apps')
        self.assertEqual(p_bg['candidates'][0]['endpoint'], 'bizyair/image-tools/background-remover')
        self.assertEqual(p_bg['candidates'][0]['match_quality'], 'dedicated')
        self.assertFalse(p_bg['candidates'][0]['prompt_required'])
        self.assertFalse(p_bg['fallback_used'])

        res_out = run_cli(
            ['pick-modelzoo-image', 'outpaint 16:9', '--limit', '5', '--reply-format', 'json'],
            FakeNet({'https://meta.bizyair.ai/v1/modelzoo/list': list_answer}),
        )
        self.assertEqual(res_out.code, 0, res_out.err)
        p_out = json.loads(res_out.out)
        self.assertEqual(p_out['capability'], 'outpaint')
        self.assertEqual(p_out['candidates'][0]['endpoint'], 'bizyair/image-tools/outpaint')

        res_edit = run_cli(
            ['pick-modelzoo-image', 'change background', '--limit', '5', '--reply-format', 'json'],
            FakeNet({'https://meta.bizyair.ai/v1/modelzoo/list': list_answer}),
        )
        self.assertEqual(res_edit.code, 0, res_edit.err)
        self.assertEqual(json.loads(res_edit.out)['capability'], 'image_edit')

    def test_general_edit_fallback_exposes_suggested_prompt_and_policy(self) -> None:
        general = self._item('seedream-5-0-flash-official/image-to-image/edit', 'Seedream Edit')
        net = FakeNet({'https://meta.bizyair.ai/v1/modelzoo/list': envelope({'list': [general], 'total': 1})})
        result = run_cli(['pick-modelzoo-image', 'remove background', '--limit', '5', '--reply-format', 'json'], net)
        self.assertEqual(result.code, 0, result.err)
        payload = json.loads(result.out)
        self.assertTrue(payload['suggested_prompt'])
        self.assertTrue(payload['fallback_used'])
        self.assertEqual(payload['fallback_policy'], 'do_not_search_apps')
        self.assertEqual(payload['candidates'][0]['match_quality'], 'general')
        self.assertTrue(payload['candidates'][0]['prompt_required'])


class ListDetailPriceTest(unittest.TestCase):
    def test_modelzoo_list_category_and_min_price_usd(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/modelzoo/list': envelope({
                'total': 1,
                'list': [{'endpoint': 'bizyair/qwen3tts/text-to-speech', 'display_name': 'Qwen3 TTS', 'category': 'Text to Speech', 'min_credits': 10}],
            }),
        }
        net_md = FakeNet(routes)
        res_md = run_cli(['modelzoo-list', '--category', 'Text to Speech'], net_md)
        self.assertEqual(res_md.code, 0, res_md.err)
        self.assertEqual(net_md.requests[0][2]['categories'], ['Text to Speech'])
        self.assertIn('$0.010', res_md.out)

        res_json = run_cli(['modelzoo-list', '--category', 'Text to Speech', '--reply-format', 'json'], FakeNet(routes))
        self.assertEqual(res_json.code, 0, res_json.err)
        payload = json.loads(res_json.out)
        self.assertEqual(payload['categories'], ['Text to Speech'])
        self.assertEqual(payload['results'][0]['min_price_usd'], '$0.010')

    def test_modelzoo_price_subcent_floor_and_detail_failure_stop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pic = Path(tmp) / 'a.png'
            pic.write_bytes(PNG)
            card = run_cli(['modelzoo-run', BG, '--image', str(pic)], FakeNet(modelzoo_routes((BG,))))
            price = run_cli(['modelzoo-price', BG], FakeNet(modelzoo_routes((BG,))))
        self.assertEqual(card.code, 3, card.err)
        self.assertEqual(price.code, 0, price.err)
        self.assertIn('0.001', price.out)
        expected = {'basis': 'price_table', 'tables': [{'name': 'Output', 'unit': 'call', 'tiers': [{'usd': 0.001}]}]}
        self.assertEqual(fact_line(card.out, 'PRICE'), expected)
        self.assertEqual(fact_line(price.out, 'PRICE'), expected)

        routes_500 = {
            f'https://pricing.bizyair.ai/v1/modelzoo/price_table/{BG}': envelope({'price_tables': []}),
            f'https://meta.bizyair.ai/v1/modelzoo/detail/{BG}': (500, {'message': 'boom'}),
        }
        res_500 = run_cli(['modelzoo-price', BG], FakeNet(routes_500))
        self.assertEqual(res_500.code, 1)
        self.assertIn('REMOTE_REQUEST_FAILED', res_500.err)

    def test_json_only_read_commands_accept_json_and_reject_markdown(self) -> None:
        routes = modelzoo_routes((BG,))
        routes['https://api.bizyair.ai/v1/modelzoo/tasks/openapi/r1'] = envelope({'request_id': 'r1', 'status': 'Success', 'outputs': {}})
        routes['https://meta.bizyair.ai/v1/webapp/57883/detail'] = envelope({'id': 57883, 'name': 'App', 'input_nodes': []})
        for argv in (
            ['modelzoo-detail', BG, '--reply-format', 'json'],
            ['modelzoo-status', 'r1', '--reply-format', 'json'],
            ['info', '57883', '--reply-format', 'json'],
        ):
            with self.subTest(argv=argv):
                res = run_cli(argv, FakeNet(routes))
                self.assertEqual(res.code, 0, res.err)
                json.loads(res.out)

        bad = run_cli(['modelzoo-detail', BG, '--reply-format', 'markdown'], FakeNet(routes))
        self.assertEqual(bad.code, 2)


class ModelZooValidationAndMediaTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        for name in ('a.png', 'b.png', 'local.png'):
            (self.dir / name).write_bytes(PNG)
        (self.dir / 'clip.mp3').write_bytes(b'ID3')

    def test_media_validation_rules(self) -> None:
        for argv, expected_err in (
            (['modelzoo-run', BG], 'SAMPLE_MEDIA_URL'),
            (['modelzoo-run', BG, '--param', f'image_urls={EXAMPLE_BG}'], 'SAMPLE_MEDIA_URL'),
            (['modelzoo-run', KLING, '--param', 'prompt=x', '--image', str(self.dir / 'a.png'), '--image', str(self.dir / 'b.png')], 'TOO_MANY_MEDIA'),
            (['modelzoo-run', KLING, '--param', 'prompt=x', '--param', 'last_frame_url=./local.png'], 'LOCAL_PATH_IN_URL_FIELD'),
            (['modelzoo-run', BG, '--param', 'image_urls=[]'], 'MISSING_REQUIRED'),
        ):
            with self.subTest(argv=argv):
                net = FakeNet(modelzoo_routes())
                res = run_cli(argv, net, cwd=str(self.dir))
                self.assertEqual(res.code, 2, res.err)
                self.assertEqual(net.submits(), [])
                self.assertIn(expected_err, [i['error'] for i in issues_of(res) or []])

    def test_image_url_flag_and_optional_media_clearing(self) -> None:
        routes_url = {
            f'https://meta.bizyair.ai/v1/modelzoo/detail/{BG}': {
                'data': {'input_params': [{'field_name': 'image_urls', 'field_type': 'images', 'required': True}]},
            },
        }
        res_url = run_cli(['modelzoo-run', BG, '--image-url', 'https://example.com/a.png'], FakeNet(routes_url))
        self.assertEqual(res_url.code, 3, res_url.err)
        self.assertIn('https://example.com/a.png', res_url.out)

        tts = 'bizyair/index-tts/text-to-speech'
        routes_tts = {
            f'https://meta.bizyair.ai/v1/modelzoo/detail/{tts}': envelope({
                'display_name': 'Index TTS',
                'input_params': [
                    {'field_name': 'input', 'field_label': 'Input', 'field_type': 'customtext', 'required': True, 'sort': 1},
                    {'field_name': 'ref_audios', 'field_label': 'Ref Audios', 'field_type': 'audios', 'required': False,
                     'field_value': ['https://example.test/demo.wav'], 'sort': 2},
                ],
            }),
        }
        for clear_val in ('', '[]'):
            with self.subTest(clear_val=clear_val):
                res = run_cli(['modelzoo-run', tts, '--param', 'input=hello', '--param', f'ref_audios={clear_val}'], FakeNet(routes_tts))
                self.assertEqual(res.code, 3, res.err)
                self.assertNotIn('https://example.test/demo.wav', res.out)

    def test_local_media_always_uploads_via_oss(self) -> None:
        detail = load_fixture('bugs', 'runs', 'detail_kling-4-0-official_reference-to-video.json')
        for param in detail.get('data', detail)['input_params']:
            if param['field_name'] == 'first_frame_url':
                param['field_options']['max_upload_num'] = 3

        def _kling_routes(extra: list = ()):
            base = [
                (lambda _m, u: u.split('?')[0] == f'https://meta.bizyair.ai/v1/modelzoo/detail/{KLING}', (200, {'data': detail})),
                (lambda m, u: m == 'POST' and u.split('?')[0] == f'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/{KLING}', (200, {'data': {'request_id': 'req-k1'}})),
                (lambda _m, u: u.split('?')[0] == 'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/req-k1', (200, {'data': {'request_id': 'req-k1', 'status': 'Success', 'outputs': {}}})),
                (lambda _m, u: u.split('?')[0] == 'https://api.bizyair.ai/v1/wallet', (200, envelope({'recharge_balance_amount': 1000, 'gift_balance_amount': 0}))),
            ]
            return base + list(extra)

        net_small = FakeNet(_kling_routes(_oss_upload_routes('https://storage.bizyair.ai/a.png')))
        res_small = run_quoted(['modelzoo-run', KLING, '--param', 'prompt=x', '--image', str(self.dir / 'a.png')], net_small)
        self.assertEqual(res_small.code, 0, res_small.err)
        self.assertEqual(net_small.submits()[0][2]['first_frame_url'][0], 'https://storage.bizyair.ai/a.png')
        self.assertTrue(any(m == 'PUT' and 'oss.test' in u for m, u, _ in net_small.requests))
        self.assertNotIn('data:image/', json.dumps(net_small.submits()[0][2]))

        tts = 'bizyair/index-tts/text-to-speech'
        audio_routes = [
            (lambda _m, u: u.split('?')[0] == f'https://meta.bizyair.ai/v1/modelzoo/detail/{tts}', (200, envelope({
                'display_name': 'Index TTS',
                'input_params': [
                    {'field_name': 'input', 'field_type': 'string', 'required': True},
                    {'field_name': 'audio_url', 'field_type': 'audios', 'required': True},
                ],
            }))),
            (lambda m, u: m == 'POST' and u.split('?')[0] == f'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/{tts}', (200, {'data': {'request_id': 'req-a1'}})),
            (lambda _m, u: u.split('?')[0] == 'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/req-a1', (200, {'data': {'request_id': 'req-a1', 'status': 'Success', 'outputs': {}}})),
            (lambda _m, u: u.split('?')[0] == 'https://api.bizyair.ai/v1/wallet', (200, envelope({'recharge_balance_amount': 1000, 'gift_balance_amount': 0}))),
            *_oss_upload_routes('https://storage.bizyair.ai/a.mp3'),
        ]
        net_audio = FakeNet(audio_routes)
        res_audio = run_quoted(['modelzoo-run', tts, '--param', 'input=hi', '--audio', str(self.dir / 'clip.mp3')], net_audio)
        self.assertEqual(res_audio.code, 0, res_audio.err)
        self.assertEqual(net_audio.submits()[0][2]['audio_url'], ['https://storage.bizyair.ai/a.mp3'])
        self.assertTrue(any(m == 'PUT' and 'oss.test' in u for m, u, _ in net_audio.requests))


class ModelZooCardSummaryAndStatusTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.image = self.dir / 'cat.png'
        self.image.write_bytes(PNG)
        self.base_args = ['modelzoo-run', ENDPOINT, '--param', 'prompt=sunny cat', '--image', str(self.image)]

    def _card(self, *, price=PRICE, detail=DETAIL, estimate: str | None = '53'):
        routes: dict = {
            f'https://meta.bizyair.ai/v1/modelzoo/detail/{ENDPOINT}': detail,
            f'https://pricing.bizyair.ai/v1/modelzoo/price_table/{ENDPOINT}': price,
        }
        if estimate is not None:
            routes[f'https://pricing.bizyair.ai/v1/modelzoo/indicative_price/{ENDPOINT}'] = {'data': {'result': estimate}}
        net = FakeNet(routes)
        return run_cli(self.base_args, net), net

    def test_confirmation_card_and_price_basis_fallbacks(self) -> None:
        res_est, net_est = self._card()
        self.assertEqual(res_est.code, 3, res_est.err)
        self.assertEqual(net_est.submits(), [])
        self.assertIn('ByteDance Seedream 5.5 Image to Image Edit', res_est.out)
        self.assertIn(str(self.image), res_est.out)
        quotes = [json.dumps(b) for _, u, b in net_est.requests if '/indicative_price/' in u]
        self.assertEqual(len(quotes), 1)
        self.assertIn('<local file>', quotes[0])
        self.assertNotIn(str(self.dir), quotes[0])
        self.assertIsNotNone(extract_quote_id(res_est.out))
        self.assertEqual(fact_line(res_est.out, 'PRICE'), {'basis': 'estimate', 'usd': 0.053, 'usage_based': False})

        for name in ('gemini-4-0-official__large-language-models', 'bizyair__ark-asr-3b__audio-to-text'):
            price_data = json.loads((FIXTURES / 'prices' / f'{name}.json').read_text(encoding='utf-8'))['price']
            res_u, _ = self._card(price=envelope(price_data))
            self.assertEqual(res_u.code, 3, res_u.err)
            self.assertTrue(fact_line(res_u.out, 'PRICE')['usage_based'], name)

        res_tbl, _ = self._card(estimate=None)
        self.assertEqual(res_tbl.code, 3, res_tbl.err)
        tbl_price = fact_line(res_tbl.out, 'PRICE')
        self.assertEqual(tbl_price['basis'], 'price_table')
        self.assertEqual(tbl_price['tables'][1]['tiers'][0], {'when': 'pixels <= 2610000', 'usd': 0.025})

        res_unk, net_unk = self._card(price=(500, {'message': 'boom'}), estimate=None)
        self.assertEqual(res_unk.code, 3, res_unk.err)
        self.assertEqual(net_unk.submits(), [])
        self.assertEqual(fact_line(res_unk.out, 'PRICE'), {'basis': 'unknown'})

        detail_opt = copy.deepcopy(DETAIL)
        detail_opt['data']['input_params'].append({'field_name': 'seed', 'field_label': 'Seed', 'field_tooltip': 'Random seed', 'sort': 40})
        res_opt, _ = self._card(detail=detail_opt)
        self.assertEqual(res_opt.code, 3, res_opt.err)
        self.assertIn('seed', res_opt.out)

        net_submit = FakeNet({
            **oss_upload_routes(),
            f'https://meta.bizyair.ai/v1/modelzoo/detail/{ENDPOINT}': DETAIL,
            f'https://pricing.bizyair.ai/v1/modelzoo/indicative_price/{ENDPOINT}': {'data': {'result': '53'}},
            'https://api.bizyair.ai/v1/wallet': (500, {'message': 'down'}),
            f'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/{ENDPOINT}': (200, {}),
        })
        net_quote = FakeNet({
            f'https://meta.bizyair.ai/v1/modelzoo/detail/{ENDPOINT}': DETAIL,
            f'https://pricing.bizyair.ai/v1/modelzoo/price_table/{ENDPOINT}': PRICE,
            f'https://pricing.bizyair.ai/v1/modelzoo/indicative_price/{ENDPOINT}': {'data': {'result': '53'}},
        })
        res_confirm = run_quoted(self.base_args, net_quote, submit_net=net_submit)
        self.assertEqual(res_confirm.code, 1)
        self.assertFalse(any('/price_table/' in u for u in net_submit.urls()))

    def test_post_run_result_facts_and_summary_card(self) -> None:
        def _exec(final: dict, balances: list[int | None], *, extra_args: list[str] = (), extra_patches=(), estimate: str | None = None):
            routes = {
                **oss_upload_routes(),
                f'https://meta.bizyair.ai/v1/modelzoo/detail/{ENDPOINT}': DETAIL,
                'https://api.bizyair.ai/v1/wallet': _wallet_route(balances),
                f'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/{ENDPOINT}': envelope({'request_id': 'req-mz-1'}),
                'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/req-mz-1': envelope(final),
                'https://files.test/out.png': (200, PNG),
            }
            if estimate is not None:
                routes[f'https://pricing.bizyair.ai/v1/modelzoo/indicative_price/{ENDPOINT}'] = {'data': {'result': estimate}}
            return run_quoted([*self.base_args, *extra_args], FakeNet(routes), submit_patches=extra_patches)

        out_dir = self.dir / 'out'
        res_ok = _exec(
            {'status': 'Success', 'cost_times': {'total_cost_time': 7432}, 'outputs': {'images': ['https://files.test/out.png']}},
            [67, 64],
            extra_args=['-o', str(out_dir)],
            estimate='3',
        )
        self.assertEqual(res_ok.code, 0, res_ok.err)
        ok_facts = fact_line(res_ok.out, 'RESULT')
        self.assertEqual(ok_facts['model'], 'ByteDance Seedream 5.5 Image to Image Edit')
        self.assertEqual((ok_facts['id'], ok_facts['seconds'], ok_facts['quoted_usd'], ok_facts['balance_change_usd'], ok_facts['balance_usd']), (ENDPOINT, 7.4, 0.003, -0.003, 0.064))
        self.assertTrue(ok_facts['balance_note'])
        self.assertNotIn('next', ok_facts)

        card = res_ok.out[res_ok.out.rindex('**Run summary'):]
        for token in (ENDPOINT, 'sunny cat', 'cat.png', '7.4s', '$0.003 (balance $0.064)', 'https://files.test/out.png'):
            self.assertIn(token, card)
        self.assertNotIn('wallet change', card)
        non_output = '\n'.join(line for line in card.splitlines() if not line.startswith('- Output:'))
        self.assertNotIn('req-mz-1', non_output)
        self.assertNotIn('request_id', card.lower())
        self.assertNotIn('data:image/', card)
        self.assertNotIn('credits', card.lower())

        res_conc = _exec(
            {'status': 'Success', 'cost_times': {'total_cost_time': 14000}, 'outputs': {'images': ['https://files.test/out.png']}},
            [100, 40],
            extra_args=['-o', str(self.dir / 'out-conc')],
            estimate='25',
        )
        self.assertEqual(res_conc.code, 0, res_conc.err)
        conc_facts = fact_line(res_conc.out, 'RESULT')
        self.assertEqual((conc_facts['quoted_usd'], conc_facts['balance_change_usd'], conc_facts['balance_usd']), (0.025, -0.06, 0.04))
        conc_card = res_conc.out[res_conc.out.rindex('**Run summary'):]
        self.assertIn('quoted $0.025 · wallet change -$0.060 (balance $0.040)', conc_card)

        # On a failed run during concurrent wallet charges, omit global balance deltas and report only the current balance.
        res_fail = _exec({'status': 'Failed', 'message': 'bad input', 'error_code': 'E42', 'cost_times': {'total_cost_time': 2000}}, [68, 33], estimate='25')
        self.assertEqual(res_fail.code, 1)
        f_fail = fact_line(res_fail.out, 'RESULT')
        self.assertEqual((f_fail['message'], f_fail['error_code'], f_fail['balance_usd']), ('bad input', 'E42', 0.033))
        for omitted in ('balance_change_usd', 'balance_before_usd', 'balance_note', 'quoted_usd'):
            self.assertNotIn(omitted, f_fail)

        res_no_code = _exec({'status': 'Failed', 'message': 'Server error', 'cost_times': {'total_cost_time': 1000}}, [68, 68])
        self.assertEqual(res_no_code.code, 1)
        self.assertNotIn('error_code', fact_line(res_no_code.out, 'RESULT'))

        res_unreadable = _exec({'status': 'Failed', 'message': 'x', 'error_code': 1}, [68, None])
        self.assertEqual(res_unreadable.code, 1)
        f_unr = fact_line(res_unreadable.out, 'RESULT')
        self.assertNotIn('balance_change_usd', f_unr)
        self.assertEqual(f_unr['notes'], ['balance_unreadable'])

        res_timeout = _exec({'status': 'Running'}, [68, 33], extra_patches=(mock.patch('modelzoo.MAX_POLL_SECONDS', 0),), estimate='25')
        self.assertEqual(res_timeout.code, 1)
        f_to = fact_line(res_timeout.out, 'RESULT')
        self.assertEqual(f_to['notes'], ['timeout_may_still_charge'])
        self.assertEqual(f_to['balance_usd'], 0.033)
        self.assertNotIn('balance_change_usd', f_to)
        self.assertIn('modelzoo-status', f_to.get('next', ''))

    def test_modelzoo_status_target_validation_and_download_behavior(self) -> None:
        net_bad = FakeNet()
        res_bad = run_cli(['modelzoo-status', 'https://x.test/tasks/abc'], net_bad)
        self.assertEqual(res_bad.code, 2, res_bad.err)
        self.assertIn('INVALID_TARGET', res_bad.err)
        self.assertEqual(net_bad.requests, [])

        img_url = 'https://storage.bizyair.ai/outputs/a.png'

        def _status(rest: list[str], *, status: str = 'Success'):
            with tempfile.TemporaryDirectory() as tmp:
                argv = ['modelzoo-status', *[tmp if a == 'DIR' else a for a in rest]]
                net = FakeNet({
                    'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/r1': envelope({'request_id': 'r1', 'status': status, 'outputs': {'images': [img_url]}}),
                    img_url: (200, PNG),
                })
                res = run_cli(argv, net)
                data = json.loads(res.out)
                fetched = [u for _m, u, _b in net.requests if u == img_url]
                saved_parents = [Path(p).parent for p in data.get('saved_files') or []]
                expected_parent = Path(tmp).resolve() / 'r1'
                manifest_exists = bool(data.get('manifest_path') and Path(data['manifest_path']).exists())
            return res.code, data, fetched, manifest_exists, saved_parents, expected_parent

        code, _d, fetched, manifest_ok, parents, exp = _status(['r1', '-o', 'DIR'])
        self.assertEqual((code, fetched), (0, [img_url]))
        self.assertEqual(parents, [exp])
        self.assertTrue(manifest_ok)

        code2, data2, fetched2, *_ = _status(['r1'])
        self.assertEqual((code2, fetched2), (0, []))
        self.assertNotIn('saved_files', data2)

        code3, _d3, fetched3, *_ = _status(['r1', '-o', 'DIR'], status='Running')
        self.assertEqual((code3, fetched3), (0, []))

        code4, _d4, fetched4, *_ = _status(['-o', 'DIR', 'r1'])
        self.assertEqual((code4, fetched4), (0, [img_url]))


if __name__ == '__main__':
    unittest.main()
