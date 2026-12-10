from __future__ import annotations
import argparse
import json
import re
import sys
import urllib.parse
from common import BIZYAIR_INFO_HOSTS

PAGES = {
    ('community', 'app'): 'app',
    ('community', 'models', 'publicity'): 'model',
    ('community', 'models', 'my'): 'my_model',
    ('creation',): 'creation',
}

BATCH_TASK = {'endpoint', 'app', 'model', 'number'}

ACCEPTS = {
    'info': {'app', 'model', 'my_model', 'number'},
    'download-workflow': {'app', 'model', 'my_model', 'number'},
    'prefill': {'app', 'model', 'number'},
    'run': {'app', 'model', 'number'},
    'gallery-app-works': {'app', 'model', 'number'},
    'model-detail': {'model', 'my_model', 'number'},
    'gallery-detail': {'creation', 'number'},
    'gallery-like': {'creation', 'number'},
    'gallery-favorite': {'creation', 'number'},
    'gallery-unfavorite': {'creation', 'number'},
    'batch-prefill': BATCH_TASK,
    'batch-run': BATCH_TASK,
    'status': {'token', 'number'},
    'outputs': {'token', 'number'},
    'modelzoo-status': {'token', 'number'},
    'modelzoo-run': {'endpoint'},
    'modelzoo-price': {'endpoint'},
    'modelzoo-detail': {'endpoint'},
}


def parse_target(raw: str) -> tuple[str, str]:
    text = str(raw or '').strip()
    if re.fullmatch('[0-9]+', text):
        return 'number', text
    linked = '://' in text or text.split('/', 1)[0] in BIZYAIR_INFO_HOSTS
    if linked:
        url = urllib.parse.urlparse(text if '://' in text else '//' + text)
        if url.hostname not in BIZYAIR_INFO_HOSTS:
            raise argparse.ArgumentTypeError(f'Only bizyair.ai links are supported: {text}')
        path, query = url.path, url.query
    else:
        path, _, query = text.partition('?')
    segments = [part for part in path.split('/') if part]
    kind = PAGES.get(tuple(segments[:-1]))
    if kind and segments[-1].isdecimal():
        return kind, segments[-1]
    draft = urllib.parse.parse_qs(query).get('id', [''])[0]
    if segments == ['comfy-ui'] and draft.isdecimal():
        return 'draft', draft
    if linked:
        raise argparse.ArgumentTypeError(f'This link does not point at an app, model, workflow or creation page: {text}')
    if re.fullmatch(r'[\w.-]+(/[\w.-]+)+', text):
        return 'endpoint', text
    if re.fullmatch(r'[\w.-]+', text):
        return 'token', text
    raise argparse.ArgumentTypeError(f'Cannot recognize this target: {text}')


def resolve_target(raw: str, command: str) -> tuple[str, str]:
    try:
        kind, object_id = parse_target(raw)
    except argparse.ArgumentTypeError as exc:
        fail('INVALID_TARGET', str(exc))
    if kind not in ACCEPTS[command]:
        use = sorted(name for name, kinds in ACCEPTS.items() if kind in kinds)
        hint = f'use {" / ".join(use)}' if use else 'no command takes it; use a community Workflow or AI app link'
        fail('WRONG_TARGET_KIND', f'`{command}` does not take a target of kind {kind} ({raw}); {hint}. Nothing was sent.', kind=kind)
    return kind, object_id


def fail(error: str, message: str, **extra) -> None:
    print(json.dumps({'error': error, 'message': message, **extra}, ensure_ascii=False), file=sys.stderr)
    raise SystemExit(2)
