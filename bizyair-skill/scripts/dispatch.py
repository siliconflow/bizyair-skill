from __future__ import annotations
import argparse, json, sys
from pathlib import Path

import batch
import dispatch_common

def _batch_input_error(code: str, message: str) -> None:
    print(json.dumps({'error': code, 'message': message}, ensure_ascii=False, indent=2), file=sys.stderr)
    sys.exit(2)

def resolve_batch_json_input(batch_json: str | None, batch_json_file: str | None) -> str | None:
    inline = batch_json if batch_json is not None else None
    if inline and batch_json_file:
        _batch_input_error('INVALID_BATCH_INPUT', 'Use either --batch-json or --batch-json-file, not both.')
    source_path = batch_json_file
    if not source_path and inline and str(inline).startswith('@') and len(str(inline)) > 1:
        source_path = str(inline)[1:]
    if not source_path:
        return inline
    path = Path(str(source_path)).expanduser()
    try:
        text = path.read_text(encoding='utf-8-sig')
    except (OSError, UnicodeDecodeError) as exc:
        _batch_input_error('BATCH_JSON_FILE_UNREADABLE', f'Cannot read batch JSON file {path}: {exc}')
    if not text.strip():
        _batch_input_error('EMPTY_BATCH_JSON', f'Batch JSON file {path} is empty.')
    return text

def main():
    p = argparse.ArgumentParser(description='BizyAir menus and batch runs')
    p.add_argument('--api-key')
    p.add_argument('--image-menu', action='store_true')
    p.add_argument('--video-menu', action='store_true')
    p.add_argument('--json', action='store_true', help='Print the menu as structured JSON instead of conversational text')
    p.add_argument('--model')
    p.add_argument('--scene')
    p.add_argument('--batch-json')
    p.add_argument('--batch-json-file', help='Read the batch JSON payload from a UTF-8 file instead of passing it inline')
    p.add_argument('--batch-prefill', action='store_true')
    p.add_argument('--batch-run', action='store_true')
    p.add_argument('--batch-concurrency', type=int)
    p.add_argument('--batch-concurrency-approved', action='store_true')
    p.add_argument('--batch-task-count-approved', action='store_true')
    p.add_argument('--batch-worker-file', help=argparse.SUPPRESS)
    p.add_argument('--batch-watchdog-file', help=argparse.SUPPRESS)
    p.add_argument('--batch-worker-pid', type=int, help=argparse.SUPPRESS)
    p.add_argument('--batch-status', nargs='?', const='', default=None, help='Read a batch status file or batch directory; omit the value to use the latest batch')
    p.add_argument('--confirm-run', action='store_true')
    args = p.parse_args()
    args.batch_json = resolve_batch_json_input(args.batch_json, args.batch_json_file)
    if args.image_menu:
        if args.json:
            print(json.dumps(dispatch_common.build_image_menu_payload(), ensure_ascii=False, indent=2))
        else:
            print(dispatch_common.build_image_menu_message(), end='')
        return
    if args.video_menu:
        if args.json:
            print(json.dumps(dispatch_common.build_video_menu_payload(), ensure_ascii=False, indent=2))
        else:
            print(dispatch_common.build_video_menu_message(), end='')
        return
    if args.batch_watchdog_file:
        batch.handle_batch_watchdog(args.batch_watchdog_file, args.batch_worker_pid)
        return
    if args.batch_worker_file:
        batch.handle_batch_worker(args.batch_worker_file)
        return
    if args.batch_status is not None:
        batch.handle_batch_status(args.batch_status)
        return
    if not args.batch_json:
        print(json.dumps({'error': 'MISSING_BATCH_JSON', 'message': 'Use --batch-json together with --batch-prefill or --batch-run'}, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(2)
    if args.batch_run and args.batch_concurrency is not None and args.batch_concurrency < 1:
        print(json.dumps({'error': 'BATCH_CONCURRENCY_INVALID', 'message': '--batch-concurrency must be an integer >= 1', 'requested_concurrency': args.batch_concurrency}, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(2)
    if args.batch_prefill == args.batch_run:
        print(json.dumps({'error': 'INVALID_BATCH_MODE', 'message': 'Use exactly one of --batch-prefill or --batch-run with --batch-json'}, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(2)
    if args.confirm_run and args.batch_prefill:
        print(json.dumps({'error': 'INVALID_BATCH_FLAG_COMBINATION', 'message': '--confirm-run is only valid with --batch-run.'}, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(2)
    if args.batch_prefill:
        batch.handle_batch_prefill(args)
        return
    if not args.confirm_run:
        batch.handle_batch_prefill(args)
        sys.stdout.flush()
        print(json.dumps({'error': 'CONFIRM_REQUIRED', 'message': 'Nothing was submitted. After reviewing the parameter card above, rerun the same command with --confirm-run at the end.'}, ensure_ascii=False), file=sys.stderr)
        sys.exit(3)
    batch.handle_batch_run(args)


if __name__ == '__main__':
    main()
