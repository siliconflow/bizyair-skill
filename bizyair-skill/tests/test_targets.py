from __future__ import annotations

import argparse
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, run_cli  # noqa: E402
from target import parse_target  # noqa: E402

SITE = 'https://www.bizyair.ai'
TARGETS = {
    'app': f'{SITE}/community/app/37774',
    'model': f'{SITE}/community/models/publicity/56853',
    'my_model': f'{SITE}/community/models/my/777',
    'creation': f'{SITE}/creation/123456',
    'draft': f'{SITE}/comfy-ui?id=555',
    'number': '12345',
    'endpoint': 'bizyair/image-tools/background-remover',
    'token': '8a24b1e0-1111-2222-3333-444455556666',
}
EXPECTED = {
    'info': {'app', 'model', 'my_model', 'number'},
    'download-workflow': {'app', 'model', 'my_model', 'number'},
    'prefill': {'app', 'model', 'number'},
    'run': {'app', 'model', 'number'},
    'gallery-app-works': {'app', 'model', 'number'},
    'model-detail': {'model', 'my_model', 'number'},
    'gallery-detail': {'creation', 'number'},
    'gallery-like': {'creation', 'number'},
    'gallery-favorite': {'creation', 'number'},
    'gallery-unfavorite': {'creation', 'number'},
    'status': {'token', 'number'},
    'outputs': {'token', 'number'},
    'modelzoo-status': {'token', 'number'},
    'modelzoo-run': {'endpoint'},
    'modelzoo-price': {'endpoint'},
    'modelzoo-detail': {'endpoint'},
}
WRITES = ('PUT', 'POST', 'DELETE', 'PATCH')


class ParseTargetTest(unittest.TestCase):
    def test_kind_and_id_come_from_the_path(self) -> None:
        for kind, raw in TARGETS.items():
            with self.subTest(kind=kind):
                self.assertEqual(parse_target(raw)[0], kind)
        self.assertEqual(parse_target(TARGETS['app']), ('app', '37774'))
        self.assertEqual(parse_target('www.bizyair.ai/creation/9'), ('creation', '9'))
        self.assertEqual(parse_target(f'{SITE}/community/app/37774?x=1#top'), ('app', '37774'))
        self.assertEqual(parse_target('app_57862'), ('token', 'app_57862'))

    def test_nothing_is_guessed_beyond_the_link(self) -> None:
        for raw in (
            f'{SITE}/tasks/abc', f'{SITE}/community/app/abc', f'{SITE}/community/app/1/2',
            'https://example.com/community/app/1', f'{SITE}/foo?id=5', 'two words', '',
            f'{SITE}/community/models/other/5',
        ):
            with self.subTest(raw=raw), self.assertRaises(argparse.ArgumentTypeError):
                parse_target(raw)


class KindByCommandTest(unittest.TestCase):
    def test_table_link_kind_by_command(self) -> None:
        for command, accepted in EXPECTED.items():
            for kind, raw in TARGETS.items():
                with self.subTest(command=command, kind=kind):
                    net = FakeNet()
                    result = run_cli([command, raw], net)
                    refused = 'WRONG_TARGET_KIND' in result.err or 'INVALID_TARGET' in result.err
                    if kind in accepted:
                        self.assertFalse(refused, result.err)
                    else:
                        self.assertTrue(refused, result.err)
                        self.assertEqual(result.code, 2)
                        self.assertEqual(net.requests, [])

    def test_a_refusal_names_the_right_command(self) -> None:
        result = run_cli(['gallery-like', TARGETS['app']], FakeNet())
        self.assertEqual(result.code, 2)
        self.assertIn('run', result.err)
        self.assertIn('info', result.err)


class WrongKindSendsNothingTest(unittest.TestCase):
    def _assert_no_write(self, argv: list[str]) -> None:
        net = FakeNet([(lambda m, u: True, (200, {'data': {}}))])
        result = run_cli(argv, net)
        self.assertEqual(result.code, 2, result.err)
        self.assertEqual([r for r in net.requests if r[0] in WRITES], [])
        self.assertEqual(net.requests, [])

    def test_run_creation_link_with_confirm_sends_nothing(self) -> None:
        self._assert_no_write(['run', 'https://www.bizyair.ai/creation/123456', '--confirm-run'])

    def test_a_creation_link_still_reaches_the_creation_endpoint(self) -> None:
        net = FakeNet([(lambda m, u: m == 'PUT' and u.endswith('/creations/123456/like'), (200, {'data': {}}))])
        result = run_cli(['gallery-like', 'https://www.bizyair.ai/creation/123456'], net)
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual([(m, u.rsplit('/v1', 1)[-1]) for m, u, _ in net.requests], [('PUT', '/creations/123456/like')])


if __name__ == '__main__':
    unittest.main()
