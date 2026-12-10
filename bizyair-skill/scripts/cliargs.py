from __future__ import annotations
import argparse
from pathlib import Path


def parser(command: str, *, reply_format: bool=True) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog=f'cli.py {command}', allow_abbrev=False)
    p.add_argument('--api-key')
    if reply_format:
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


def flag_or_positional(p: argparse.ArgumentParser, flag: str) -> None:
    p.add_argument(flag, default='')
    p.add_argument(flag.lstrip('-').replace('-', '_'), nargs='?', default=argparse.SUPPRESS)
