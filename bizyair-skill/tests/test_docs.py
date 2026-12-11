from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import ROOT as SKILL, FakeNet, cli_commands, run_cli  # noqa: E402

REFS = SKILL / 'references'
COMMANDS = set(cli_commands())

OWNER = {
    'modelzoo.md': ['image-menu', 'video-menu', 'pick-modelzoo-image', 'pick-modelzoo-video', 'modelzoo-list', 'modelzoo-detail', 'modelzoo-price', 'modelzoo-run', 'modelzoo-md'],
    'apps.md': ['pick-image', 'pick-video', 'search', 'browse', 'app-md', 'info', 'prefill', 'run'],
    'batch.md': ['batch-prefill', 'batch-run', 'batch-status'],
    'tasks.md': ['modelzoo-status', 'status', 'outputs'],
    'model-selection.md': [],
    'prompts.md': [],
    'workflows.md': ['search-workflows', 'download-workflow'],
    'gallery.md': ['gallery', 'gallery-search', 'gallery-app-works', 'gallery-detail', 'gallery-like', 'gallery-favorite', 'gallery-unfavorite'],
    'model-hub.md': ['models', 'model-detail', 'model-types'],
    'model-publish.md': ['model-publish'],
    'model-repost.md': ['model-repost'],
    'account.md': ['check', 'wallet', 'credits', 'plan', 'plan-tiers'],
    'profile.md': ['my-profile', 'notifications'],
}
SKILL_ONLY = ['upload']
BANNED = [
    (r'(?im)^#+\s*good to know', 'a "Good to know" section'),
    (r'https?://(api|meta|pricing|finance)\.bizyair\.ai', 'an API host'),
    (r'(?<![\w`/.])/v1/', 'a raw API path'),
    (r'Authorization|User-Agent|Bearer ', 'an HTTP header'),
    (r'(?i)\bno longer\b|\bpreviously\b|\blegacy\b', 'history wording'),
    (r'_temp_|rgthree', 'preview filtering by URL name'),
]


def docs() -> dict[str, str]:
    found = {p.name: p.read_text(encoding='utf-8') for p in REFS.glob('*.md')}
    found['SKILL.md'] = (SKILL / 'SKILL.md').read_text(encoding='utf-8')
    return found


class DocsMatchCodeTest(unittest.TestCase):
    def test_every_command_has_one_owner(self) -> None:
        owned = [c for cmds in OWNER.values() for c in cmds] + SKILL_ONLY
        self.assertEqual(sorted(owned), sorted(set(owned)))
        self.assertEqual(set(owned), COMMANDS)

    def test_skill_links_every_doc(self) -> None:
        text = docs()['SKILL.md']
        for name in OWNER:
            self.assertIn(f'(references/{name})', text, name)

    def test_each_command_is_in_its_owner_doc(self) -> None:
        texts = docs()
        for name, cmds in OWNER.items():
            for cmd in cmds:
                self.assertRegex(texts[name], rf'`(?:cli\.py\s+)?{re.escape(cmd)}[`\s]', f'{cmd} missing from {name}')
        for cmd in SKILL_ONLY:
            self.assertIn(f'cli.py {cmd}', texts['SKILL.md'])

    def test_named_commands_exist(self) -> None:
        for name, text in docs().items():
            for cmd in set(re.findall(r'cli\.py\s+([a-z][a-z0-9-]*)', text)):
                self.assertIn(cmd, COMMANDS, f'{name}: cli.py {cmd}')

    def test_flags_exist_in_code(self) -> None:
        accepted = set()
        argvs = [[command] for command in sorted(COMMANDS)] + [['my-profile', sub] for sub in ('published', 'forked', 'generated', 'edit', 'share')]
        for argv in argvs:
            res = run_cli([*argv, '--help'], FakeNet())
            self.assertEqual(res.code, 0, (argv, res.err))
            accepted |= set(re.findall(r'--[a-z][a-z0-9-]*', res.out))
        for name, text in docs().items():
            for flag in set(re.findall(r'(?<![\w-])(--[a-z][a-z0-9-]*)', text)):
                self.assertIn(flag, accepted, f'{name}: no command accepts {flag}')

    def test_links_resolve(self) -> None:
        for name, text in docs().items():
            base = SKILL if name == 'SKILL.md' else REFS
            for target in re.findall(r'\]\(([^)#:]+\.md)\)', text):
                self.assertTrue((base / target).exists(), f'{name}: link {target}')

    def test_no_banned_content(self) -> None:
        for name, text in docs().items():
            for pattern, what in BANNED:
                self.assertIsNone(re.search(pattern, text), f'{name} contains {what}')

    def test_skill_name_matches_folder(self) -> None:
        skill_md = docs()['SKILL.md']
        self.assertIn('name: "bizyair-skill"', skill_md)
        self.assertNotIn('bizyair-ai-skill', skill_md)
        readme_path = SKILL.parent / 'README.md'
        if readme_path.is_file():
            self.assertNotIn('BizyAir AI Skill', readme_path.read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
