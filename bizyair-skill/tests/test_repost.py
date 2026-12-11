from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, run_cli  # noqa: E402
import repost  # noqa: E402


def _has_pair(argv: list[str], flag: str, value: str) -> bool:
    return any(argv[i] == flag and argv[i + 1] == value for i in range(len(argv) - 1))


class SourceTest(unittest.TestCase):
    def test_infer(self) -> None:
        cases = {
            'https://civitai.com/models/2605893/3d-skin': 'civitai',
            'https://www.civitai.com/models/929497/x?modelVersionId=2961717': 'civitai',
            'https://huggingface.co/Comfy-Org/Anima-LLLite': 'huggingface',
            'https://huggingface.co/o/r/tree/main/sub': 'huggingface',
            'https://www.modelscope.cn/models/a/b': 'modelscope',
        }
        for url, expected in cases.items():
            self.assertEqual(repost.infer_source(url), expected, url)

    def test_local_path_has_no_source(self) -> None:
        self.assertIsNone(repost.infer_source('/tmp/a.safetensors'))
        self.assertIsNone(repost.infer_source(''))


class ParseTest(unittest.TestCase):
    def test_published(self) -> None:
        info = repost.parse_output([
            'discovered model "owner/repo" with 2 version(s)',
            'model type: Checkpoint',
            'published model id=61234 version_ids=70001,70002',
        ])
        self.assertTrue(info['published'])
        self.assertEqual(info['model_name'], 'owner/repo')
        self.assertEqual(info['version_count'], 2)
        self.assertEqual(info['model_id'], 61234)
        self.assertEqual(info['version_ids'], [70001, 70002])

    def test_skipped(self) -> None:
        info = repost.parse_output([
            'discovered model "owner/repo" with 1 version(s)',
            'already published, skipping',
        ])
        self.assertTrue(info['skipped'])
        self.assertFalse(info['published'])

    def test_errors(self) -> None:
        info = repost.parse_output(['error: version a.safetensors: boom'])
        self.assertEqual(len(info['errors']), 1)


class CommandTest(unittest.TestCase):
    def test_build_flags(self) -> None:
        cmd = repost.build_command('/usr/local/bin/bizyair-community', {
            'source_url': 'https://huggingface.co/o/r', 'name': 'M', 'type': 'LoRA',
            'base_model': 'FLUX.1 D', 'public': True, 'generate_covers': True,
            'cover_model': 'nano-banana-2-channel/text-to-image',
            'max_description_length': 3000, 'work_dir': '/tmp/jobs',
            'source_api_key': 'hf_x', 'allow_nsfw_covers': True,
            'concurrency': 2, 'fail_fast': True,
        }, 'huggingface')
        self.assertEqual(cmd[:2], ['/usr/local/bin/bizyair-community', 'repost'])
        for flag, value in (
            ('--source', 'huggingface'),
            ('--source-url', 'https://huggingface.co/o/r'),
            ('--model-name', 'M'),
            ('--type', 'LoRA'),
            ('--base-model', 'FLUX.1 D'),
            ('--cover-model', 'nano-banana-2-channel/text-to-image'),
            ('--max-description-length', '3000'),
            ('--work-dir', '/tmp/jobs'),
            ('--source-api-key', 'hf_x'),
            ('--concurrency', '2'),
        ):
            self.assertTrue(_has_pair(cmd, flag, value), (flag, value, cmd))
        for flag in ('--publish-visible', '--generate-covers', '--allow-nsfw-covers', '--fail-fast'):
            self.assertIn(flag, cmd)

    def test_private_has_no_visible_flag(self) -> None:
        cmd = repost.build_command('b', {
            'source_url': 'https://civitai.com/models/1/x', 'name': None, 'type': None,
            'base_model': None, 'public': False, 'generate_covers': False,
            'cover_model': None, 'max_description_length': 5000, 'work_dir': None,
            'source_api_key': None, 'allow_nsfw_covers': False, 'concurrency': None,
            'fail_fast': False,
        }, 'civitai')
        self.assertNotIn('--publish-visible', cmd)


class CliTest(unittest.TestCase):
    def test_gate_exit_3_does_not_launch_binary(self) -> None:
        result = run_cli(['model-repost', '--source-url', 'https://huggingface.co/o/r'], FakeNet())
        self.assertEqual(result.code, 3, result.err)
        result.popen.assert_not_called()
        payload = json.loads(result.out)
        self.assertEqual(payload['status'], 'pending_confirmation')
        self.assertEqual(payload['request_body']['source'], 'huggingface')

    def test_local_path_rejected(self) -> None:
        result = run_cli(['model-repost', '--source-url', '/tmp/a.safetensors'], FakeNet())
        self.assertEqual(result.code, 2)
        result.popen.assert_not_called()

    def test_unknown_host_rejected(self) -> None:
        result = run_cli(['model-repost', '--source-url', 'https://example.com/model/1'], FakeNet())
        self.assertEqual(result.code, 2)
        result.popen.assert_not_called()

    def test_missing_binary(self) -> None:
        result = run_cli(
            ['model-repost', '--source-url', 'https://huggingface.co/o/r', '--api-key', 'sk-test', '--confirm-publish', '--reply-format', 'json'],
            FakeNet(),
            patches=(mock.patch.object(repost, 'find_binary', return_value=None),),
        )
        self.assertEqual(result.code, 1)
        payload = json.loads(result.out)
        self.assertEqual(payload['error'], 'BINARY_NOT_FOUND')
        self.assertIn('install.sh', payload['install'])


class CoverCostTest(unittest.TestCase):
    URL = ['model-repost', '--source-url', 'https://huggingface.co/o/r']

    def _run(self, argv: list[str], balances: list[int] = ()):
        it = iter(balances)

        def wallet_answer(_method: str, _url: str, _body):
            return 200, envelope({'gift_balance_amount': next(it), 'recharge_balance_amount': 0})

        net = FakeNet({'https://api.bizyair.ai/v1/wallet': wallet_answer} if balances else {})
        proc = mock.Mock(stdout=iter(['published model id=5 version_ids=6\n']), wait=mock.Mock(return_value=0))
        result = run_cli(
            argv,
            net,
            patches=(
                mock.patch.object(repost, 'find_binary', return_value='bizyair-community'),
                mock.patch.object(repost.subprocess, 'Popen', return_value=proc),
            ),
        )
        return result, net

    def test_gate_prints_price_only_with_covers(self) -> None:
        plain, _ = self._run(self.URL)
        self.assertEqual(plain.code, 3)
        self.assertEqual(plain.err.count('PRICE: '), 0)

        with_covers, _ = self._run([*self.URL, '--generate-covers'])
        self.assertEqual(with_covers.code, 3)
        self.assertIn('PRICE: {"basis":"unknown"}', with_covers.err)

    def test_confirmed_covers_print_measured_cost(self) -> None:
        result, _ = self._run([*self.URL, '--generate-covers', '--confirm-publish'], balances=[100, 90])
        self.assertEqual(result.code, 0, result.err)
        facts = json.loads(result.err[result.err.index('RESULT: ') + 8:].splitlines()[0])
        self.assertEqual((facts['status'], facts['balance_change_usd'], facts['balance_usd']), ('Success', -0.01, 0.09))

    def test_confirmed_without_covers_reads_no_balance(self) -> None:
        result, net = self._run([*self.URL, '--confirm-publish'])
        self.assertEqual((result.code, result.err.count('RESULT: ')), (0, 0))
        self.assertEqual(net.requests, [])


if __name__ == '__main__':
    unittest.main()
