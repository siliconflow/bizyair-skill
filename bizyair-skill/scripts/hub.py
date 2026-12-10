#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from collections import Counter
from typing import Any

import api
import cliargs
import common
from target import accepting
from remote import SUPPORTED_SORTS, resolve_list_sort as resolve_sort
from common import (
    COMMUNITY_APP_URL as APP_PAGE_URL, COMMUNITY_URL,
    COMMUNITY_WORKFLOW_URL as MODEL_PAGE_URL, MY_MODEL_PAGE_URL, OFFICIAL_URL,
)

META_BASE = 'https://meta.bizyair.ai'
MODELS_URL = META_BASE + '/v1/bizy_models'
DETAIL_URL = MODELS_URL + '/{model_id}/detail'
USER_MODELS_URL = META_BASE + '/v1/userspace/{user_id}/bizy_models'


KNOWN_TYPES = [
    'Checkpoint', 'LoRA', 'VAE', 'UNet', 'CLIP', 'Controlnet',
    'Upscaler', 'Detection', 'Workflow', 'Application', 'Other',
]

MAX_MARKDOWN_IMAGES = 6


def normalize_split(value: Any) -> list[str]:
    if isinstance(value, (list, tuple)):
        parts = [str(v) for v in value]
    else:
        parts = str(value or '').replace('，', ',').split(',')
    return [p.strip() for p in parts if p.strip()]


def list_models(keyword: str | None=None, *, source: str='community', model_types: Any=None, base_models: Any=None, sort: str | None=None, page: int=1, page_size: int=20) -> dict[str, Any]:
    url = OFFICIAL_URL if common.normalized_text(source) == 'official' else COMMUNITY_URL
    params: list[tuple[str, Any]] = [
        ('current', page),
        ('page_size', page_size),
        ('sort', resolve_sort(sort, remote_source=source)),
    ]
    keyword = str(keyword or '').strip()
    if keyword:
        params.append(('keyword', keyword))
    for model_type in normalize_split(model_types):
        params.append(('model_types', model_type))
    for base_model in normalize_split(base_models):
        params.append(('base_models', base_model))
    return api.safe_request_json_public('GET', url, params=params)


def model_detail(api_key: str, model_id: str | int) -> dict[str, Any]:
    return api.safe_request_json('GET', DETAIL_URL.format(model_id=model_id), api_key)


def my_models(api_key: str, user_id: str, *, keyword: str | None=None, sort: str | None=None, page: int=1, page_size: int=20) -> dict[str, Any]:
    params: list[tuple[str, Any]] = [
        ('current', page),
        ('page_size', page_size),
        ('sort', resolve_sort(sort)),
    ]
    keyword = str(keyword or '').strip()
    if keyword:
        params.append(('keyword', keyword))
    return api.safe_request_json('GET', USER_MODELS_URL.format(user_id=user_id), api_key, params=params)


def summarize_version(version: dict[str, Any]) -> dict[str, Any]:
    return {
        'version_id': version.get('id'),
        'version': version.get('version'),
        'base_model': version.get('base_model'),
        'file_name': version.get('file_name') or version.get('path'),
        'file_size': version.get('file_size'),
        'available': version.get('available'),
        'public': version.get('public'),
        'created_at': version.get('created_at'),
        'updated_at': version.get('updated_at'),
        'cover_url': (version.get('cover_urls') or [None])[0],
        'sign': version.get('sign'),
        'description': version.get('description'),
    }


def page_url_for(item: dict[str, Any], *, page_variant: str='publicity') -> str | None:
    model_id = item.get('id')
    if model_id is None:
        return None
    kind = str(item.get('type') or '')
    if kind == 'Application':
        versions = item.get('versions') or []
        version_id = versions[0].get('id') if versions and isinstance(versions[0], dict) else None
        return APP_PAGE_URL.format(id=version_id) if version_id is not None else None
    if kind == 'Workflow':
        return MODEL_PAGE_URL.format(id=model_id)
    return (MY_MODEL_PAGE_URL if page_variant == 'my' else MODEL_PAGE_URL).format(id=model_id)


