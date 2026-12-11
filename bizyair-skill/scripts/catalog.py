from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import api
import cliargs
import common
import paths

PAGE_SIZE = 100
MAX_ROWS = 2000


def _save(text: str, target: str | None, default_name: str) -> str:
    if target:
        path = Path(target).expanduser()
        if path.is_dir():
            path = path / default_name
    else:
        path = paths.resolve_output_root() / default_name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    return str(path.resolve())


def _escape(value: Any) -> str:
    return str(value if value is not None else '').replace('|', '\\|')


def fetch_all_modelzoo(api_key: str) -> tuple[list[dict[str, Any]], Any, bool]:
    def fetch(page: int, size: int) -> tuple[list[Any], int | None]:
        result = api.safe_request_json(
            'POST', f'{common.MODELZOO_LIST_URL}?current={page}&page_size={size}&sort=Auto',
            api_key, payload={'tags': [], 'categories': [], 'show_deprecated': False},
        )
        return api.list_page(result, 'modelzoo catalog')
    items, total = api.collect_rows(fetch, MAX_ROWS, PAGE_SIZE)
    return items, total, total is not None and len(items) < int(total)


def modelzoo_markdown(items: list[dict[str, Any]], total: Any, truncated: bool=False) -> str:
    groups: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        groups.setdefault(str(item.get('category') or 'Other'), []).append(item)
    head = f'{total if total is not None else len(items)} endpoints in total; exported {len(items)}'
    if truncated:
        head += ' (truncated at the page cap)'
    lines = ['# BizyAir ModelZoo catalog', '', head, '']
    for category in sorted(groups):
        lines += [f'## {category}', '', '| Endpoint | Name | Price (USD/run) | Version |', '|---|---|---:|---|']
        for item in sorted(groups[category], key=lambda x: str(x.get('endpoint') or '')):
            price_usd = common.format_usd(item.get('min_credits')) if item.get('min_credits') is not None else '-'
            lines.append('| `{}` | {} | {} | {} |'.format(
                _escape(item.get('endpoint')), _escape(item.get('display_name')),
                _escape(price_usd or '-'), _escape(item.get('edition') or '-')))
        lines.append('')
    return '\n'.join(lines)


def fetch_all_apps(api_key: str) -> tuple[list[dict[str, Any]], Any, bool]:
    def fetch(page: int, size: int) -> tuple[list[Any], int | None]:
        resp = api.fetch_remote_models(remote_source='community', page=page, page_size=size, keyword='', sort='Most Used', model_types=['Application'])
        return api.list_page(resp, 'app catalog')
    items, total = api.collect_rows(fetch, MAX_ROWS, PAGE_SIZE)
    return items, total, total is not None and len(items) < int(total)


def _public_version(item: dict[str, Any]) -> dict[str, Any]:
    versions = item.get('versions') or []
    for version in versions:
        if version.get('public') and version.get('available'):
            return version
    return versions[0] if versions else {}


def apps_markdown(items: list[dict[str, Any]], total: Any, truncated: bool=False) -> str:
    head = f'{total if total is not None else len(items)} in total; exported {len(items)}'
    if truncated:
        head += ' (truncated at the page cap)'
    lines = ['# BizyAir community AI apps', '', head, '',
             '| Name | Base model | web_app_id | Version |', '|---|---|---|---|']
    for item in items:
        version = _public_version(item)
        lines.append('| {} | {} | `{}` | {} |'.format(
            _escape(item.get('name')), _escape(version.get('base_model') or '-'),
            _escape(version.get('id')), _escape(version.get('version') or '-')))
    return '\n'.join(lines)


def _cmd(rest: list[str], *, kind: str) -> None:
    p = cliargs.parser('modelzoo-md' if kind == 'modelzoo' else 'app-md', reply_format=False)
    p.add_argument('--save', action='store_true')
    p.add_argument('--out')
    args = p.parse_args(rest)
    api_key = api.require_api_key(args.api_key)
    if kind == 'modelzoo':
        items, total, truncated = fetch_all_modelzoo(api_key)
        text = modelzoo_markdown(items, total, truncated)
        default_name = 'MODELS.md'
    else:
        items, total, truncated = fetch_all_apps(api_key)
        text = apps_markdown(items, total, truncated)
        default_name = 'APPS.md'
    print(text)
    if args.save or args.out:
        payload = {'saved_to': _save(text, args.out, default_name), 'count': len(items), 'total': total, 'truncated': truncated}
        print('\n' + json.dumps(payload, ensure_ascii=False))


def cmd_modelzoo_md(rest: list[str]) -> None:
    _cmd(rest, kind='modelzoo')


def cmd_app_md(rest: list[str]) -> None:
    _cmd(rest, kind='apps')
