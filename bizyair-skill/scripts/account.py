#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from decimal import Decimal
from typing import Any

import api
import cliargs
import common

META_BASE = 'https://meta.bizyair.ai'
FINANCE_BASE = 'https://finance.bizyair.ai'
USER_INFO_URL = META_BASE + '/v1/user/info'
PLAN_OVERVIEW_URL = META_BASE + '/v1/user/plan_overview'
PLAN_TIERS_URL = META_BASE + '/v1/plan/compare_user_level'
NOTIFICATIONS_URL = META_BASE + '/v1/notifications'
UNREAD_URL = META_BASE + '/v1/notifications/unread_count'
CREDITS_URL = FINANCE_BASE + '/v1/credits'

NOTIFICATION_TYPES = {
    1: 'System',
    2: 'Credits',
    3: 'Comment',
    4: 'Feed',
    101: 'Like',
    102: 'Favorite',
}

TIER_RELATIONS = {'current': 'Current', 'upgrade_available': 'Upgrade available', 'downgrade': 'Downgrade'}


def _get(url: str, api_key: str, params: dict[str, Any] | None=None) -> dict[str, Any]:
    return api.safe_request_json('GET', url, api_key, params=params)


def cents_to_usd(value: Any) -> str | None:
    if value is None or value == '':
        return '—'
    try:
        amount = Decimal(str(value)) / Decimal(100)
    except Exception:
        return None
    if not amount.is_finite():
        return None
    return f'${amount:,.2f}'


def _fmt_days(value: Any) -> str:
    try:
        days = int(value)
    except Exception:
        return ''
    return f'{days} days' if days >= 0 else ''


def get_profile(api_key: str) -> dict[str, Any]:
    return _get(USER_INFO_URL, api_key)


def get_plan_overview(api_key: str) -> dict[str, Any]:
    return _get(PLAN_OVERVIEW_URL, api_key)


def get_plan_tiers(api_key: str) -> dict[str, Any]:
    return _get(PLAN_TIERS_URL, api_key)


def get_notifications(api_key: str, *, page: int=1, page_size: int=20) -> dict[str, Any]:
    return _get(NOTIFICATIONS_URL, api_key, {'current': page, 'page_size': page_size})


def get_unread(api_key: str) -> dict[str, Any]:
    return _get(UNREAD_URL, api_key)


def get_credits(api_key: str, *, page: int=1, page_size: int=20) -> dict[str, Any]:
    return _get(CREDITS_URL, api_key, {'current': page, 'page_size': page_size})


def summarize_profile(data: dict[str, Any]) -> dict[str, Any]:
    binds = data.get('third_party_binds') or {}
    return {
        'id': data.get('id'),
        'nick_name': data.get('nick_name'),
        'email': data.get('email'),
        'avatar': data.get('avatar'),
        'level': data.get('level'),
        'level_name': data.get('level_display_name'),
        'language': data.get('language'),
        'status': data.get('status'),
        'binds': {k: bool(v) for k, v in binds.items()} if isinstance(binds, dict) else {},
    }


