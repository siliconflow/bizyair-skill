from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, run_cli  # noqa: E402

SAMPLE_DETAIL = {
    'id': 478,
    'name': 'Blonde Maid Portrait',
    'resources_used': {
        'webapp': {
            'id': 58000, 'bizy_model_version_id': 58001, 'ref_bizy_model_id': 57000,
            'name': 'Qwen Image 2.1 Turbo Text-to-Image Workflow',
            'base_model': 'Qwen-Image', 'type': 'Application',
        },
        'models': [
            {'id': 57400, 'bizy_model_version_id': 57401, 'name': 'Qwen-Image 2.1',
             'base_model': 'Qwen-Image', 'type': 'PLAYGROUND'},
            {'id': 43059, 'name': 'FLUX2 VAE', 'base_model': 'FLUX.2 D', 'type': 'VAE'},
        ],
    },
}

OUTPUT_ITEM = {
    'id': 11327,
    'comfy_task_output_id': 8291,
    'task_id': 6733,
    'task_name': 'Krea2 Text to Image',
    'task_type': 'WEBAPP',
    'output_ext': '.png',
    'object_url': 'https://storage.bizyair.ai/outputs/a.png',
    'created_at': '2026-10-30T03:54:24Z',
    'expired_at': '2099-11-14T00:00:00Z',
}


def _gallery_routes(detail: dict = SAMPLE_DETAIL) -> dict:
    work_id = detail['id']

    def community(_method: str, _url: str, body):
        page = int((body or {}).get('current') or 1)
        items = [{'id': work_id, 'name': detail['name']}] if page == 1 else []
        return envelope({'list': items, 'total': 1})

    return {
        'https://meta.bizyair.ai/v1/creations/community': community,
        f'https://meta.bizyair.ai/v1/creations/{work_id}/detail': envelope(detail),
    }