def summarize_model(item: dict[str, Any], *, page_variant: str='publicity') -> dict[str, Any]:
    versions = item.get('versions') or []
    first = versions[0] if versions and isinstance(versions[0], dict) else {}
    covers = first.get('cover_urls') or item.get('cover_urls') or []
    return {
        'id': item.get('id'),
        'name': item.get('name'),
        'type': item.get('type'),
        'owner': item.get('user_nick_name'),
        'owner_id': item.get('user_id'),
        'base_models': sorted({str(v.get('base_model')) for v in versions if isinstance(v, dict) and v.get('base_model')}),
        'version_count': len(versions),
        'latest_version': first.get('version'),
        'file_size': first.get('file_size'),
        'created_at': first.get('created_at') or item.get('created_at'),
        'cover_url': covers[0] if covers else None,
        'page_url': page_url_for(item, page_variant=page_variant),
    }


def summarize_models(items: list[Any], *, page_variant: str='publicity') -> list[dict[str, Any]]:
    return [summarize_model(i, page_variant=page_variant) for i in items or [] if isinstance(i, dict)]


def extract_page(result: dict[str, Any]) -> dict[str, Any]:
    data = api.extract_result_data(result) or {}
    if isinstance(data.get('data'), dict):
        data = data['data']
    items = data.get('list') or []
    return {'list': items if isinstance(items, list) else [], 'total': data.get('total')}


def _fmt_size(size: Any) -> str:
    try:
        value = int(size)
    except Exception:
        return ''
    if value <= 0:
        return ''
    for unit in ('B', 'KB', 'MB', 'GB'):
        if value < 1024 or unit == 'GB':
            return f'{value:.1f}{unit}' if unit != 'B' else f'{value}B'
        value /= 1024
    return ''


def build_list_markdown(payload: dict[str, Any]) -> str:
    head = f"**Model hub{' (official)' if payload.get('source') == 'official' else ''}**"
    query = payload.get('query') or {}
    if query.get('keyword'):
        head += f" · keyword: {query['keyword']}"
    if query.get('model_types'):
        head += f" · type {'/'.join(query['model_types'])}"
    if query.get('base_models'):
        head += f" · base model {'/'.join(query['base_models'])}"
    if payload.get('total') is not None:
        head += f" · {payload['total']} total"
    lines = [head, '']

    if payload.get('note'):
        lines.extend([payload['note'], ''])

    if payload.get('error'):
        lines.append(f"Lookup failed: {payload.get('message') or 'unknown error'}")
        return '\n'.join(lines)

    results = payload.get('results') or []
    if not results:
        lines.append('No models found. Try another keyword or loosen the type filter.')
        return '\n'.join(lines)

    for index, model in enumerate(results, start=1):
        bits = [model.get('type') or 'unknown type']
        if model.get('base_models'):
            bits.append('base model ' + '/'.join(model['base_models']))
        if model.get('owner'):
            bits.append(model['owner'])
        size = _fmt_size(model.get('file_size'))
        if size:
            bits.append(size)
        lines.append(f"{index}. **{model.get('name') or '(untitled)'}** — {' · '.join(bits)}")
        meta = []
        if model.get('version_count'):
            meta.append(f"versions: {model['version_count']}")
        if model.get('latest_version'):
            meta.append(f"latest {model['latest_version']}")
        if meta:
            lines.append(f"   {' · '.join(meta)}")
        if model.get('page_url'):
            lines.append(f"   {model['page_url']}")
        if model.get('cover_url') and index <= MAX_MARKDOWN_IMAGES:
            lines.append(f"   ![{model.get('id')}]({model['cover_url']})")
        lines.append('')
    return '\n'.join(lines).rstrip() + '\n'


def build_detail_markdown(payload: dict[str, Any]) -> str:
    if payload.get('error'):
        return f"Lookup failed: {payload.get('message') or 'unknown error'}"
    model = payload.get('model') or {}
    lines = [f"**{model.get('name')}**", '']
    lines.append(f"Type: {model.get('type') or 'unknown'} · Author: {model.get('owner') or 'unknown'}")
    if model.get('base_models'):
        lines.append(f"Base model: {'/'.join(model['base_models'])}")
    if model.get('version_count'):
        lines.append(f"Version count: {model['version_count']}")
    if model.get('page_url'):
        lines.append(f"Page: {model['page_url']}")
    versions = model.get('versions') or []
    if versions:
        lines.extend(['', '**Versions**'])
        for index, version in enumerate(versions[:10], start=1):
            bits = [version.get('version') or '(no version name)']
            if version.get('base_model'):
                bits.append(version['base_model'])
            size = _fmt_size(version.get('file_size'))
            if size:
                bits.append(size)
            bits.append('available' if version.get('available') else 'unavailable')
            lines.append(f"{index}. {' · '.join(bits)}")
    if model.get('cover_url'):
        lines.extend(['', f"![{model.get('id')}]({model['cover_url']})"])
    return '\n'.join(lines) + '\n'