def summarize_plan(overview: dict[str, Any], tiers: dict[str, Any] | None=None) -> dict[str, Any]:
    import app
    wallet = overview.get('wallet') or {}
    plan = overview.get('plan') or {}
    next_tier = overview.get('next_tier') or {}
    charge_balance, gift_balance, total_balance = app._wallet_parts(wallet)
    summary: dict[str, Any] = {
        'level': plan.get('effective_level'),
        'level_name': plan.get('effective_display_name'),
        'auto_level': plan.get('auto_level'),
        'auto_level_name': plan.get('auto_display_name'),
        'wallet_total_usd': common.format_usd(total_balance),
        'wallet_recharged_usd': common.format_usd(charge_balance),
        'wallet_gift_usd': common.format_usd(gift_balance),
        'gift_expire_at': wallet.get('next_gift_expire_at'),
        'credits_expire_days': wallet.get('credits_expire_days'),
        'gift_expire_days': wallet.get('gift_credits_expire_days'),
        'next_tier': None,
    }
    if next_tier:
        summary['next_tier'] = {
            'level': next_tier.get('level'),
            'name': next_tier.get('display_name'),
            'min_amount_usd': cents_to_usd(next_tier.get('min_amount_usd_cents')),
            'need_recharge_usd': cents_to_usd(next_tier.get('need_recharge_usd_cents')),
        }
    if tiers:
        summary['tiers'] = [
            {
                'level': tier.get('level'),
                'name': tier.get('display_name'),
                'min_amount_usd': cents_to_usd(tier.get('min_amount_usd_cents')),
                'need_recharge_usd': cents_to_usd(tier.get('need_recharge_usd_cents')),
                'relation': tier.get('relation'),
                'relation_label': TIER_RELATIONS.get(str(tier.get('relation')), tier.get('relation')),
            }
            for tier in (tiers.get('tiers') or [])
            if isinstance(tier, dict)
        ]
    return summary


def summarize_notifications(data: dict[str, Any]) -> list[dict[str, Any]]:
    items = data.get('notifications') or data.get('list') or []
    results = []
    for item in items:
        if not isinstance(item, dict):
            continue
        type_id = item.get('type')
        results.append({
            'id': item.get('id'),
            'type': type_id,
            'type_label': NOTIFICATION_TYPES.get(type_id, str(type_id)),
            'title': item.get('title'),
            'content': item.get('content'),
            'sender': item.get('sender_user_nick_name'),
            'related_type': item.get('related_type'),
            'related_ids': item.get('related_ids'),
            'created_at': item.get('created_at'),
        })
    return results


def summarize_unread(data: dict[str, Any]) -> dict[str, Any]:
    types = data.get('types') or []
    counts = data.get('counts') or []
    pairs = []
    for index, type_id in enumerate(types):
        count = counts[index] if index < len(counts) else 0
        pairs.append({'type': type_id, 'label': NOTIFICATION_TYPES.get(type_id, str(type_id)), 'count': count})
    return {'total': sum(int(p['count'] or 0) for p in pairs), 'by_type': pairs}


def summarize_credits(data: dict[str, Any]) -> dict[str, Any]:
    items = []
    for item in data.get('list') or []:
        if not isinstance(item, dict):
            continue
        items.append({
            'total_amount': item.get('total_amount'),
            'gift_amount': item.get('gift_amount'),
            'recharge_amount': item.get('recharge_amount'),
            'total_usd': common.format_usd(item.get('total_amount')),
            'gift_usd': common.format_usd(item.get('gift_amount')),
            'recharge_usd': common.format_usd(item.get('recharge_amount')),
            'created_at': item.get('created_at'),
            'expired_at': item.get('expired_at'),
        })
    return {
        'total': data.get('total'),
        'total_recharge_amount': data.get('total_recharge_amount'),
        'gift_amount': data.get('gift_amount'),
        'items': items,
    }