class GalleryModelSearchTest(unittest.TestCase):
    def test_exact_model_name_and_id_matching_via_cli(self) -> None:
        queries = ('qwen image 2.1', 'qwenimage2.1', 'Qwen-Image 2.1', '58000', '58001', '57000', '57400', '57401')
        for flag, query in [('--model', q) for q in queries] + [('--generated-by', 'qwen image 2.1')]:
            with self.subTest(flag=flag, query=query):
                res = run_cli(['gallery', flag, query, '--limit', '5', '--reply-format', 'json'], FakeNet(_gallery_routes()))
                self.assertEqual(res.code, 0, res.err)
                payload = json.loads(res.out)
                self.assertEqual(payload['count'], 1)
                self.assertEqual(payload['results'][0]['id'], 478)

        app_only = {
            'id': 479,
            'name': 'App Only Work',
            'resources_used': {
                'webapp': {'id': 1, 'bizy_model_version_id': 2, 'name': 'Qwen Image 2.1 Turbo Text-to-Image Workflow', 'base_model': 'Qwen-Image'},
                'models': [],
            },
        }
        for miss_query, detail in (
            ('Qwen Image 2.1', app_only),
            ('qwen-image', SAMPLE_DETAIL),
            ('flux3', SAMPLE_DETAIL),
        ):
            with self.subTest(miss=miss_query):
                res = run_cli(['gallery', '--model', miss_query, '--max-scan', '1', '--reply-format', 'json'], FakeNet(_gallery_routes(detail)))
                self.assertEqual(res.code, 0, res.err)
                self.assertEqual(json.loads(res.out)['count'], 0)

        res_exact_app = run_cli(
            ['gallery', '--model', 'Qwen Image 2.1 Turbo Text-to-Image Workflow', '--max-scan', '1', '--reply-format', 'json'],
            FakeNet(_gallery_routes(app_only)),
        )
        self.assertEqual(res_exact_app.code, 0, res_exact_app.err)
        self.assertEqual(json.loads(res_exact_app.out)['count'], 1)

    def test_base_model_family_match_zero_match_hint_and_flag_limits(self) -> None:
        res_family = run_cli(['gallery-search', '--base-model', 'Flux', '--max-scan', '1', '--reply-format', 'json'], FakeNet(_gallery_routes()))
        self.assertEqual(res_family.code, 0, res_family.err)
        payload = json.loads(res_family.out)
        self.assertEqual(payload['count'], 1)
        self.assertEqual(payload['results'][0]['matched_resource'], 'FLUX.2 D')

        res_hint = run_cli(['gallery-search', '--model', 'Flux', '--max-scan', '1'], FakeNet(_gallery_routes()))
        self.assertEqual(res_hint.code, 0, res_hint.err)
        self.assertIn('--base-model', res_hint.out)
        self.assertIn('Flux', res_hint.out)

        for argv in (
            ['gallery', '--model', 'qwen', '--max-scan', '999'],
            ['gallery-search', '--model', 'a', '--base-model', 'b'],
        ):
            with self.subTest(argv=argv):
                net = FakeNet()
                res = run_cli(argv, net)
                self.assertEqual(res.code, 2)
                self.assertEqual(net.requests, [])

    def test_cache_reuse_refresh_ttl_and_location_outside_cwd(self) -> None:
        def _assert_match(res, *, expected_hits: int) -> None:
            self.assertEqual(res.code, 0, res.err)
            payload = json.loads(res.out)
            self.assertEqual(payload['count'], 1)
            self.assertEqual(payload['results'][0]['id'], 478)
            self.assertEqual(payload['cache_hits'], expected_hits)

        with tempfile.TemporaryDirectory() as cache_dir:
            now = time.time()
            with mock.patch('time.time', return_value=now):
                net1 = FakeNet(_gallery_routes())
                r1 = run_cli(['gallery', '--model', 'qwen image 2.1', '--max-scan', '1', '--reply-format', 'json'], net1, env={'BIZYAIR_CACHE_DIR': cache_dir})
                _assert_match(r1, expected_hits=0)
                self.assertTrue(any('/creations/478/detail' in u for u in net1.urls()))

                net2 = FakeNet(_gallery_routes())
                r2 = run_cli(['gallery', '--model', 'qwen image 2.1', '--max-scan', '1', '--reply-format', 'json'], net2, env={'BIZYAIR_CACHE_DIR': cache_dir})
                _assert_match(r2, expected_hits=1)
                self.assertFalse(any('/creations/478/detail' in u for u in net2.urls()))

                net3 = FakeNet(_gallery_routes())
                r3 = run_cli(['gallery', '--model', 'qwen image 2.1', '--max-scan', '1', '--refresh', '--reply-format', 'json'], net3, env={'BIZYAIR_CACHE_DIR': cache_dir})
                _assert_match(r3, expected_hits=0)
                self.assertTrue(any('/creations/478/detail' in u for u in net3.urls()))

            with mock.patch('time.time', return_value=now + 60 * 60 * 24 * 30):
                net_expired = FakeNet(_gallery_routes())
                r_exp = run_cli(['gallery', '--model', 'qwen image 2.1', '--max-scan', '1', '--reply-format', 'json'], net_expired, env={'BIZYAIR_CACHE_DIR': cache_dir})
                _assert_match(r_exp, expected_hits=0)
                self.assertTrue(any('/creations/478/detail' in u for u in net_expired.urls()))

        with tempfile.TemporaryDirectory() as workdir, tempfile.TemporaryDirectory() as state_dir:
            res_loc = run_cli(
                ['gallery', '--model', 'qwen image 2.1', '--max-scan', '1', '--reply-format', 'json'],
                FakeNet(_gallery_routes()),
                cwd=workdir,
                env={'BIZYAIR_CACHE_DIR': None, 'BIZYAIR_STATE_DIR': state_dir},
            )
            self.assertEqual(res_loc.code, 0, res_loc.err)
            self.assertEqual(os.listdir(workdir), [])
            self.assertTrue(os.listdir(state_dir))


