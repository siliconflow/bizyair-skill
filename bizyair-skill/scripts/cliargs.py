from __future__ import annotations
import argparse
from pathlib import Path
from common import MODEL_TYPES


def parser(command: str, *, reply_format: bool | str=True) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog=f'cli.py {command}', allow_abbrev=False)
    p.add_argument('--api-key')
    if reply_format == 'json':
        p.add_argument('--reply-format', choices=('json',), default='json')
    elif reply_format:
        p.add_argument('--reply-format', choices=('markdown', 'json'), default='markdown')
    return p


def positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        value = 0
    if value < 1:
        raise argparse.ArgumentTypeError(f'expected an integer >= 1, got {text!r}')
    return value


def utf8_text(path: str) -> str:
    try:
        return Path(path).expanduser().read_text(encoding='utf-8-sig')
    except (OSError, UnicodeDecodeError) as exc:
        raise argparse.ArgumentTypeError(f'cannot read {path} as UTF-8 text: {exc}') from None


def comma_list(text: str) -> list[str]:
    return [part.strip() for part in text.replace('，', ',').split(',') if part.strip()]


def model_type(allowed: tuple[str, ...]=MODEL_TYPES):
    def parse(text: str) -> str:
        found = {kind.lower(): kind for kind in allowed}.get(text.strip().lower())
        if not found:
            raise argparse.ArgumentTypeError(f'unknown model type {text!r}; use one of: {", ".join(allowed)}')
        return found
    return parse


def model_type_list(text: str) -> list[str]:
    return [model_type()(part) for part in comma_list(text)]


def flag_or_positional(p: argparse.ArgumentParser, flag: str) -> None:
    p.add_argument(flag, default='')
    p.add_argument(flag.lstrip('-').replace('-', '_'), nargs='?', default=argparse.SUPPRESS)
