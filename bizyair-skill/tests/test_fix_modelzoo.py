from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import BG, KLING, PNG, ROOT, FakeNet, load_fixture, modelzoo_routes, run_cli  # noqa: E402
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