def cmd_models(rest: list[str]) -> None:
    p = cliargs.parser('models')
    cliargs.flag_or_positional(p, '--keyword')
    p.add_argument('--source', choices=('community', 'official'), default='community')
    p.add_argument('--type', dest='model_types', type=cliargs.comma_list, action='extend', default=[])
    p.add_argument('--base-model', dest='base_models', type=cliargs.comma_list, action='extend', default=[])
    p.add_argument('--sort', type=resolve_sort, choices=sorted(SUPPORTED_SORTS))
    p.add_argument('--limit', type=cliargs.positive_int, default=20)
    args = p.parse_args(rest)
    sort = args.sort or resolve_sort(None, remote_source=args.source)
    rows, total = api.collect_rows(
        lambda page, size: api.list_page(list_models(args.keyword or None, source=args.source, model_types=args.model_types,
                                                     base_models=args.base_models, sort=sort, page=page, page_size=size), 'models'),
        args.limit, 100)
    payload: dict[str, Any] = {
        'source': args.source,
        'query': {'keyword': args.keyword or None, 'model_types': args.model_types,
                  'base_models': args.base_models, 'sort': sort, 'limit': args.limit},
        'count': len(rows),
        'total': total,
        'results': summarize_models(rows),
    }
    if args.source == 'official':
        payload['note'] = f"--source official is the small official list ({total} models in total), not the whole model catalog; use the default community source for the full catalog."
    payload['reply_markdown'] = build_list_markdown(payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2) if args.reply_format == 'json' else payload['reply_markdown'])


def cmd_model_detail(rest: list[str]) -> None:
    p = cliargs.parser('model-detail')
    p.add_argument('target', type=accepting('model-detail'))
    args = p.parse_args(rest)
    model_id = args.target.id
    key = api.require_api_key(args.api_key)

    result = model_detail(key, model_id)
    payload: dict[str, Any] = {'model_id': model_id}
    if not api.result_is_ok(result):
        payload.update({'error': 'REMOTE_REQUEST_FAILED', 'message': api.request_error_message(result),
                        'http_status': result.get('status')})
        payload['reply_markdown'] = build_detail_markdown(payload)
        print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr)
        raise SystemExit(1)

    data = api.extract_result_data(result) or {}
    model = summarize_model(data)
    model['versions'] = [summarize_version(v) for v in (data.get('versions') or []) if isinstance(v, dict)]
    model['version_count'] = len(model['versions'])
    model['description'] = data.get('user_description')
    payload['model'] = model
    payload['reply_markdown'] = build_detail_markdown(payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2) if args.reply_format == 'json' else payload['reply_markdown'])


def cmd_model_types(rest: list[str]) -> None:
    p = cliargs.parser('model-types')
    p.add_argument('--source', choices=('community', 'official'), default='community')
    args = p.parse_args(rest)
    result = list_models(None, source=args.source, sort='Most Used', page=1, page_size=100)
    page = extract_page(result)
    if not api.result_is_ok(result):
        print(json.dumps({'error': 'REMOTE_REQUEST_FAILED', 'message': api.request_error_message(result)}, ensure_ascii=False, indent=2), file=sys.stderr)
        raise SystemExit(1)
    counts = Counter(str(item.get('type') or 'Unknown') for item in page['list'])
    payload = {
        'source': args.source,
        'sampled': len(page['list']),
        'types': [{'type': t, 'count': c} for t, c in counts.most_common()],
        'known_types': KNOWN_TYPES,
        'note': 'Types come from a sample (first page, 100 rows), not a full enumeration; pass a concrete type to --type.',
    }
    payload['reply_markdown'] = ('**Model types (sample of %d)**\n\n' % payload['sampled']) + '\n'.join(
        f"- {item['type']} ({item['count']})" for item in payload['types'])
    print(json.dumps(payload, ensure_ascii=False, indent=2) if args.reply_format == 'json' else payload['reply_markdown'])
