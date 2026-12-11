from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import APP, BG, PNG, FakeNet, cli_commands, envelope, modelzoo_routes, run_cli  # noqa: E402

ROWS = envelope({'id': 'u1', 'nick_name': 'me', 'list': [], 'total': 0})


def _net() -> FakeNet:
    routes = modelzoo_routes(include_head_swap=True)
    routes['https://meta.bizyair.ai/v1/user/info'] = ROWS
    routes['https://meta.bizyair.ai/v1/bizy_models/community'] = ROWS
    routes['https://meta.bizyair.ai/v1/creations/my'] = ROWS
    routes['https://meta.bizyair.ai/v1/userspace/u1/task/outputs'] = envelope({'outputs': [], 'total': 0})
    return FakeNet(routes)


def _specs(tmp: Path) -> dict[str, dict]:
    batch = ['--batch-json', json.dumps([{'prompt': 'a cat'}])]
    return {
        'check': {},
        'wallet': {},
        'image-menu': {},
        'video-menu': {},
        'batch-prefill': {'argv': batch, 'int': '--batch-concurrency'},
        'batch-run': {'argv': batch, 'int': '--batch-concurrency'},
        'batch-status': {'target': str(tmp / 'no-batch-here')},
        'info': {'target': APP},
        'browse': {'int': '--limit'},
        'search': {'target': 'flux', 'int': '--limit'},
        'prefill': {'target': APP, 'multi': (['--image', 'a.png', '--image', 'b.png'], ['a.png', 'b.png'], 0, 'out')},
        'run': {'target': APP, 'multi': (['--image', 'a.png', '--image', 'b.png'], ['a.png', 'b.png'], 3, 'out')},
        'pick-image': {'target': 'flux', 'int': '--limit'},
        'pick-video': {'target': 'flux', 'int': '--limit'},
        'search-workflows': {'target': 'flux', 'int': '--limit'},
        'download-workflow': {'target': APP},
        'modelzoo-list': {'target': 'flux', 'int': '--limit'},
        'modelzoo-detail': {'target': BG},
        'modelzoo-price': {'target': BG},
        'modelzoo-run': {'target': BG, 'multi': (['--image', 'a.png', '--param', 'mask_only=true', '--param', 'refine_foreground=true'], ['mask_only', 'refine_foreground'], 3, 'out')},
        'modelzoo-status': {'target': 'r1abc'},
        'pick-modelzoo-image': {'target': 'flux', 'int': '--limit'},
        'pick-modelzoo-video': {'target': 'flux', 'int': '--limit'},
        'gallery': {'target': 'flux', 'int': '--limit'},
        'gallery-search': {'target': 'flux', 'int': '--limit'},
        'gallery-app-works': {'target': APP, 'int': '--limit'},
        'gallery-detail': {'target': '123456'},
        'gallery-like': {'target': '123456'},
        'gallery-favorite': {'target': '123456'},
        'gallery-unfavorite': {'target': '123456'},
        'modelzoo-md': {},
        'app-md': {},
        'status': {'target': 'r1abc'},
        'outputs': {'target': 'r1abc'},
        'upload': {'target': 'a.png', 'found': 'a.png'},
        'models': {'target': 'flux', 'int': '--limit', 'multi': (['--type', 'LoRA', '--type', 'VAE'], ['LoRA', 'VAE'], 0, 'net')},
        'model-detail': {'target': '56853'},
        'model-types': {},
        'my-profile': {'pre': ['generated'], 'int': '--limit', 'multi': (['--type', 'WEBAPP', '--type', 'API'], ['WEBAPP', 'API'], 0, 'net')},
        'plan': {},
        'plan-tiers': {},
        'notifications': {'int': '--limit'},
        'credits': {'int': '--limit'},
        'model-publish': {'argv': ['-n', 'm', '-t', 'LoRA', '-b', 'SDXL'], 'int': '--upload-concurrency',
                          'multi': (['--file', 'a.safetensors', '--file', 'b.safetensors'], ['a.safetensors', 'b.safetensors'], 3, 'out')},
        'model-repost': {'target': 'https://huggingface.co/a/b', 'int': '--concurrency'},
    }


class EveryCommandTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        for name in ('a.png', 'b.png'):
            (self.tmp / name).write_bytes(PNG)
        for name in ('a.safetensors', 'b.safetensors'):
            (self.tmp / name).write_bytes(b'weights')
        self.specs = _specs(self.tmp)

    def _argv(self, command: str, spec: dict, *extra: str) -> list[str]:
        target = [spec['target']] if spec.get('target') else []
        return [command, *spec.get('pre', []), *target, *spec.get('argv', []), *extra]

    def _refused(self, argv: list[str]) -> None:
        net = _net()
        result = run_cli(argv, net, cwd=self.tmp)
        self.assertEqual(result.code, 2, result.err[-300:])
        self.assertEqual(net.requests, [])
        result.popen.assert_not_called()

    def test_the_table_covers_every_command(self) -> None:
        self.assertEqual(set(self.specs), cli_commands())

    def test_unknown_option_exits_2(self) -> None:
        for command, spec in self.specs.items():
            with self.subTest(command=command):
                self._refused(self._argv(command, spec, '--no-such-option'))

    def test_bad_integer_exits_2(self) -> None:
        for command, spec in self.specs.items():
            if spec.get('int'):
                with self.subTest(command=command):
                    self._refused(self._argv(command, spec, spec['int'], 'abc'))

    def test_repeated_multi_value_flag_keeps_every_value(self) -> None:
        for command, spec in self.specs.items():
            if spec.get('multi'):
                extra, values, expected_code, sink = spec['multi']
                with self.subTest(command=command):
                    net = _net()
                    result = run_cli(self._argv(command, spec, *extra), net, cwd=self.tmp)
                    self.assertEqual(result.code, expected_code, result.err[-300:])
                    self.assertNotIn('usage:', result.err)
                    haystack = result.out if sink == 'out' else json.dumps(net.requests)
                    for value in values:
                        self.assertIn(value, haystack)

    def test_target_after_the_options_is_found(self) -> None:
        for command, spec in self.specs.items():
            if spec.get('target'):
                with self.subTest(command=command):
                    net = _net()
                    argv = [command, *spec.get('pre', []), '--api-key', 'offline-test-key', *spec.get('argv', []), spec['target']]
                    result = run_cli(argv, net, cwd=self.tmp)
                    self.assertNotIn('usage:', result.err)
                    self.assertIn(spec.get('found', spec['target']), json.dumps(net.requests) + result.out + result.err)


class OwnOptionsOnlyTest(unittest.TestCase):
    def test_browse_refuses_run_options(self) -> None:
        net = _net()
        result = run_cli(['browse', '--prompt', 'x', '--image', 'y'], net)
        self.assertEqual(result.code, 2)
        self.assertEqual(net.requests, [])

    def test_a_file_that_is_not_utf8_exits_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            intro = Path(tmp) / 'intro.txt'
            intro.write_bytes(b'caf\xe9')
            result = run_cli(['model-publish', '-n', 'm', '-t', 'LoRA', '--intro-path', str(intro)], _net())
        self.assertEqual(result.code, 2)
        self.assertIn('as UTF-8 text', result.err)


if __name__ == '__main__':
    unittest.main()
