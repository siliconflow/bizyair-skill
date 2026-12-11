from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import BG, KLING, PNG, ROOT, FakeNet, envelope, load_fixture, modelzoo_routes, run_cli  # noqa: E402
import cli  # noqa: E402
import run_report  # noqa: E402

EXAMPLE_BG = 'https://storage.bizyair.ai/inputs/KqlpMfqBlrUEoO7jOMHv4ywC2KQbklVp.jpg'


class ModelZooRunRulesTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        for name in ('a.png', 'b.png'):
            (self.dir / name).write_bytes(PNG)

    def test_card_refuses_required_field_still_holding_example(self) -> None:
        net = FakeNet(modelzoo_routes())
        result = run_cli(['modelzoo-run', BG], net)
        self.assertEqual(result.code, 2, result.err)
        self.assertEqual([issue['param'] for issue in json.loads(result.err)['issues']], ['image_urls'])

    def test_card_shows_local_image_and_exits_3_for_confirmation(self) -> None:
        net = FakeNet(modelzoo_routes())
        result = run_cli(['modelzoo-run', BG, '--image', str(self.dir / 'a.png')], net)
        self.assertEqual(result.code, 3, result.err)
        self.assertIn(f'<local file: {self.dir / "a.png"}>', result.out)
        self.assertNotIn(EXAMPLE_BG, result.out)
        self.assertEqual(net.submits(), [])

    def test_param_equal_to_example_url_is_rejected(self) -> None:
        net = FakeNet(modelzoo_routes())
        result = run_cli(['modelzoo-run', BG, '--param', f'image_urls={EXAMPLE_BG}', '--confirm-run'], net)
        self.assertEqual(result.code, 2, result.err)
        self.assertIn('SAMPLE_MEDIA_URL', result.err)
        self.assertEqual(net.submits(), [])

    def test_too_many_images_names_field_and_limit(self) -> None:
        net = FakeNet(modelzoo_routes())
        result = run_cli(
            ['modelzoo-run', KLING, '--param', 'prompt=x', '--image', str(self.dir / 'a.png'), '--image', str(self.dir / 'b.png')],
            net,
        )
        self.assertEqual(result.code, 2, result.err)
        self.assertIn('first_frame_url', result.err)
        self.assertIn('at most 1', result.err)

    def test_local_path_in_url_field_exits_2(self) -> None:
        net = FakeNet(modelzoo_routes())
        result = run_cli(['modelzoo-run', KLING, '--param', 'prompt=x', '--param', 'last_frame_url=./z.png'], net)
        self.assertEqual(result.code, 2, result.err)
        self.assertIn('LOCAL_PATH_IN_URL_FIELD', result.err)

    def test_small_image_in_auto_mode_submits_inline_base64_without_oss(self) -> None:
        routes = modelzoo_routes()
        detail = load_fixture('bugs', 'runs', 'detail_kling-4-0-official_reference-to-video.json')
        for param in detail.get('data', detail)['input_params']:
            if param['field_name'] == 'first_frame_url':
                param['field_options']['max_upload_num'] = 3
        routes[f'https://meta.bizyair.ai/v1/modelzoo/detail/{KLING}'] = {'data': detail}
        routes[f'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/{KLING}'] = {'data': {'request_id': 'req-k1'}}
        routes['https://api.bizyair.ai/v1/modelzoo/tasks/openapi/req-k1'] = {
            'data': {'request_id': 'req-k1', 'status': 'Success', 'outputs': {'videos': []}},
        }
        routes['https://api.bizyair.ai/v1/wallet'] = {'code': 20000, 'data': {'recharge_balance_amount': 1000, 'gift_balance_amount': 0}}
        net = FakeNet(routes)
        result = run_cli(
            ['modelzoo-run', KLING, '--param', 'prompt=x', '--image', str(self.dir / 'a.png'), '--confirm-run'],
            net,
        )
        self.assertEqual(result.code, 0, result.err)
        submits = net.submits()
        self.assertEqual(len(submits), 1)
        frames = submits[0][2].get('first_frame_url')
        self.assertEqual(len(frames), 1)
        self.assertTrue(frames[0].startswith('data:image/png;base64,'))
        self.assertFalse(any('/upload/token' in url for url in net.urls()))

    def test_timeout_result_names_status_command(self) -> None:
        facts = run_report.result_facts(status='Timeout', model='m', id='e', request_id='rid', next='modelzoo-status rid -o <dir>')
        self.assertEqual(facts['next'], 'modelzoo-status rid -o <dir>')
        self.assertNotIn('next', run_report.result_facts(status='Success', model='m', id='e', request_id='rid', next='x'))

    def test_link_as_request_id_exits_2_without_request(self) -> None:
        net = FakeNet()
        result = run_cli(['modelzoo-status', 'https://x.test/tasks/abc'], net)
        self.assertEqual(result.code, 2, result.err)
        self.assertIn('INVALID_TARGET', result.err)
        self.assertEqual(net.requests, [])

    def test_json_only_read_commands_accept_reply_format_json(self) -> None:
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

    def test_modelzoo_list_supports_category_and_shows_min_price_usd(self) -> None:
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
        self.assertIn('from $0.010', res_md.out)

        net_json = FakeNet(routes)
        res_json = run_cli(['modelzoo-list', '--category', 'Text to Speech', '--reply-format', 'json'], net_json)
        self.assertEqual(res_json.code, 0, res_json.err)
        payload = json.loads(res_json.out)
        self.assertEqual(payload['categories'], ['Text to Speech'])
        self.assertEqual(payload['results'][0]['min_price_usd'], '$0.010')

    def test_optional_media_field_can_be_cleared_while_required_cannot(self) -> None:
        tts = 'bizyair/index-tts/text-to-speech'
        detail = {
            'display_name': 'Index TTS',
            'input_params': [
                {'field_name': 'input', 'field_label': 'Input', 'field_type': 'customtext', 'required': True, 'sort': 1},
                {'field_name': 'ref_audios', 'field_label': 'Ref Audios', 'field_type': 'audios', 'required': False,
                 'field_value': ['https://example.test/demo.wav'], 'sort': 2},
            ],
        }
        routes = {f'https://meta.bizyair.ai/v1/modelzoo/detail/{tts}': envelope(detail)}
        for clear_val in ('', '[]'):
            with self.subTest(clear_val=clear_val):
                res = run_cli(['modelzoo-run', tts, '--param', 'input=hello', '--param', f'ref_audios={clear_val}'], FakeNet(routes))
                self.assertEqual(res.code, 3, res.err)
                self.assertIn('`ref_audios` = (not set)', res.out)
                self.assertNotIn('https://example.test/demo.wav', res.out)

        req_res = run_cli(['modelzoo-run', BG, '--param', 'image_urls=[]'], FakeNet(modelzoo_routes((BG,))))
        self.assertEqual(req_res.code, 2, req_res.err)
        self.assertIn('MISSING_REQUIRED', req_res.err)

    def test_cli_main_enables_line_buffering_on_redirected_streams(self) -> None:
        out = io.TextIOWrapper(io.BytesIO(), encoding='utf-8', line_buffering=False)
        err = io.TextIOWrapper(io.BytesIO(), encoding='utf-8', line_buffering=False)
        with mock.patch.object(sys, 'stdout', out), mock.patch.object(sys, 'stderr', err), \
                mock.patch.object(sys, 'argv', ['cli.py', '--help']):
            cli.main()
        self.assertTrue(out.line_buffering)
        self.assertTrue(err.line_buffering)


class MenuTextTest(unittest.TestCase):
    def test_menus_match_routes_config(self) -> None:
        cfg = json.loads((ROOT / 'config' / 'routes.json').read_text(encoding='utf-8'))
        for modality, command in (('image', 'image-menu'), ('video', 'video-menu')):
            result = run_cli([command], FakeNet())
            self.assertEqual(result.code, 0, result.err)
            routes = list(cfg[modality].values())
            self.assertEqual(len(routes), 5)
            for route in routes:
                self.assertIn(f"{route['name']}: {route['blurb']}", result.out)


if __name__ == '__main__':
    unittest.main()