def build_plan_markdown(payload: dict[str, Any]) -> str:
    if payload.get('error'):
        return f"Lookup failed: {payload.get('message') or 'unknown error'}"
    plan = payload.get('plan') or {}
    lines = ['**Membership benefits**', '']
    lines.append(f"Current level: {plan.get('level_name') or 'unknown'} (level {plan.get('level')})")
    if plan.get('auto_level_name') and plan.get('auto_level_name') != plan.get('level_name'):
        lines.append(f"Auto level: {plan['auto_level_name']} (level {plan.get('auto_level')})")
    wallet_bits = []
    if plan.get('wallet_total_usd'):
        wallet_bits.append(plan['wallet_total_usd'])
    if plan.get('gift_expire_at'):
        wallet_bits.append(f"next gift expiry {str(plan['gift_expire_at'])[:10]}")
    if plan.get('credits_expire_days'):
        wallet_bits.append(f"recharged validity {_fmt_days(plan['credits_expire_days'])}")
    if plan.get('gift_expire_days'):
        wallet_bits.append(f"gift validity {_fmt_days(plan['gift_expire_days'])}")
    if wallet_bits:
        lines.append('Balance: ' + ' · '.join(wallet_bits))
    next_tier = plan.get('next_tier')
    if next_tier:
        label = 'Next auto tier' if plan.get('auto_level_name') and plan.get('auto_level_name') != plan.get('level_name') else 'Next tier'
        lines.append(f"{label}: {next_tier.get('name')} (threshold {next_tier.get('min_amount_usd')}, {next_tier.get('need_recharge_usd')} more to recharge)")
    else:
        lines.append('Already at the highest tier.')
    tiers = plan.get('tiers') or []
    if tiers:
        lines.extend(['', '**Tier comparison**'])
        for tier in tiers:
            mark = f" ({tier.get('relation_label')})" if tier.get('relation') else ''
            lines.append(f"- {tier.get('name')}: threshold {tier.get('min_amount_usd')}{mark}")
    return '\n'.join(lines) + '\n'


def build_tiers_markdown(payload: dict[str, Any]) -> str:
    if payload.get('error'):
        return f"Lookup failed: {payload.get('message') or 'unknown error'}"
    plan = payload.get('plan') or {}
    lines = [f"**Membership tiers** (current: {plan.get('level_name') or 'unknown'})", '']
    for tier in plan.get('tiers') or []:
        mark = f"  <- {tier.get('relation_label')}" if tier.get('relation') else ''
        lines.append(f"- **{tier.get('name')}** (level {tier.get('level')}): threshold {tier.get('min_amount_usd')}{mark}")
    return '\n'.join(lines) + '\n'


def build_notifications_markdown(payload: dict[str, Any]) -> str:
    if payload.get('error'):
        return f"Lookup failed: {payload.get('message') or 'unknown error'}"
    unread = payload.get('unread') or {}
    results = payload.get('results') or []
    by_type = [f"{item['label']} {item['count']}" for item in (unread.get('by_type') or []) if int(item.get('count') or 0) > 0]
    detail = f" ({', '.join(by_type)})" if by_type else ''
    lines = [f"**Notifications** · {unread.get('total', 0)} unread{detail}", '']
    if not results:
        lines.append('No notifications yet.')
        return '\n'.join(lines)
    for index, item in enumerate(results, start=1):
        lines.append(f"{index}. [{item.get('type_label')}] {item.get('title') or '(no title)'}")
        if item.get('created_at'):
            lines.append(f"   {item['created_at']}")
    return '\n'.join(lines) + '\n'


def build_credits_markdown(payload: dict[str, Any]) -> str:
    if payload.get('error'):
        return f"Lookup failed: {payload.get('message') or 'unknown error'}"
    credits = payload.get('credits') or {}
    lines = ['**Top-up and gift history**', '']
    if credits.get('total') is not None:
        lines.append(f"Total records: {credits['total']}.")
    items = credits.get('items') or []
    if not items:
        lines.append('No top-up or gift records.')
        return '\n'.join(lines)
    for index, item in enumerate(items, start=1):
        bits = []
        total_usd = item.get('total_usd') or common.format_usd(item.get('total_amount'))
        gift_usd = item.get('gift_usd') or common.format_usd(item.get('gift_amount'))
        if total_usd is not None:
            bits.append(f"Total {total_usd}")
        if gift_usd is not None:
            bits.append(f"Gift {gift_usd}")
        lines.append(f"{index}. {' · '.join(bits)}")
        if item.get('created_at'):
            lines.append(f"   Recharged at {item['created_at']}" + (f", expires {item['expired_at']}" if item.get('expired_at') else ''))
    return '\n'.join(lines) + '\n'


