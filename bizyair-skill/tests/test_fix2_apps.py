from __future__ import annotations

import argparse
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

import api  # noqa: E402
import remote  # noqa: E402

MINIMAX = json.loads((ROOT / 'tests/fixtures/bugs/apps/responses_57656.json').read_text(encoding='utf-8'))['https://meta.bizyair.ai/v1/webapp/57656/detail']['data']
HEAD_SWAP = {'id': 57883, 'input_nodes': [
    {'variable_name': '470:LoadImage.image', 'node_name': 'Body Reference', 'node_type': 'LoadImage', 'field_name': 'image', 'field_label': 'Body Image', 'field_type': 'hidden', 'field_value': 'https://demo/body.jpeg', 'field_options': '{"values":["https://demo/body.jpeg"]}'},
    {'variable_name': '475:LoadImage.image', 'node_name': 'Head Reference', 'node_type': 'LoadImage', 'field_name': 'image', 'field_label': 'Head Image', 'field_type': 'hidden', 'field_value': 'https://demo/head.jpeg', 'field_options': '{"values":["https://demo/head.jpeg"]}'},
    {'variable_name': '490:KSampler.seed', 'node_name': 'KSampler', 'node_type': 'KSampler', 'field_name': 'seed', 'field_label': 'seed', 'field_type': 'number', 'field_value': 42, 'field_options': '{"max":18446744073709552000,"min":0,"precision":0,"step":10,"step2":1}'},
    {'variable_name': '500:CR Prompt Text.prompt', 'node_name': 'Prompt', 'node_type': 'CR Prompt Text', 'field_name': 'prompt', 'field_label': 'prompt', 'field_type': 'customtext', 'field_value': 'swap the head'},
]}


def _args(**kw) -> argparse.Namespace:
    base = dict(prompt=None, image=None, audio=None, video=None, param=None, seed=None, random_seed=False, steps=None,
                duration=None, width=None, height=None, aspect_ratio=None, resolution=None, model_name=None)
    base.update(kw)
    return argparse.Namespace(**base)


def _card(webapp: dict, args: argparse.Namespace) -> str:
    return remote.build_remote_prefilled_card({'identity': {'name': 'App'}, 'execution_support': {'supported': True}}, args, webapp_detail_data=webapp)


class FieldCardTest(unittest.TestCase):
    def test_every_field_listed_with_combo_options_and_number_range(self) -> None:
        text = _card(MINIMAX, _args())
        for node in MINIMAX['input_nodes']:
            self.assertIn(f"`{node['variable_name']}` | {node['node_name']}", text)
        duration = next(line for line in text.splitlines() if '27:PrimitiveFloat.value' in line)
        self.assertIn('range: step 1, precision 1', duration)
        self.assertNotIn('options', duration)
        ratio = next(line for line in text.splitlines() if 'aspect_ratio' in line)
        self.assertIn('options: `1:1 (Square)` / `2:3 (Portrait Photo)`', ratio)

    def test_card_shows_where_each_file_and_flag_landed(self) -> None:
        text = _card(HEAD_SWAP, _args(image=['b.png', 'h.png'], seed=7, width=512))
        self.assertIn('`470:LoadImage.image` | Body Reference | Body Image | hidden | `b.png` (set by --image #1)', text)
        self.assertIn('`475:LoadImage.image` | Head Reference | Head Image | hidden | `h.png` (set by --image #2)', text)
        self.assertIn('`7` (set by --seed)', text)
        self.assertIn('`--width` matched no field by name', text)


class PayloadMatchesCardTest(unittest.TestCase):
    def _payload(self, args: argparse.Namespace, urls: list[str]) -> dict:
        return api.build_remote_run_payload(HEAD_SWAP, args, {'image': urls})['input_values']

    def test_single_text_field_takes_prompt_and_media_go_in_field_order(self) -> None:
        values = self._payload(_args(prompt='a cat', image=['b.png', 'h.png'], param=['seed=9']), ['u1', 'u2'])
        self.assertEqual(values, {'470:LoadImage.image': 'u1', '475:LoadImage.image': 'u2', '490:KSampler.seed': 9, '500:CR Prompt Text.prompt': 'a cat'})

    def test_unset_demo_media_is_not_sent(self) -> None:
        values = self._payload(_args(), [])
        self.assertNotIn('470:LoadImage.image', values)
        self.assertEqual(values['500:CR Prompt Text.prompt'], 'swap the head')

    def test_issues_reported_before_submit(self) -> None:
        nodes = remote.app_input_nodes(HEAD_SWAP)
        errors = [issue['error'] for issue in remote.app_input_issues(nodes, _args(image=['missing.png'] * 3, param=['image=x', 'nope=1']))]
        self.assertEqual(errors, ['FILE_NOT_FOUND', 'FILE_NOT_FOUND', 'FILE_NOT_FOUND', 'INVALID_PARAM', 'AMBIGUOUS_PARAM', 'UNKNOWN_PARAM'])


if __name__ == '__main__':
    unittest.main()
