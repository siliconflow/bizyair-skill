from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import ROOT, FakeNet, envelope, run_cli  # noqa: E402

HAN = re.compile(r'[\u4e00-\u9fff]')


class EnglishDocsTest(unittest.TestCase):
    def test_docs_and_config_are_english(self) -> None:
        files = [ROOT / 'SKILL.md']
        readme = ROOT.parent / 'README.md'
        if readme.is_file():
            files.insert(0, readme)
        files.extend(sorted((ROOT / 'references').glob('*.md')))
        files.extend([ROOT / 'config' / 'routes.json', ROOT / 'config' / 'error_codes.json'])
        for path in files:
            text = path.read_text(encoding='utf-8')
            self.assertEqual(HAN.findall(text), [], f'Chinese text left in {path.name}')

    def test_capability_display_copy_is_english(self) -> None:
        data = json.loads((ROOT / 'config' / 'capabilities.json').read_text(encoding='utf-8'))
        for name, cap in data['capabilities'].items():
            self.assertFalse(HAN.search(cap.get('label') or ''), name)
            self.assertFalse(HAN.search(cap.get('suggested_prompt') or ''), name)


class EnglishRuntimeTest(unittest.TestCase):
    def test_menu_has_no_chinese(self) -> None:
        result = run_cli(['image-menu'], FakeNet())
        self.assertEqual(result.code, 0, result.err)
        self.assertFalse(HAN.search(result.out), result.out)

    def test_modelzoo_card_has_no_chinese(self) -> None:
        net = FakeNet({
            'https://meta.bizyair.ai/v1/modelzoo/detail/demo/t2i': envelope({
                'display_name': 'Model',
                'input_params': [{'field_name': 'prompt', 'field_label': 'Prompt', 'required': True}],
            }),
        })
        result = run_cli(['modelzoo-run', 'demo/t2i', '--param', 'prompt=x'], net)
        self.assertEqual(result.code, 3, result.err)
        self.assertFalse(HAN.search(result.out), result.out)


if __name__ == '__main__':
    unittest.main()
