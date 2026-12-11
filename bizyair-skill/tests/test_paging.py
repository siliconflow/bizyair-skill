from __future__ import annotations

import json
import sys
import unittest
import urllib.parse
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeResp, run_cli  # noqa: E402


class PagedNet:
    def __init__(self, total: int, cap: int) -> None:
        self.total, self.cap = total, cap
        self.requests: list[tuple[str, str, object]] = []

    def __call__(self, req, timeout=None):
        url, method = req.full_url, req.get_method()
        body = json.loads(req.data) if req.data else None
        self.requests.append((method, url, body))
        query = {
            **urllib.parse.parse_qs(urllib.parse.urlparse(url).query),
            **{k: [v] for k, v in (body or {}).items() if k in ('current', 'page_size')},
        }
        size = min(int(query.get('page_size', ['0'])[0]), self.cap)
        start = (int(query.get('current', ['1'])[0]) - 1) * size
        rows = [
            {
                'id': n,
                'name': f'row {n}',
                'type': 'Workflow',
                'endpoint': f'vendor/model-{n}',
                'versions': [{'id': 100000 + n}],
                'total_amount': n,
                'created_at': f'2026-01-01T00:00:{n:04d}Z',
            }
            for n in range(start + 1, min(start + size, self.total) + 1)
        ]
        data = {'list': rows, 'notifications': rows, 'outputs': rows, 'total': self.total, 'id': 'u1', 'nick_name': 'me'}
        return FakeResp(json.dumps({'code': 20000, 'data': data}).encode('utf-8'), url=url)


def _row_identity(item: dict) -> str:
    for key in ('endpoint', 'output_id', 'id', 'bizy_model_id', 'version_id', 'name'):
        if item.get(key) is not None:
            return str(item[key])
    return json.dumps(item, sort_keys=True)


LISTS = {
    'models': (['models'], lambda p: p['results']),
    'browse': (['browse'], lambda p: p['results']),
    'search': (['search', 'flux'], lambda p: p['candidates']),
    'pick-image': (['pick-image', 'flux'], lambda p: p['candidates']),
    'pick-video': (['pick-video', 'flux'], lambda p: p['candidates']),
    'search-workflows': (['search-workflows', 'flux'], lambda p: p['results']),
    'modelzoo-list': (['modelzoo-list'], lambda p: p['results']),
    'pick-modelzoo-image': (['pick-modelzoo-image', 'flux'], lambda p: p['candidates']),
    'pick-modelzoo-video': (['pick-modelzoo-video', 'flux'], lambda p: p['candidates']),
    'gallery': (['gallery'], lambda p: p['results']),
    'gallery-search': (['gallery-search', 'flux'], lambda p: p['results']),
    'gallery-app-works': (['gallery-app-works', '57883'], lambda p: p['results']),
    'notifications': (['notifications'], lambda p: p['results']),
    'credits': (['credits'], lambda p: p['credits']['items']),
    'my-profile published': (['my-profile', 'published', '--kind', 'creation'], lambda p: p['results']),
    'my-profile forked': (['my-profile', 'forked', '--kind', 'workflow'], lambda p: p['results']),
    'my-profile generated': (['my-profile', 'generated'], lambda p: p['results']),
}


class LimitIsRowCountTest(unittest.TestCase):
    def test_every_list_returns_unique_rows_up_to_min_of_limit_and_total(self) -> None:
        for cap in (20, 50):
            for total in (35, 130):
                for limit in (50, 120):
                    for name, (argv, extract_rows) in LISTS.items():
                        with self.subTest(command=name, cap=cap, total=total, limit=limit):
                            result = run_cli([*argv, '--limit', str(limit), '--reply-format', 'json'], PagedNet(total, cap))
                            self.assertEqual(result.code, 0, result.err[-400:])
                            rows = extract_rows(json.loads(result.out))
                            expected = min(limit, total)
                            self.assertEqual(len(rows), expected)
                            self.assertEqual(len({_row_identity(r) for r in rows}), expected)

    def test_page_size_is_rejected_without_any_request(self) -> None:
        for name, (argv, _) in LISTS.items():
            with self.subTest(command=name):
                net = PagedNet(10, 20)
                result = run_cli([*argv, '--page-size', '10'], net)
                self.assertEqual(result.code, 2)
                self.assertEqual(net.requests, [])


if __name__ == '__main__':
    unittest.main()
