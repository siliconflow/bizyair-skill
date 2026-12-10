from __future__ import annotations
import argparse, json, sys

import batch
import cliargs
import dispatch_common


def cmd_menu(rest: list[str], *, modality: str) -> None:
    args = cliargs.parser(f'{modality}-menu').parse_args(rest)
    if args.reply_format == 'json':
        payload = dispatch_common.build_image_menu_payload() if modality == 'image' else dispatch_common.build_video_menu_payload()
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(dispatch_common.build_image_menu_message() if modality == 'image' else dispatch_common.build_video_menu_message(), end='')


def batch_json(text: str) -> str:
    return cliargs.utf8_text(text[1:]) if text.startswith('@') and len(text) > 1 else text


def cmd_batch(rest: list[str], *, command: str) -> None:
    p = cliargs.parser(command, reply_format=False)
    p.add_argument('--model')
    p.add_argument('--scene')
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument('--batch-json', type=batch_json, help='Inline tasks, or @<file> to read them from a UTF-8 file')
    source.add_argument('--batch-json-file', dest='batch_json', type=cliargs.utf8_text, help='Read the tasks from a UTF-8 file')
    p.add_argument('--batch-concurrency', type=cliargs.positive_int)
    p.add_argument('--batch-concurrency-approved', action='store_true')
    p.add_argument('--batch-task-count-approved', action='store_true')
    if command == 'batch-run':
        p.add_argument('--confirm-run', action='store_true')
    args = p.parse_args(rest)
    if command == 'batch-prefill':
        batch.handle_batch_prefill(args)
        return
    if not args.confirm_run:
        batch.handle_batch_prefill(args)
        sys.stdout.flush()
        print(json.dumps({'error': 'CONFIRM_REQUIRED', 'message': 'Nothing was submitted. After reviewing the parameter card above, rerun the same command with --confirm-run at the end.'}, ensure_ascii=False), file=sys.stderr)
        sys.exit(3)
    batch.handle_batch_run(args)


def cmd_batch_status(rest: list[str]) -> None:
    p = cliargs.parser('batch-status')
    p.add_argument('target', nargs='?', help='A batch directory or batch-status.json; omit to use the latest batch')
    args = p.parse_args(rest)
    batch.handle_batch_status(args.target, args.reply_format)


def main():
    p = argparse.ArgumentParser(description='BizyAir batch worker processes', allow_abbrev=False)
    p.add_argument('--batch-worker-file')
    p.add_argument('--batch-watchdog-file')
    p.add_argument('--batch-worker-pid', type=int)
    args = p.parse_args()
    if args.batch_watchdog_file:
        batch.handle_batch_watchdog(args.batch_watchdog_file, args.batch_worker_pid)
    elif args.batch_worker_file:
        batch.handle_batch_worker(args.batch_worker_file)


if __name__ == '__main__':
    main()