class GalleryAppWorksTest(unittest.TestCase):
    def test_resolves_version_or_model_id_and_handles_dict_or_array_pages(self) -> None:
        routes_ver = {
            'https://meta.bizyair.ai/v1/webapp/58001/detail': envelope({'id': 58001, 'name': 'App', 'ref_bizy_model_id': 1}),
            'https://meta.bizyair.ai/v1/creations/bizy_model_version/58001': envelope({'list': [{'id': 1, 'name': 'W1'}], 'total': 25}),
        }
        res_ver = run_cli(['gallery-app-works', '58001', '--reply-format', 'json'], FakeNet(routes_ver))
        self.assertEqual(res_ver.code, 0, res_ver.err)
        payload_ver = json.loads(res_ver.out)
        self.assertEqual(payload_ver['app']['bizy_model_version_id'], '58001')
        self.assertEqual(payload_ver['total'], 25)
        self.assertEqual(payload_ver['results'][0]['name'], 'W1')

        routes_arr = {
            'https://meta.bizyair.ai/v1/webapp/58000/detail': (404, {'message': 'not found'}),
            'https://meta.bizyair.ai/v1/webapp/58001/detail': (404, {'message': 'not found'}),
            'https://meta.bizyair.ai/v1/bizy_models/community': envelope({
                'list': [{'id': 58000, 'name': 'Cool App', 'type': 'Application', 'versions': [{'id': 58001}]}],
                'total': 1,
            }),
            'https://meta.bizyair.ai/v1/creations/bizy_model_version/58001': envelope([{'id': 1, 'name': 'W1'}, {'id': 2, 'name': 'W2'}]),
        }
        net_arr = FakeNet(routes_arr)
        res_arr = run_cli(['gallery-app-works', '58000', '--reply-format', 'json'], net_arr)
        self.assertEqual(res_arr.code, 0, res_arr.err)
        payload_arr = json.loads(res_arr.out)
        self.assertEqual(payload_arr['app']['bizy_model_version_id'], '58001')
        self.assertEqual(payload_arr['app']['bizy_model_id'], '58000')
        self.assertEqual(len(payload_arr['results']), 2)
        self.assertTrue(any('/creations/bizy_model_version/58001' in u for u in net_arr.urls()))

    def test_empty_page_with_nonzero_total_and_bad_sort_rejection(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/webapp/58718/detail': envelope({'id': 58718, 'name': 'App'}),
            'https://meta.bizyair.ai/v1/creations/bizy_model_version/58718': envelope({'list': [], 'total': 12}),
        }
        res_empty = run_cli(['gallery-app-works', '58718', '--reply-format', 'json'], FakeNet(routes))
        self.assertEqual(res_empty.code, 0, res_empty.err)
        payload = json.loads(res_empty.out)
        self.assertEqual((payload['total'], payload['results']), (12, []))
        self.assertNotIn('note', payload)

        routes_zero = {**routes, 'https://meta.bizyair.ai/v1/creations/bizy_model_version/58718': envelope({'list': [], 'total': 0})}
        res_zero = run_cli(['gallery-app-works', '58718', '--reply-format', 'json'], FakeNet(routes_zero))
        self.assertEqual(res_zero.code, 0, res_zero.err)
        payload_zero = json.loads(res_zero.out)
        self.assertEqual((payload_zero['total'], payload_zero['results']), (0, []))
        self.assertIn('note', payload_zero)

        net_bad = FakeNet()
        res_bad = run_cli(['gallery-app-works', '58718', '--sort', 'Hot'], net_bad)
        self.assertEqual(res_bad.code, 2)
        self.assertEqual(net_bad.requests, [])
        self.assertIn('Recently', res_bad.err)
        self.assertIn('Recommend', res_bad.err)


