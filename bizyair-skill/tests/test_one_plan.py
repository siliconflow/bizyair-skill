from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import (  # noqa: E402
    APP,
    BG,
    KLING,
    PNG,
    SCRIPTS,
    FakeNet,
    envelope,
    issues_of,
    modelzoo_routes,
    run_cli,
)
import batch  # noqa: E402


def _routes(indicative=None, extra: dict | None = None) -> dict:
    routes = modelzoo_routes((BG, KLING), indicative=indicative, include_head_swap=True)
    if extra:
        routes.update(extra)
    return routes


class _Files(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        for name in ('a.png', 'b.png', 'c.png'):
            (self.dir / name).write_bytes(PNG)
        self.a, self.b, self.c = (str(self.dir / n) for n in ('a.png', 'b.png', 'c.png'))
        self.missing = str(self.dir / 'nope' / 'missing.png')


class SameIssuesOnEveryPathTest(_Files):
    def cases(self):
        a, b, c, missing = self.a, self.b, self.c, self.missing
        return [
            ('example media left', 'modelzoo-run', BG, [], {}, ['SAMPLE_MEDIA_URL']),
            ('more images than the field takes', 'modelzoo-run', KLING, ['--param', 'prompt=a boat', '--image', a, '--image', b], {'prompt': 'a boat', 'image': [a, b]}, ['TOO_MANY_MEDIA']),
            ('unknown --param key', 'modelzoo-run', BG, ['--image', a, '--param', 'bogus=1'], {'image': a, 'param': ['bogus=1']}, ['UNKNOWN_PARAM']),
            ('missing local file', 'modelzoo-run', BG, ['--image', missing], {'image': missing}, ['FILE_NOT_FOUND']),
            ('app demo media left', 'run', APP, ['--prompt', 'x'], {'prompt': 'x'}, ['SAMPLE_MEDIA_URL', 'SAMPLE_MEDIA_URL']),
            ('app more images than fields', 'run', APP, ['--image', a, '--image', b, '--image', c], {'image': [a, b, c]}, ['INVALID_PARAM']),
            ('app unknown --param key', 'run', APP, ['--image', a, '--image', b, '--param', 'nope=1'], {'image': [a, b], 'param': ['nope=1']}, ['UNKNOWN_PARAM']),
            ('app missing local file', 'run', APP, ['--image', missing, '--image', a], {'image': [missing, a]}, ['FILE_NOT_FOUND']),
        ]

    def test_four_paths_report_the_same_issues(self) -> None:
        for name, command, target, argv, task, expected in self.cases():
            batch_json = json.dumps([task])
            paths = {
                'card': [command, target, *argv],
                'submit': [command, target, *argv, '--confirm-run'],
                'batch card': ['batch-prefill', '--model', target, '--batch-json', batch_json],
                'batch submit': ['batch-run', '--model', target, '--batch-json', batch_json, '--confirm-run'],
            }
            seen = {}
            for path, path_argv in paths.items():
                with self.subTest(case=name, path=path):
                    net = FakeNet(_routes())
                    result = run_cli(path_argv, net)
                    self.assertEqual(result.code, 2, result.err[:400])
                    self.assertEqual(net.submits(), [])
                    result.popen.assert_not_called()
                    seen[path] = issues_of(result)
                    self.assertEqual([issue['error'] for issue in seen[path] or []], expected, result.err[:400])
            with self.subTest(case=name, compare='all paths'):
                self.assertEqual(len({json.dumps(v, sort_keys=True) for v in seen.values()}), 1, seen)

    def test_batch_names_the_bad_task(self) -> None:
        tasks = [{'image': self.a}, {'image': self.missing}]
        result = run_cli(['batch-run', '--model', BG, '--batch-json', json.dumps(tasks), '--confirm-run'], FakeNet(_routes()))
        payload, _ = json.JSONDecoder().raw_decode(result.err[result.err.find('{'):])
        self.assertEqual((result.code, payload['task_index']), (2, 2))


class SamePayloadTest(_Files):
    def _batch_child(self, target: str, task: dict) -> list[str]:
        result = run_cli(['batch-run', '--model', target, '--batch-json', json.dumps([task]), '--confirm-run'], FakeNet(_routes()))
        self.assertEqual(result.code, 0, result.err[:400])
        command = json.loads(result.out)['tasks'][0]['command']
        self.assertEqual(command[1], str(SCRIPTS / 'cli.py'))
        self.assertEqual(command[-1], '--confirm-run')
        return command[2:]

    def test_modelzoo_batch_child_sends_the_single_payload(self) -> None:
        single = ['modelzoo-run', BG, '--image', self.a, '--param', 'model=Portrait', '--confirm-run']
        child = self._batch_child(BG, {'image': self.a, 'param': ['model=Portrait']})
        self.assertEqual(child[:2], ['modelzoo-run', BG])
        submits = []
        for argv in (single, child):
            net = FakeNet(_routes(extra={
                f'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/{BG}': (500, {'message': 'stop'}),
            }))
            result = run_cli(argv, net)
            self.assertEqual(result.code, 1)
            submits.extend(net.submits())
        self.assertEqual(len(submits), 2)
        self.assertEqual((submits[0][1], submits[0][2]), (submits[1][1], submits[1][2]))
        self.assertEqual(submits[0][2]['model'], 'Portrait')

    def test_app_batch_child_sends_the_single_payload(self) -> None:
        def token_answer(_method: str, url: str, _body):
            name = 'a.png' if 'a.png' in url else 'b.png'
            return envelope({
                'file': {'object_key': f'in/{name}', 'access_key_id': 'ak', 'access_key_secret': 'sk', 'security_token': 'st'},
                'storage': {'bucket': 'b', 'endpoint': 'oss-cn.aliyuncs.com'},
            })

        def commit_answer(_method: str, _url: str, body):
            return envelope({'url': f"https://up/{(body or {}).get('name')}"})

        upload_routes = {
            'https://api.bizyair.ai/v1/upload/token': token_answer,
            'https://b.oss-cn.aliyuncs.com/in/a.png': (200, b''),
            'https://b.oss-cn.aliyuncs.com/in/b.png': (200, b''),
            'https://meta.bizyair.ai/v1/input_resource/commit': commit_answer,
            'https://api.bizyair.ai/v1/webapp/task/openapi/create': (500, {'message': 'stop'}),
        }
        single = ['run', APP, '--prompt', 'a cat', '--image', self.a, '--image', self.b, '--confirm-run']
        child = self._batch_child(APP, {'prompt': 'a cat', 'image': [self.a, self.b]})
        self.assertEqual(child[:2], ['run', APP])
        bodies = []
        for argv in (single, child):
            net = FakeNet(_routes(extra=upload_routes))
            result = run_cli(argv, net)
            self.assertEqual(result.code, 1)
            bodies += [body for _, _, body in net.submits()]
        self.assertEqual(len(bodies), 2)
        self.assertEqual((bodies[0]['web_app_id'], bodies[0]['input_values']), (bodies[1]['web_app_id'], bodies[1]['input_values']))
        self.assertEqual(bodies[0]['input_values']['475:LoadImage.image'], 'https://up/b.png')


class BatchChildLogTest(_Files):
    def test_modelzoo_run_logs_request_id_for_batch_status(self) -> None:
        net = FakeNet(_routes(extra={
            f'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/{BG}': envelope({'request_id': 'r-77'}),
            'https://api.bizyair.ai/v1/modelzoo/tasks/openapi/r-77': envelope({'request_id': 'r-77', 'status': 'Failed', 'message': 'x'}),
        }))
        result = run_cli(['modelzoo-run', BG, '--image', self.a, '--confirm-run'], net, env={'BIZYAIR_BATCH_CHILD': '1'})
        self.assertEqual(result.code, 1)
        log = self.dir / 'task.log'
        log.write_text(result.out + result.err, encoding='utf-8')
        self.assertEqual(batch.request_id_from_log(str(log)), 'r-77')
        facts = json.loads(next(line for line in (result.out + result.err).splitlines() if line.startswith('RESULT: '))[8:])
        self.assertEqual(facts['notes'], ['batch_task_cost_in_batch_total'])


class MinCreditsPriceTest(_Files):
    def _price(self, text: str) -> dict:
        return json.loads(next(line for line in text.splitlines() if line.startswith('PRICE: '))[7:])

    def test_card_and_modelzoo_price_floor_at_min_credits(self) -> None:
        card = run_cli(['modelzoo-run', BG, '--image', self.a], FakeNet(_routes()))
        price = run_cli(['modelzoo-price', BG], FakeNet(_routes()))
        self.assertEqual(card.code, 3, card.err[:300])
        self.assertEqual(price.code, 0, price.err[:300])
        self.assertEqual(self._price(card.out), {'basis': 'price_table', 'tables': [{'name': 'Output', 'unit': 'call', 'tiers': [{'usd': 0.001}]}]})
        self.assertEqual(self._price(price.out), self._price(card.out))


if __name__ == '__main__':
    unittest.main()
