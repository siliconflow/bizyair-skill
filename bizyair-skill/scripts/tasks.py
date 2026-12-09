from __future__ import annotations

import json
import sys
from typing import Any

import api
from common import DETAIL_URL, OUTPUTS_URL

STATUS_LABELS = {
    'Queuing': 'Queuing',
    'Preparing': 'Preparing environment',
    'Running': 'Running',
    'Success': 'Success',
    'Failed': 'Failed',
    'Canceled': 'Canceled',
}


def _request(api_key: str | None, url: str) -> dict[str, Any]:
    key = api.require_api_key(api_key)
    return api.safe_request_json('GET', url, key)


def _option(rest: list[str], flag: str) -> str | None:
    index = rest.index(flag) + 1 if flag in rest else len(rest)
    return rest[index] if index < len(rest) else None


def _positionals(rest: list[str], *, value_flags: set[str]) -> list[str]:
    positionals: list[str] = []
    index = 0
    while index < len(rest):
        flag = rest[index]
        if flag in value_flags:
            index += 2
            continue
        if not flag.startswith('-'):
            positionals.append(flag)
        index += 1
    return positionals


def _require_bare_id(request_id: str | None, usage: str) -> str:
    if not request_id:
        print(usage, file=sys.stderr)
        raise SystemExit(2)
    if '/' in request_id:
        print(json.dumps({
            'ok': False,
            'error': 'INVALID_REQUEST_ID',
            'message': f'Pass the bare request ID, not a link or path: {request_id}. The ID is the last path segment of the link.',
        }, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(2)
    return request_id


def cmd_status(rest: list[str]) -> None:
    positionals = _positionals(rest, value_flags={'--reply-format', '--api-key'})
    request_id = positionals[0] if positionals else None
    reply_format = 'json'
    if '--reply-format' in rest:
        reply_format = rest[rest.index('--reply-format') + 1]
    request_id = _require_bare_id(request_id, 'Usage: cli.py status <request_id> [--reply-format json|markdown]')

    result = _request(_option(rest, '--api-key'), DETAIL_URL.format(request_id=request_id))
    data = api.extract_result_data(result) if api.result_is_ok(result) else {}
    payload: dict[str, Any] = {
        'action': 'status',
        'request_id': request_id,
        'ok': api.result_is_ok(result),
        'status': (data or {}).get('status'),
        'data': data,
    }
    if not api.result_is_ok(result):
        payload['error'] = 'REMOTE_REQUEST_FAILED'
        payload['message'] = api.request_error_message(result)
        payload['http_status'] = result.get('status')
        if result.get('status') == 404:
            payload['hint'] = 'If this is a ModelZoo request ID, status cannot find it; use modelzoo-status <request_id>.'
    status = payload.get('status') or 'Unknown'
    payload['status_label'] = STATUS_LABELS.get(status, status)
    payload['reply_markdown'] = f"Task `{request_id}`: **{payload['status_label']}**" if payload['ok'] else f"Lookup failed: {payload.get('message')}"
    if payload.get('hint'):
        payload['reply_markdown'] += f"\n{payload['hint']}"

    if reply_format == 'markdown':
        print(payload['reply_markdown'])
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    if not payload['ok']:
        raise SystemExit(1)


def cmd_outputs(rest: list[str]) -> None:
    positionals = _positionals(rest, value_flags={'--reply-format', '-o', '--output', '--api-key'})
    request_id = positionals[0] if positionals else None
    reply_format = 'json'
    output_dir = None
    index = 0
    while index < len(rest):
        flag = rest[index]
        if flag == '--reply-format' and index + 1 < len(rest):
            reply_format = rest[index + 1]
            index += 2
            continue
        if flag in {'-o', '--output'} and index + 1 < len(rest):
            output_dir = rest[index + 1]
            index += 2
            continue
        index += 1
    request_id = _require_bare_id(request_id, 'Usage: cli.py outputs <request_id> [-o dir] [--reply-format json|markdown]')

    result = _request(_option(rest, '--api-key'), OUTPUTS_URL.format(request_id=request_id))
    data = api.extract_result_data(result) if api.result_is_ok(result) else {}
    outputs = (data or {}).get('outputs') or []
    payload: dict[str, Any] = {
        'action': 'outputs',
        'request_id': request_id,
        'ok': api.result_is_ok(result),
        'count': len(outputs),
        'outputs': outputs,
    }
    if not api.result_is_ok(result):
        payload['error'] = 'REMOTE_REQUEST_FAILED'
        payload['message'] = api.request_error_message(result)
        payload['http_status'] = result.get('status')
    else:
        if outputs:
            detail = _request(_option(rest, '--api-key'), DETAIL_URL.format(request_id=request_id))
            if api.result_is_ok(detail):
                payload['expired_at'] = ((api.extract_result_data(detail) or {}).get('expired_at'))
        if output_dir:
            try:
                payload['saved_files'] = api.download_outputs(outputs, api.task_output_dir(output_dir, request_id))
            except Exception as exc:
                payload['download_error'] = str(exc)
                payload['hint'] = 'The task itself succeeded and the output URLs still work. Fix the directory and rerun outputs; never rerun the task.'

    lines = [f"Task `{request_id}` outputs: {len(outputs)}"]
    for item in outputs:
        url = item.get('object_url')
        if not url:
            continue
        ext = (item.get('output_ext') or '').lower()
        lines.append(f"![output]({url})" if ext in ('.png', '.jpg', '.jpeg', '.webp') else url)
    if payload.get('expired_at'):
        lines.append(f"Links expire at {payload['expired_at']}; download them with -o if they are needed later.")
    if payload.get('saved_files'):
        lines.append('Downloaded: ' + ', '.join(payload['saved_files']))
    if payload.get('download_error'):
        lines.append(f"Download failed: {payload['download_error']}")
        lines.append(payload['hint'])
    payload['reply_markdown'] = '\n'.join(lines)

    if reply_format == 'markdown':
        print(payload['reply_markdown'])
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    if not payload['ok'] or payload.get('download_error'):
        raise SystemExit(1)


def cmd_upload(rest: list[str]) -> None:
    file_path = next(iter(_positionals(rest, value_flags={'--reply-format', '--api-key'})), None)
    reply_format = 'json'
    if '--reply-format' in rest:
        reply_format = rest[rest.index('--reply-format') + 1]
    if not file_path:
        print('Usage: cli.py upload <local file>', file=sys.stderr)
        raise SystemExit(2)

    url = api.upload_input_file(api.require_api_key(_option(rest, '--api-key')), file_path)
    payload = {'action': 'upload', 'ok': True, 'local_path': file_path, 'access_url': url}
    payload['reply_markdown'] = f"Uploaded: {url}"
    if reply_format == 'markdown':
        print(payload['reply_markdown'])
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
