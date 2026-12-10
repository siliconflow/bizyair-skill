from __future__ import annotations
import argparse
import re
import urllib.parse
from typing import Callable, NamedTuple
from common import BIZYAIR_INFO_HOSTS

PAGES = {
    ('community', 'app'): 'app',
    ('community', 'models', 'publicity'): 'model',
    ('community', 'models', 'my'): 'my_model',
    ('creation',): 'creation',
}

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
    'status': {'token', 'number'},
    'outputs': {'token', 'number'},
    'modelzoo-status': {'token', 'number'},
    'modelzoo-run': {'endpoint'},
    'modelzoo-price': {'endpoint'},
    'modelzoo-detail': {'endpoint'},
}


class Target(NamedTuple):
    kind: str
    id: str


def number(value: object) -> str | None:
    text = str(value if value is not None else '').strip()
    return text if re.fullmatch('[0-9]+', text) else None


def parse_target(raw: str) -> Target:
    text = str(raw or '').strip()
    if number(text):
        return Target('number', text)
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
        return Target(kind, segments[-1])
    draft = urllib.parse.parse_qs(query).get('id', [''])[0]
    if segments == ['comfy-ui'] and draft.isdecimal():
        return Target('draft', draft)
    if linked:
        raise argparse.ArgumentTypeError(f'This link does not point at an app, model, workflow or creation page: {text}')
    if re.fullmatch(r'[\w.-]+(/[\w.-]+)+', text):
        return Target('endpoint', text)
    if re.fullmatch(r'[\w.-]+', text):
        return Target('token', text)
    raise argparse.ArgumentTypeError(f'Cannot recognize this target: {text}')


def accepting(command: str) -> Callable[[str], Target]:
    def parse(raw: str) -> Target:
        try:
            found = parse_target(raw)
        except argparse.ArgumentTypeError as exc:
            raise argparse.ArgumentTypeError(f'INVALID_TARGET: {exc}') from None
        if found.kind not in ACCEPTS[command]:
            use = sorted(name for name, kinds in ACCEPTS.items() if found.kind in kinds)
            hint = f'use {" / ".join(use)}' if use else 'no command takes it; use a community Workflow or AI app link'
            raise argparse.ArgumentTypeError(f'WRONG_TARGET_KIND: `{command}` does not take a target of kind {found.kind} ({raw}); {hint}. Nothing was sent.')
        return found
    return parse