def _emit(payload: dict[str, Any], reply_format: str) -> None:
    if reply_format == 'json':
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(payload.get('reply_markdown', ''))


def _fail(payload: dict[str, Any], markdown_builder) -> None:
    payload['reply_markdown'] = markdown_builder(payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr)
    raise SystemExit(1)


def _limit_parser(command: str):
    p = cliargs.parser(command)
    p.add_argument('--limit', type=cliargs.positive_int, default=20)
    return p


def cmd_plan(rest: list[str]) -> None:
    p = cliargs.parser('plan')
    p.add_argument('--with-tiers', action='store_true')
    args = p.parse_args(rest)
    key = api.require_api_key(args.api_key)
    overview = get_plan_overview(key)
    tiers = get_plan_tiers(key)
    payload: dict[str, Any] = {}
    if not api.result_is_ok(overview):
        payload.update({'error': 'REMOTE_REQUEST_FAILED', 'message': api.request_error_message(overview), 'http_status': overview.get('status')})
        _fail(payload, build_plan_markdown)
    tiers_data = api.extract_result_data(tiers) if api.result_is_ok(tiers) else None
    payload['plan'] = summarize_plan(api.extract_result_data(overview) or {}, tiers_data if args.with_tiers else None)
    payload['reply_markdown'] = build_plan_markdown(payload)
    _emit(payload, args.reply_format)


def cmd_plan_tiers(rest: list[str]) -> None:
    args = cliargs.parser('plan-tiers').parse_args(rest)
    key = api.require_api_key(args.api_key)
    tiers = get_plan_tiers(key)
    payload: dict[str, Any] = {}
    if not api.result_is_ok(tiers):
        payload.update({'error': 'REMOTE_REQUEST_FAILED', 'message': api.request_error_message(tiers), 'http_status': tiers.get('status')})
        _fail(payload, build_tiers_markdown)
    tiers_data = api.extract_result_data(tiers) or {}
    payload['plan'] = summarize_plan(
        {'plan': {'effective_level': tiers_data.get('effective_level'),
                  'effective_display_name': tiers_data.get('effective_display_name')}},
        tiers_data,
    )
    payload['reply_markdown'] = build_tiers_markdown(payload)
    _emit(payload, args.reply_format)


def cmd_notifications(rest: list[str]) -> None:
    args = _limit_parser('notifications').parse_args(rest)
    key = api.require_api_key(args.api_key)

    def fetch(page: int, size: int) -> tuple[list[Any], int | None]:
        data = api.extract_result_data(api.require_ok(get_notifications(key, page=page, page_size=size), 'notifications'))
        return data.get('notifications') or data.get('list') or [], data.get('total')

    rows, _ = api.collect_rows(fetch, args.limit, 100)
    unread = get_unread(key)
    payload: dict[str, Any] = {'results': summarize_notifications({'notifications': rows})}
    payload['count'] = len(payload['results'])
    payload['unread'] = summarize_unread(api.extract_result_data(unread) or {}) if api.result_is_ok(unread) else None
    payload['reply_markdown'] = build_notifications_markdown(payload)
    _emit(payload, args.reply_format)


def cmd_credits(rest: list[str]) -> None:
    args = _limit_parser('credits').parse_args(rest)
    key = api.require_api_key(args.api_key)
    first: dict[str, Any] = {}

    def fetch(page: int, size: int) -> tuple[list[Any], int | None]:
        data = api.extract_result_data(api.require_ok(get_credits(key, page=page, page_size=size), 'credits'))
        first.setdefault('data', data)
        return data.get('list') or [], data.get('total')

    rows, _ = api.collect_rows(fetch, args.limit, 100)
    payload: dict[str, Any] = {'credits': summarize_credits({**first['data'], 'list': rows})}
    payload['reply_markdown'] = build_credits_markdown(payload)
    _emit(payload, args.reply_format)