class MyGeneratedTest(unittest.TestCase):
    def _routes(self, outputs: list[dict], published: dict[int, int]) -> dict:
        creations = [
            {'id': work_id, 'objects': [{'comfy_task_output_id': output_id}]}
            for output_id, work_id in published.items()
        ]
        return {
            'https://meta.bizyair.ai/v1/user/info': envelope({'id': 'u1'}),
            'https://meta.bizyair.ai/v1/creations/my': envelope({'list': creations, 'total': len(creations)}),
            'https://meta.bizyair.ai/v1/userspace/u1/task/outputs': envelope({'outputs': outputs, 'total': len(outputs)}),
        }

    def test_output_status_classification_and_filters_via_cli(self) -> None:
        outputs = [
            OUTPUT_ITEM,
            dict(OUTPUT_ITEM, id=11328, comfy_task_output_id=8291),
            dict(OUTPUT_ITEM, id=11329, expired_at='2000-01-01T00:00:00Z'),
            dict(OUTPUT_ITEM, id=11330, task_type='PLAYGROUND', comfy_task_output_id=None),
            dict(OUTPUT_ITEM, id=11331, output_ext='.mp4', object_url='https://x/v.mp4'),
        ]
        net_all = FakeNet(self._routes(outputs, {11327: 509, 8291: 999}))
        res_all = run_cli(['my-profile', 'generated', '--reply-format', 'json'], net_all)
        self.assertEqual(res_all.code, 0, res_all.err)
        self.assertEqual(net_all.query_values('type'), ['WEBAPP', 'API'])
        by_id = {row['output_id']: row for row in json.loads(res_all.out)['results']}

        self.assertEqual(by_id[11327]['status'], 'published')
        self.assertEqual(by_id[11327]['work_url'], 'https://www.bizyair.ai/creation/509')
        self.assertFalse(by_id[11327]['expired'])

        self.assertEqual(by_id[11328]['status'], 'unpublished')
        self.assertIsNone(by_id[11328]['work_url'])

        self.assertTrue(by_id[11329]['expired'])
        self.assertEqual((by_id[11330]['task_type'], by_id[11330]['status']), ('PLAYGROUND', 'unpublished'))

        self.assertEqual(by_id[11331]['kind'], 'video')
        self.assertEqual(by_id[11331]['url'], 'https://x/v.mp4')

        res_unpub = run_cli(
            ['my-profile', 'generated', '--status', 'unpublished', '--reply-format', 'json'],
            FakeNet(self._routes([OUTPUT_ITEM, dict(OUTPUT_ITEM, id=11201), dict(OUTPUT_ITEM, id=11202, task_type='PLAYGROUND')], {11201: 509})),
        )
        self.assertEqual(res_unpub.code, 0, res_unpub.err)
        self.assertEqual([r['output_id'] for r in json.loads(res_unpub.out)['results']], [11327, 11202])

        for argv in (
            ['my-profile', 'generated', '--status', 'draft'],
            ['my-profile', 'generated', '--type', 'COMFYUI'],
        ):
            with self.subTest(argv=argv):
                net_bad = FakeNet()
                res_bad = run_cli(argv, net_bad)
                self.assertEqual(res_bad.code, 2)
                self.assertEqual(net_bad.requests, [])

    def test_incomplete_published_scan_marks_unknown(self) -> None:
        routes_inc = {
            'https://meta.bizyair.ai/v1/user/info': envelope({'id': 'u1'}),
            'https://meta.bizyair.ai/v1/creations/my': (500, {'message': 'boom'}),
            'https://meta.bizyair.ai/v1/userspace/u1/task/outputs': envelope({'outputs': [OUTPUT_ITEM], 'total': 1}),
        }
        res_inc = run_cli(['my-profile', 'generated', '--reply-format', 'json'], FakeNet(routes_inc))
        self.assertEqual(res_inc.code, 0, res_inc.err)
        self.assertEqual(json.loads(res_inc.out)['results'][0]['status'], 'unknown')

        res_user_err = run_cli(
            ['my-profile', 'generated'],
            FakeNet({'https://meta.bizyair.ai/v1/user/info': (500, {'message': 'upstream timeout'})}),
        )
        self.assertEqual(res_user_err.code, 1)
        self.assertIn('REMOTE_REQUEST_FAILED', res_user_err.err)
        self.assertIn('upstream timeout', res_user_err.err)
        self.assertNotIn('confirm the API Key is valid', res_user_err.err)

    def test_gallery_detail_renders_video_as_link_and_image_as_markdown_image(self) -> None:
        routes = {
            'https://meta.bizyair.ai/v1/creations/869/detail': envelope({
                'id': 869,
                'name': 'City Vlog',
                'objects': [{'key': 'https://storage.bizyair.ai/v.mp4', 'ext': '.mp4'}],
            }),
            'https://meta.bizyair.ai/v1/creations/870/detail': envelope({
                'id': 870,
                'name': 'Poster Still',
                'objects': [{'key': 'https://storage.bizyair.ai/p.png', 'ext': '.png'}],
            }),
        }
        res_vid = run_cli(['gallery-detail', '869'], FakeNet(routes))
        self.assertEqual(res_vid.code, 0, res_vid.err)
        self.assertIn('https://storage.bizyair.ai/v.mp4', res_vid.out)
        self.assertNotIn('![Work 869](', res_vid.out)

        res_img = run_cli(['gallery-detail', '870'], FakeNet(routes))
        self.assertEqual(res_img.code, 0, res_img.err)
        self.assertIn('![Work 870](https://storage.bizyair.ai/p.png)', res_img.out)


if __name__ == '__main__':
    unittest.main()
