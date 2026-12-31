from __future__ import annotations

import json
from typing import Any

import api
import cliargs
from common import DETAIL_URL, OUTPUTS_URL
from target import accepting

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


def _task_parser(command: str):
    p = cliargs.parser(command)
    p.add_argument('target', type=accepting(command))
    return p


def cmd_status(rest: list[str]) -> None:
    args = _task_parser('status').parse_args(rest)
    request_id = args.target.id
    result = _request(args.api_key, DETAIL_URL.format(request_id=request_id))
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

    if args.reply_format == 'markdown':
        print(payload['reply_markdown'])
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    if not payload['ok']:
        raise SystemExit(1)


def cmd_outputs(rest: list[str]) -> None:
    p = _task_parser('outputs')
    p.add_argument('-o', '--output', type=api.output_destination)
    args = p.parse_args(rest)
    request_id = args.target.id
    output_dir = args.output
    result = _request(args.api_key, OUTPUTS_URL.format(request_id=request_id))
    data = api.extract_result_data(result) if api.result_is_ok(result) else {}
    outputs = (data or {}).get('outputs') or []
    media_outputs = [item for item in outputs if isinstance(item, dict) and item.get('object_url')]
    error_outputs = [
        item for item in outputs
        if isinstance(item, dict) and (item.get('error_msg') or (item.get('error_type') and item.get('error_type') != 'NOT_ERROR'))
    ]
    payload: dict[str, Any] = {
        'action': 'outputs',
        'request_id': request_id,
        'ok': api.result_is_ok(result),
        'count': len(media_outputs),
        'outputs': outputs,
    }
    if error_outputs:
        payload['task_errors'] = [
            {'error_type': item.get('error_type'), 'error_msg': item.get('error_msg')}
            for item in error_outputs
        ]
    if not api.result_is_ok(result):
        payload['error'] = 'REMOTE_REQUEST_FAILED'
        payload['message'] = api.request_error_message(result)
        payload['http_status'] = result.get('status')
    else:
        if media_outputs:
            detail = _request(args.api_key, DETAIL_URL.format(request_id=request_id))
            if api.result_is_ok(detail):
                payload['expired_at'] = ((api.extract_result_data(detail) or {}).get('expired_at'))
        if output_dir and media_outputs:
            try:
                manifest = api.save_outputs(media_outputs, output_dir, request_id)
                payload['saved_files'] = manifest['saved_files']
                if manifest['download_errors']:
                    payload['download_error'] = '; '.join(str(error['error']) for error in manifest['download_errors'])
            except Exception as exc:
                payload['download_error'] = str(exc)
            if payload.get('download_error'):
                payload['hint'] = 'The task itself succeeded and the output URLs still work. Choose a different output path or directory and rerun outputs; never rerun the task.'

    if not payload['ok']:
        lines = [f"Lookup failed: {payload.get('message') or 'unknown error'}"]
        if payload.get('http_status') == 404:
            lines.append(f"If this is a ModelZoo request ID, outputs cannot find it; use `modelzoo-status {request_id}`.")
    else:
        lines = [f"Task `{request_id}` outputs: {len(media_outputs)}"]
        for item in media_outputs:
            url = item['object_url']
            ext = (item.get('output_ext') or '').lower()
            lines.append(f"![output]({url})" if ext in ('.png', '.jpg', '.jpeg', '.webp') else url)
        for item in error_outputs:
            err_type = item.get('error_type') or 'TASK_ERROR'
            err_msg = item.get('error_msg') or 'Task failed with no downloadable output.'
            lines.append(f"Task error ({err_type}): {err_msg}")
        if payload.get('expired_at') and not payload.get('saved_files'):
            lines.append(f"Links expire at {payload['expired_at']}; download them with -o if they are needed later.")
        if payload.get('saved_files'):
            lines.append('Downloaded: ' + ', '.join(payload['saved_files']))
        if payload.get('download_error'):
            lines.append(f"Download failed: {payload['download_error']}")
            lines.append(payload['hint'])
    payload['reply_markdown'] = '\n'.join(lines)

    if args.reply_format == 'markdown':
        print(payload['reply_markdown'])
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    if not payload['ok'] or payload.get('download_error') or (error_outputs and not media_outputs):
        raise SystemExit(1)


def cmd_upload(rest: list[str]) -> None:
    p = cliargs.parser('upload')
    p.add_argument('file')
    args = p.parse_args(rest)
    file_path = args.file
    url = api.upload_input_file(api.require_api_key(args.api_key), file_path)
    payload = {'action': 'upload', 'ok': True, 'local_path': file_path, 'access_url': url}
    payload['reply_markdown'] = f"Uploaded: {url}"
    if args.reply_format == 'markdown':
        print(payload['reply_markdown'])
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
