from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from _harness import FakeNet, issues_of, load_fixture, run_cli  # noqa: E402

RESPONSES = load_fixture('bugs', 'apps', 'responses_57656.json')


def _run(*argv: str):
    net = FakeNet(RESPONSES)
    return run_cli(list(argv), net), net


class B01PromptOverwritesNegativeTest(unittest.TestCase):
    def _assert_ambiguous_prompt_rejected(self, result, net: FakeNet) -> None:
        self.assertEqual(result.code, 2, result.out + result.err)
        self.assertEqual(net.posts(), [])
        issues = issues_of(result)
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0]['error'], 'INVALID_PARAM')
        self.assertEqual(issues[0]['param'], '--prompt')
        self.assertEqual(
            [field['key'] for field in issues[0]['text_fields']],
            ['7:CLIPTextEncode.text', '8:CLIPTextEncode.text'],
        )

    def test_prefill_prompt_refuses_ambiguous_positive_and_negative_fields(self) -> None:
        result, net = _run('prefill', '57656', '--prompt', 'x')
        self._assert_ambiguous_prompt_rejected(result, net)

    def test_run_without_confirm_prompt_refuses_ambiguous_fields(self) -> None:
        result, net = _run('run', '57656', '--prompt', 'x')
        self._assert_ambiguous_prompt_rejected(result, net)


class B02AppLinkInModelDetailTest(unittest.TestCase):
    def test_app_link_is_rejected_without_lookup(self) -> None:
        result, net = _run('model-detail', 'https://www.bizyair.ai/community/app/37774')
        self.assertEqual(result.code, 2, result.err)
        self.assertEqual(net.requests, [])

    def test_model_page_link_still_works(self) -> None:
        result, net = _run('model-detail', 'https://www.bizyair.ai/community/models/publicity/57656')
        self.assertEqual(result.code, 0, result.err)
        self.assertTrue(any('/bizy_models/57656/detail' in url for url in net.urls()))

    def test_bare_id_still_works(self) -> None:
        result, net = _run('model-detail', '57656')
        self.assertEqual(result.code, 0, result.err)
        self.assertTrue(any('/bizy_models/57656/detail' in url for url in net.urls()))


class B08LateParamErrorsTest(unittest.TestCase):
    def _assert_issue(self, expected_error: str, *flags: str) -> None:
        result, net = _run('run', '57656', *flags)
        self.assertEqual(result.code, 2, result.err)
        self.assertEqual(net.posts(), [])
        self.assertIn(expected_error, [issue['error'] for issue in issues_of(result)])

    def test_ambiguous_param_key_exits_2(self) -> None:
        self._assert_issue('AMBIGUOUS_PARAM', '--param', 'text=hi')

    def test_unknown_param_key_exits_2(self) -> None:
        self._assert_issue('UNKNOWN_PARAM', '--param', 'bogus=hi')

    def test_missing_image_file_exits_2(self) -> None:
        self._assert_issue('FILE_NOT_FOUND', '--image', './does-not-exist.png')


class B10WorkflowLinkedAppTest(unittest.TestCase):
    def test_search_result_does_not_claim_no_linked_app(self) -> None:
        result, _ = _run('search-workflows', 'flux2_klein_9b_v2', '--reply-format', 'markdown')
        self.assertEqual(result.code, 0, result.err)
        self.assertIn('57656', result.out)
        self.assertNotRegex(result.out, r'(?i)linked app:\s*no|view\s*/\s*export only|no linked app')

    def test_search_json_omits_unchecked_linked_app_claim(self) -> None:
        result, _ = _run('search-workflows', 'flux2_klein_9b_v2', '--reply-format', 'json')
        self.assertEqual(result.code, 0, result.err)
        payload = json.loads(result.out)
        item = next(r for r in payload['results'] if r['id'] == 57656)
        self.assertNotIn('has_linked_app', item)
        self.assertNotRegex(payload.get('reply_markdown', ''), r'(?i)linked app:\s*no|view\s*/\s*export only')


if __name__ == '__main__':
    unittest.main()
