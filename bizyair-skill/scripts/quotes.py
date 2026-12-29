from __future__ import annotations

import json
import os
from pathlib import Path
import re
import secrets
import sys
import time
from typing import Any

import common
import paths

QUOTE_VERSION = 1
QUOTE_TTL_SECONDS = 900
QUOTE_ID_PATTERN = re.compile(r'^q_[0-9a-f]{8}$')


def fail(code: str, message: str, *, exit_code: int = 2, **extra: Any) -> None:
    payload: dict[str, Any] = {'error': code, 'message': message, 'submitted': False, **extra}
    print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr)
    sys.exit(exit_code)


def _quote_path(quote_id: str) -> Path:
    return paths.resolve_quotes_dir() / f'{quote_id}.json'


def _claim_path(quote_id: str) -> Path:
    return paths.resolve_quotes_dir() / f'{quote_id}.claimed'


def _ensure_private_dir(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        os.chmod(directory, 0o700)
    except OSError:
        pass


def _write_json_private(path: Path, data: dict[str, Any]) -> None:
    _ensure_private_dir(path.parent)
    tmp = path.with_name(f'.{path.name}.{os.getpid()}.{time.time_ns()}.tmp')
    try:
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            handle.write(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def is_valid_quote_id(quote_id: str | None) -> bool:
    return bool(quote_id and QUOTE_ID_PATTERN.fullmatch(str(quote_id).strip()))


def normalize_media(media: dict[str, list[str]]) -> dict[str, list[str]]:
    return {
        kind: [str(Path(p).expanduser().resolve()) for p in (files or [])]
        for kind, files in media.items()
    }


def quoted_usd(price: dict[str, Any] | None) -> float | None:
    if not isinstance(price, dict):
        return None
    raw = price.get('usd')
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return round(float(raw), 3)
    return None


def credits_to_rounded_usd(credits: Any) -> float | None:
    if credits is None:
        return None
    amount = common.credits_to_usd(credits)
    return None if amount is None else round(float(amount), 3)


def verify_live_price(quote_id: str, prior_usd: float | None, live_credits: Any, *, task_index: int | None = None) -> None:
    live_usd = credits_to_rounded_usd(live_credits)
    extra: dict[str, Any] = {'quote_id': quote_id}
    scope = 'the live price'
    if task_index is not None:
        extra['task_index'] = task_index
        scope = f'the live price for batch task #{task_index}'
    if prior_usd is not None:
        if live_usd is None:
            fail('QUOTE_PRICE_UNAVAILABLE', f'Could not verify {scope} before submitting; nothing was submitted.', exit_code=1, **extra)
        if live_usd > prior_usd:
            prefix = f'Live price for batch task #{task_index}' if task_index is not None else 'Live price'
            fail(
                'QUOTE_PRICE_INCREASED',
                f'{prefix} (${live_usd:.3f}) is higher than the quoted price (${prior_usd:.3f}); generate a fresh quote before submitting.',
                exit_code=3,
                quoted_usd=prior_usd,
                live_usd=live_usd,
                **extra,
            )
    elif live_usd is not None and live_usd > 0:
        prefix = f'A live price for batch task #{task_index}' if task_index is not None else 'A live price'
        fail(
            'QUOTE_PRICE_INCREASED',
            f'{prefix} (${live_usd:.3f}) is now available that was not shown on the quote; generate a fresh quote before submitting.',
            exit_code=3,
            quoted_usd=None,
            live_usd=live_usd,
            **extra,
        )


def create_quote(*, kind: str, target: str, spec: dict[str, Any], price: dict[str, Any] | None = None,
                 ttl_seconds: int = QUOTE_TTL_SECONDS) -> dict[str, Any]:
    now = int(time.time())
    quote_id = f'q_{secrets.token_hex(4)}'
    while _quote_path(quote_id).exists():
        quote_id = f'q_{secrets.token_hex(4)}'
    price = price or {}
    record: dict[str, Any] = {
        'version': QUOTE_VERSION,
        'quote_id': quote_id,
        'kind': kind,
        'status': 'pending',
        'created_at': now,
        'expires_at': now + int(ttl_seconds),
        'target': str(target),
        'quoted_usd': quoted_usd(price),
        'price_basis': price.get('basis'),
        'spec': spec,
    }
    _write_json_private(_quote_path(quote_id), record)
    return record


def load_quote(quote_id: str) -> dict[str, Any]:
    token = str(quote_id or '').strip()
    if not is_valid_quote_id(token):
        fail('QUOTE_NOT_FOUND', f'Quote {token!r} was not found. Generate a fresh quote first.', quote_id=token)
    path = _quote_path(token)
    if not path.is_file():
        fail('QUOTE_NOT_FOUND', f'Quote {token} was not found. Generate a fresh quote first.', quote_id=token)
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except Exception as exc:
        fail('QUOTE_INVALID', f'Quote {token} could not be read: {exc}', quote_id=token)
    if not isinstance(data, dict) or data.get('quote_id') != token:
        fail('QUOTE_INVALID', f'Quote {token} is malformed. Generate a fresh quote first.', quote_id=token)
    if data.get('status') != 'pending' or _claim_path(token).exists():
        fail('QUOTE_ALREADY_USED', f'Quote {token} has already been submitted. Check the previous task status or generate a fresh quote.', quote_id=token)
    expires_at = data.get('expires_at')
    if not isinstance(expires_at, (int, float)) or isinstance(expires_at, bool):
        fail('QUOTE_INVALID', f'Quote {token} has an invalid expiry timestamp. Generate a fresh quote first.', quote_id=token)
    if time.time() > expires_at:
        fail('QUOTE_EXPIRED', f'Quote {token} has expired. Generate a fresh quote before submitting.', quote_id=token)
    return data


def claim_quote(quote_id: str) -> dict[str, Any]:
    data = load_quote(quote_id)
    token = data['quote_id']
    claim = _claim_path(token)
    _ensure_private_dir(claim.parent)
    try:
        fd = os.open(str(claim), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
    except FileExistsError:
        fail('QUOTE_ALREADY_USED', f'Quote {token} has already been submitted. Check the previous task status or generate a fresh quote.', quote_id=token)
    updated = {**data, 'status': 'used', 'used_at': int(time.time())}
    _write_json_private(_quote_path(token), updated)
    return updated


def quote_footer(quote_id: str) -> str:
    return (
        f'QUOTE_ID:{quote_id}\n'
        f'STATUS: NOT_SUBMITTED (valid {QUOTE_TTL_SECONDS // 60} min)\n'
        f'NEXT: `cli.py submit {quote_id}` charges real balance. '
        'If the user has not seen this model, scale, or price yet, show the quote and wait for their reply first; otherwise state the price and submit.'
    )
