from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, envelope, run_cli  # noqa: E402
import gallery  # noqa: E402

ITEM = {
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


class SummarizeOutputTest(unittest.TestCase):
    def test_published_matches_output_row_id_not_comfy_id(self) -> None:
        # comfy_task_output_id stored on a published work maps to outputs[].id
        summary = gallery.summarize_output(ITEM, {11327: 509})
        self.assertEqual(summary['status'], 'published')
        self.assertEqual(summary['work_id'], 509)
        self.assertEqual(summary['work_url'], 'https://www.bizyair.ai/creation/509')
        self.assertFalse(summary['expired'])

    def test_matching_comfy_id_does_not_count_as_published(self) -> None:
        summary = gallery.summarize_output(ITEM, {8291: 509})
        self.assertEqual(summary['status'], 'unpublished')
        self.assertIsNone(summary['work_url'])

    def test_expired_flag(self) -> None:
        item = dict(ITEM, expired_at='2000-01-01T00:00:00Z')
        self.assertTrue(gallery.summarize_output(item, {})['expired'])

    def test_incomplete_published_scan_is_unknown(self) -> None:
        summary = gallery.summarize_output(ITEM, {}, published_complete=False)
        self.assertEqual(summary['status'], 'unknown')

    def test_modelzoo_output_is_not_publishable(self) -> None:
        item = dict(ITEM, task_type='PLAYGROUND', comfy_task_output_id=None)
        summary = gallery.summarize_output(item, {})
        self.assertFalse(summary['publishable'])
        self.assertEqual(summary['status'], 'not_publishable')

    def test_kind_and_url(self) -> None:
        video = dict(ITEM, output_ext='.mp4', object_url='https://x/v.mp4')
        summary = gallery.summarize_output(video, {})
        self.assertEqual(summary['kind'], 'video')
        self.assertEqual(summary['url'], 'https://x/v.mp4')


class MarkdownTest(unittest.TestCase):
    def test_badges_without_publish_hint(self) -> None:
        payload = {
            'query': {'status': 'all'},
            'counts': {'total': 2, 'scanned': 2, 'published': 1, 'unpublished': 1},
            'results': [
                gallery.summarize_output(ITEM, {11327: 509}),
                gallery.summarize_output(dict(ITEM, id=11205, task_name='MiniMax H3'), {}),
            ],
        }
        text = gallery.build_my_generated_markdown(payload)
        self.assertIn('✅ published', text)
        self.assertIn('⬜ unpublished', text)
        self.assertIn('https://www.bizyair.ai/creation/509', text)
        self.assertNotIn('gallery-publish', text)
        self.assertNotIn('Publish:', text)

    def test_empty_state(self) -> None:
        text = gallery.build_my_generated_markdown({'query': {'status': 'published'}, 'counts': {}, 'results': []})
        self.assertIn('No works under this filter', text)


class CommandTest(unittest.TestCase):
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

    def test_status_filter_unpublished(self) -> None:
        net = FakeNet(self._routes([ITEM, dict(ITEM, id=11201)], {11201: 509}))
        result = run_cli(['my-profile', 'generated', '--status', 'unpublished', '--reply-format', 'json'], net)
        self.assertEqual(result.code, 0, result.err)
        payload = json.loads(result.out)
        self.assertEqual(payload['count'], 1)
        self.assertEqual(payload['results'][0]['output_id'], 11327)

    def test_unpublished_filter_skips_modelzoo(self) -> None:
        net = FakeNet(self._routes([dict(ITEM, task_type='PLAYGROUND')], {}))
        result = run_cli(['my-profile', 'generated', '--status', 'unpublished', '--reply-format', 'json'], net)
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(json.loads(result.out)['results'], [])

    def test_bad_status_exits_2(self) -> None:
        net = FakeNet()
        result = run_cli(['my-profile', 'generated', '--status', 'draft'], net)
        self.assertEqual(result.code, 2)
        self.assertEqual(net.requests, [])

    def test_bad_type_exits_2(self) -> None:
        net = FakeNet()
        result = run_cli(['my-profile', 'generated', '--type', 'COMFYUI'], net)
        self.assertEqual(result.code, 2)
        self.assertEqual(net.requests, [])

    def test_publish_flag_is_rejected(self) -> None:
        net = FakeNet()
        result = run_cli(['my-profile', 'generated', '--publish', '814', '--name', 'Title'], net)
        self.assertEqual(result.code, 2)
        self.assertIn('GALLERY_PUBLISH_REMOVED', result.err)
        self.assertEqual(net.requests, [])

    def test_gallery_publish_command_is_rejected(self) -> None:
        net = FakeNet()
        result = run_cli(['gallery-publish', '--output-id', '814'], net)
        self.assertEqual(result.code, 2)
        self.assertIn('GALLERY_PUBLISH_REMOVED', result.err)
        self.assertEqual(net.requests, [])


if __name__ == '__main__':
    unittest.main()
