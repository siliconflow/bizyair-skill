from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import ROOT as SKILL, FakeNet, cli_commands, envelope, run_cli  # noqa: E402

REFS = SKILL / 'references'
COMMANDS = set(cli_commands())
HAN = re.compile(r'[\u4e00-\u9fff]')
RAW_API_LEAKS = [
    (r'https?://(api|meta|pricing|finance)\.bizyair\.ai', 'an API host'),
    (r'(?<![\w`/.])/v1/', 'a raw API path'),
    (r'Authorization|User-Agent|Bearer ', 'an HTTP header'),
]


def _docs() -> dict[str, str]:
    found = {p.name: p.read_text(encoding='utf-8') for p in sorted(REFS.glob('*.md'))}
    found['SKILL.md'] = (SKILL / 'SKILL.md').read_text(encoding='utf-8')
    return found


class DocsContractTest(unittest.TestCase):
    def test_skill_links_every_reference_doc(self) -> None:
        skill_md = _docs()['SKILL.md']
        ref_files = sorted(p.name for p in REFS.glob('*.md'))
        self.assertTrue(ref_files)
        for name in ref_files:
            self.assertIn(f'(references/{name})', skill_md, name)

    def test_every_cli_command_is_documented(self) -> None:
        combined = '\n'.join(_docs().values())
        for cmd in sorted(COMMANDS):
            self.assertRegex(combined, rf'`(?:cli\.py\s+)?{re.escape(cmd)}[`\s]', f'{cmd} not documented')

    def test_named_commands_exist(self) -> None:
        for name, text in _docs().items():
            for cmd in set(re.findall(r'cli\.py\s+([a-z][a-z0-9-]*)', text)):
                self.assertIn(cmd, COMMANDS, f'{name}: cli.py {cmd}')

    def test_flags_exist_in_code(self) -> None:
        accepted = set()
        argvs = [[command] for command in sorted(COMMANDS)] + [
            ['my-profile', sub] for sub in ('published', 'forked', 'generated', 'edit', 'share')
        ]
        for argv in argvs:
            res = run_cli([*argv, '--help'], FakeNet())
            self.assertEqual(res.code, 0, (argv, res.err))
            accepted |= set(re.findall(r'--[a-z][a-z0-9-]*', res.out))
        for name, text in _docs().items():
            for flag in set(re.findall(r'(?<![\w-])(--[a-z][a-z0-9-]*)', text)):
                self.assertIn(flag, accepted, f'{name}: no command accepts {flag}')

    def test_links_resolve(self) -> None:
        for name, text in _docs().items():
            base = SKILL if name == 'SKILL.md' else REFS
            for target in re.findall(r'\]\(([^)#:]+\.md)\)', text):
                self.assertTrue((base / target).exists(), f'{name}: link {target}')

    def test_docs_hide_raw_api_details(self) -> None:
        for name, text in _docs().items():
            for pattern, what in RAW_API_LEAKS:
                self.assertIsNone(re.search(pattern, text), f'{name} contains {what}')


class EnglishLintTest(unittest.TestCase):
    def test_docs_and_config_are_english(self) -> None:
        files = [SKILL / 'SKILL.md']
        readme = SKILL.parent / 'README.md'
        if readme.is_file():
            files.insert(0, readme)
        files.extend(sorted(REFS.glob('*.md')))
        files.extend([SKILL / 'config' / 'routes.json', SKILL / 'config' / 'error_codes.json'])
        for path in files:
            text = path.read_text(encoding='utf-8')
            self.assertEqual(HAN.findall(text), [], f'Chinese text left in {path.name}')

        caps = json.loads((SKILL / 'config' / 'capabilities.json').read_text(encoding='utf-8'))
        for name, cap in caps['capabilities'].items():
            self.assertFalse(HAN.search(cap.get('label') or ''), name)
            self.assertFalse(HAN.search(cap.get('suggested_prompt') or ''), name)

    def test_runtime_outputs_are_english_and_non_empty(self) -> None:
        menu = run_cli(['image-menu'], FakeNet())
        self.assertEqual(menu.code, 0, menu.err)
        self.assertTrue(menu.out.strip())
        self.assertFalse(HAN.search(menu.out), menu.out)
        self.assertFalse(HAN.search(menu.err), menu.err)

        net = FakeNet({
            'https://meta.bizyair.ai/v1/modelzoo/detail/demo/t2i': envelope({
                'display_name': 'Model',
                'input_params': [{'field_name': 'prompt', 'field_label': 'Prompt', 'required': True}],
            }),
        })
        card = run_cli(['modelzoo-run', 'demo/t2i', '--param', 'prompt=x'], net)
        self.assertEqual(card.code, 3, card.err)
        self.assertIn('prompt', card.out)
        self.assertFalse(HAN.search(card.out), card.out)
        self.assertFalse(HAN.search(card.err), card.err)


if __name__ == '__main__':
    unittest.main()
