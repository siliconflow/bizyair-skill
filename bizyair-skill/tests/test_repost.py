from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, fact_line, run_cli  # noqa: E402


def _has_pair(argv: list[str], flag: str, value: str) -> bool:
    return any(argv[i] == flag and argv[i + 1] == value for i in range(len(argv) - 1))


def _fake_bin_env(tmp: str) -> dict[str, str]:
    bin_dir = Path(tmp) / 'bin'
    bin_dir.mkdir()
    exe = bin_dir / 'bizyair-community'
    exe.write_text('#!/bin/sh\nexit 0\n', encoding='utf-8')
    exe.chmod(0o755)
    return {'PATH': str(bin_dir), 'HOME': tmp}


class RepostCliTest(unittest.TestCase):
    def test_gate_infers_sources_and_never_launches_binary(self) -> None:
        cases = {
            'https://civitai.com/models/2605893/3d-skin': 'civitai',
            'https://www.civitai.com/models/929497/x?modelVersionId=2961717': 'civitai',
            'https://huggingface.co/Comfy-Org/Anima-LLLite': 'huggingface',
            'https://www.modelscope.cn/models/a/b': 'modelscope',
        }
        for url, expected in cases.items():
            with self.subTest(url=url):
                res = run_cli(['model-repost', '--source-url', url], FakeNet())
                self.assertEqual(res.code, 3, res.err)
                res.popen.assert_not_called()
                payload = json.loads(res.out)
                self.assertEqual(payload['status'], 'pending_confirmation')
                self.assertEqual(payload['request_body']['source'], expected)

    def test_invalid_inputs_exit_2_without_launching(self) -> None:
        for argv in (
            ['model-repost', '--source-url', '/tmp/a.safetensors'],
            ['model-repost', '--source-url', 'https://example.com/model/1'],
            ['model-repost', '--source-url', 'https://civitai.com/models/1', '-t', 'Embedding'],
        ):
            with self.subTest(argv=argv):
                net = FakeNet()
                res = run_cli(argv, net)
                self.assertEqual(res.code, 2)
                self.assertEqual(net.requests, [])
                res.popen.assert_not_called()

    def test_missing_binary_reports_binary_not_found(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            res = run_cli(
                ['model-repost', '--source-url', 'https://huggingface.co/o/r', '--api-key', 'sk-test', '--confirm-publish', '--reply-format', 'json'],
                FakeNet(),
                env={'PATH': tmp, 'HOME': tmp},
            )
        self.assertEqual(res.code, 1)
        payload = json.loads(res.out)
        self.assertEqual(payload['error'], 'BINARY_NOT_FOUND')
        self.assertIn('install.sh', payload['install'])

    def test_confirmed_repost_builds_cli_flags_and_parses_outcomes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = _fake_bin_env(tmp)
            proc_pub = mock.Mock(
                stdout=iter([
                    'discovered model "owner/repo" with 2 version(s)\n',
                    'model type: Checkpoint\n',
                    'published model id=61234 version_ids=70001,70002\n',
                ]),
                wait=mock.Mock(return_value=0),
            )
            popen_pub = mock.MagicMock(return_value=proc_pub)
            res_pub = run_cli(
                [
                    'model-repost', '--source-url', 'https://huggingface.co/o/r',
                    '-n', 'M', '-t', 'LoRA', '-b', 'FLUX.1 D', '--public',
                    '--generate-covers', '--cover-model', 'nano-banana-2-channel/text-to-image',
                    '--max-description-length', '3000', '--work-dir', '/tmp/jobs',
                    '--source-api-key', 'hf_x', '--allow-nsfw-covers',
                    '--concurrency', '2', '--fail-fast',
                    '--confirm-publish', '--reply-format', 'json',
                ],
                FakeNet({'https://api.bizyair.ai/v1/wallet': envelope({'recharge_balance_amount': 100, 'gift_balance_amount': 0})}),
                env=env,
                patches=(mock.patch('subprocess.Popen', popen_pub),),
            )
            self.assertEqual(res_pub.code, 0, res_pub.err)
            cmd = popen_pub.call_args.args[0]
            self.assertEqual(os.path.basename(cmd[0]), 'bizyair-community')
            self.assertEqual(cmd[1], 'repost')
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

            payload_pub = json.loads(res_pub.out)
            self.assertEqual(payload_pub['status'], 'published')
            self.assertTrue(payload_pub['published'])
            self.assertEqual(payload_pub['model']['name'], 'owner/repo')
            self.assertEqual(payload_pub['model']['id'], 61234)
            self.assertEqual(payload_pub['model']['version_ids'], [70001, 70002])

            proc_skip = mock.Mock(
                stdout=iter(['discovered model "owner/repo" with 1 version(s)\n', 'already published, skipping\n']),
                wait=mock.Mock(return_value=0),
            )
            popen_skip = mock.MagicMock(return_value=proc_skip)
            res_skip = run_cli(
                ['model-repost', '--source-url', 'https://civitai.com/models/1/x', '--confirm-publish', '--reply-format', 'json'],
                FakeNet(),
                env=env,
                patches=(mock.patch('subprocess.Popen', popen_skip),),
            )
            self.assertEqual(res_skip.code, 0, res_skip.err)
            self.assertNotIn('--publish-visible', popen_skip.call_args.args[0])
            payload_skip = json.loads(res_skip.out)
            self.assertEqual(payload_skip['status'], 'skipped')
            self.assertTrue(payload_skip['skipped'])
            self.assertFalse(payload_skip['published'])

            proc_err = mock.Mock(
                stdout=iter(['error: version a.safetensors: boom\n']),
                wait=mock.Mock(return_value=1),
            )
            res_err = run_cli(
                ['model-repost', '--source-url', 'https://civitai.com/models/1/x', '--confirm-publish', '--reply-format', 'json'],
                FakeNet(),
                env=env,
                patches=(mock.patch('subprocess.Popen', return_value=proc_err),),
            )
            self.assertEqual(res_err.code, 1)
            self.assertIn('boom', json.loads(res_err.out)['message'])


class RepostCoverCostTest(unittest.TestCase):
    URL = ['model-repost', '--source-url', 'https://huggingface.co/o/r']

    def _run(self, argv: list[str], balances: list[int] = ()):
        it = iter(balances)

        def wallet_answer(_method: str, _url: str, _body):
            return 200, envelope({'gift_balance_amount': next(it), 'recharge_balance_amount': 0})

        net = FakeNet({'https://api.bizyair.ai/v1/wallet': wallet_answer} if balances else {})
        proc = mock.Mock(stdout=iter(['published model id=5 version_ids=6\n']), wait=mock.Mock(return_value=0))
        with tempfile.TemporaryDirectory() as tmp:
            result = run_cli(
                argv,
                net,
                env=_fake_bin_env(tmp),
                patches=(mock.patch('subprocess.Popen', return_value=proc),),
            )
        return result, net

    def test_gate_prints_price_only_with_covers(self) -> None:
        plain, _ = self._run(self.URL)
        self.assertEqual(plain.code, 3)
        self.assertIsNone(fact_line(plain.err, 'PRICE'))

        with_covers, _ = self._run([*self.URL, '--generate-covers'])
        self.assertEqual(with_covers.code, 3)
        self.assertEqual(fact_line(with_covers.err, 'PRICE'), {'basis': 'unknown'})

    def test_confirmed_covers_measure_cost_and_plain_reads_no_balance(self) -> None:
        res_cov, _ = self._run([*self.URL, '--generate-covers', '--confirm-publish'], balances=[100, 90])
        self.assertEqual(res_cov.code, 0, res_cov.err)
        facts = fact_line(res_cov.err, 'RESULT')
        self.assertEqual((facts['status'], facts['balance_change_usd'], facts['balance_usd']), ('Success', -0.01, 0.09))

        res_plain, net_plain = self._run([*self.URL, '--confirm-publish'])
        self.assertEqual(res_plain.code, 0, res_plain.err)
        self.assertIsNone(fact_line(res_plain.err, 'RESULT'))
        self.assertEqual(net_plain.requests, [])


if __name__ == '__main__':
    unittest.main()
