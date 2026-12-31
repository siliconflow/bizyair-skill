from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path
from typing import Any

import api
import cliargs
import quotes
import remote
import search
import common
import run_report
from common import WALLET_URL
from target import Target, accepting

def _wallet_request(key: str, *, attempts: int = 3) -> dict:
    resp = {}
    for attempt in range(attempts):
        resp = api.request_json('GET', WALLET_URL, key)
        if api.result_is_ok(resp):
            return resp
        if isinstance(resp, dict) and resp.get('status') is not None:
            return resp
        if attempt < attempts - 1:
            time.sleep(0.8 * (attempt + 1))
    return resp

def _wallet_amount(data: dict, *keys: str):
    for key in keys:
        value = data.get(key) if isinstance(data, dict) else None
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return value
    return None

def _wallet_parts(data: dict):
    charge = _wallet_amount(data, 'recharge_balance_amount', 'recharge_balance', 'charge_balance_amount', 'charge_balance')
    gift = _wallet_amount(data, 'gift_balance_amount', 'gift_balance')
    if charge is not None or gift is not None:
        return charge, gift, (charge or 0) + (gift or 0)
    return None, None, _wallet_amount(data, 'total_balance_amount', 'total_balance')

def _wallet_total(data: dict):
    return _wallet_parts(data)[2]

def raw_param_issues(args: argparse.Namespace) -> list[dict[str, Any]]:
    issues = []
    for item in getattr(args, 'param', None) or []:
        text = str(item)
        if '=' not in text:
            issues.append({'param': text, 'error': 'MISSING_EQUALS', 'message': f'--param expects key=value form, got {text!r}'})
        elif not text.split('=', 1)[0].strip():
            issues.append({'param': text, 'error': 'EMPTY_PARAM_NAME', 'message': f'--param key must not be empty, got {text!r}'})
    return issues

def _remote_info_missing(out: dict[str, Any]) -> bool:
    identity = ((out or {}).get('summary') or {}).get('identity') or {}
    raw = (out or {}).get('raw') or {}
    if raw.get('fallback_model'):
        return False
    return not any(identity.get(key) for key in ('name', 'version_id', 'web_app_id', 'execution_web_app_id'))

def _remote_info_transport_error(out: dict[str, Any]) -> bool:
    raw = (out or {}).get('raw') or {}
    for key in ('detail_error', 'webapp_detail_error'):
        error = raw.get(key)
        if isinstance(error, dict) and error.get('status') is None and error.get('error'):
            return True
    return False

def ensure_remote_info_found(out: dict[str, Any], target: str) -> None:
    auth = api.auth_error_from_raw(out.get('raw') if isinstance(out, dict) else None)
    if auth:
        print(json.dumps({
            'error': 'AUTH_FAILED',
            'message': 'The API key is invalid or expired; check it and configure it again.',
            'target': str(target),
            'http_status': auth.get('status'),
            'source': auth.get('source'),
        }, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
    if not _remote_info_missing(out):
        return
    transport = _remote_info_transport_error(out)
    print(json.dumps({
        'error': 'REMOTE_OBJECT_NOT_FOUND' if not transport else 'REMOTE_REQUEST_FAILED',
        'message': (f'No BizyAir object found for {target}; check that the link or ID is correct.' if not transport else f'Network request failed while looking up BizyAir object {target}; retry later.'),
        'target': str(target),
    }, ensure_ascii=False), file=sys.stderr)
    sys.exit(1 if transport else 2)

def cmd_check(rest: list[str]):
    api_key_arg = cliargs.parser('check', reply_format=False).parse_args(rest).api_key
    key = api.resolve_api_key(api_key_arg)
    if not key:
        print(json.dumps({
            'status': 'no_key',
            'message': 'No BizyAir API key configured',
            **api.no_key_guidance(),
        }, ensure_ascii=False))
        sys.exit(1)
    resp = _wallet_request(key)
    http_status = (resp or {}).get('status')
    if not api.result_is_ok(resp):
        if http_status in (401, 403):
            print(json.dumps({'status': 'invalid_key', 'key_prefix': key[:4] + '****', 'source': api.get_key_source(api_key_arg), 'message': 'The API key is invalid or expired; check your configured key and update it', 'http_status': http_status}, ensure_ascii=False))
            sys.exit(1)
        print(json.dumps({'status': 'request_failed', 'error': 'REMOTE_REQUEST_FAILED', 'key_prefix': key[:4] + '****', 'source': api.get_key_source(api_key_arg), 'http_status': http_status, 'message': api.request_error_message(resp)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
    inner = resp.get('data') if isinstance(resp, dict) else {}
    biz_code = inner.get('code') if isinstance(inner, dict) else None
    if biz_code != 20000:
        print(json.dumps({'status': 'invalid_key', 'key_prefix': key[:4] + '****', 'source': api.get_key_source(api_key_arg), 'message': 'The API key is invalid or expired; check your configured key and update it', 'http_status': http_status, 'server_code': biz_code}, ensure_ascii=False))
        sys.exit(1)
    data = api.extract_result_data(resp)
    total_amount = _wallet_total(data)
    if isinstance(total_amount, (int, float)) and total_amount <= 0:
        print(json.dumps({'status': 'no_balance', 'key_prefix': key[:4] + '****', 'source': api.get_key_source(api_key_arg), 'balance_usd': common.format_usd(total_amount), 'message': f'The API key is valid but the balance is {common.format_usd(total_amount)}; top up before use'}, ensure_ascii=False))
        sys.exit(1)
    if not isinstance(total_amount, (int, float)):
        print(json.dumps({'status': 'balance_unreadable', 'key_prefix': key[:4] + '****', 'source': api.get_key_source(api_key_arg), 'message': 'The API key is accepted but the balance fields could not be read as numbers; run wallet to inspect the raw response'}, ensure_ascii=False))
        sys.exit(1)
    print(json.dumps({'status': 'ok', 'key_prefix': key[:4] + '****', 'source': api.get_key_source(api_key_arg)}, ensure_ascii=False))

def cmd_wallet(rest: list[str]):
    args = cliargs.parser('wallet').parse_args(rest)
    api_key_arg = args.api_key
    api_key = api.require_api_key(api_key_arg)
    resp = _wallet_request(api_key)
    if not api.result_is_ok(resp):
        print(json.dumps({
            'status': 'request_failed',
            'error': 'REMOTE_REQUEST_FAILED',
            'source': api.get_key_source(api_key_arg),
            'http_status': resp.get('status') if isinstance(resp, dict) else None,
            'message': api.request_error_message(resp),
        }, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
    source = api.get_key_source(api_key_arg)
    data = api.extract_result_data(resp)
    charge_display, gift_display, total_amount = _wallet_parts(data)
    if not isinstance(total_amount, (int, float)):
        verdict = 'Balance fields are incomplete; hold off on running tasks for now and retry later or check the endpoint response.'
    elif total_amount < 0:
        verdict = 'Account is overdrawn (negative balance); top up before running anything.'
    else:
        verdict = None
    total_display = total_amount if isinstance(total_amount, (int, float)) else None

    charge_usd = common.format_usd(charge_display)
    gift_usd = common.format_usd(gift_display)
    total_usd = common.format_usd(total_display)
    charge_text = charge_usd or '—'
    gift_text = gift_usd or '—'
    total_text = total_usd or '—'
    summary = (
        f"Available balance {total_text} "
        f"(recharged {charge_text}, gift {gift_text})"
    )
    payload = {
        'status': 'ok',
        'source': source,
        'wallet': {
            'charge_balance': charge_display,
            'gift_balance': gift_display,
            'total_balance': total_display,
            'charge_text': charge_text,
            'gift_text': gift_text,
            'total_text': total_text,
            'charge_usd': charge_usd,
            'gift_usd': gift_usd,
            'total_usd': total_usd,
            'unit': 'usd',
        },
        'summary': summary,
        **({'verdict': verdict} if verdict else {}),
        'raw': resp,
    }
    if args.reply_format == 'json':
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print('\n'.join(filter(None, (summary, verdict))))

def _modality_option(p: argparse.ArgumentParser) -> None:
    p.add_argument('--modality', type=cliargs.model_type())

def _remote_rows(args: argparse.Namespace, *, keyword: str, sort: str, action: str) -> tuple[list[dict[str, Any]], int | None]:
    def fetch(page: int, size: int) -> tuple[list[dict[str, Any]], int | None]:
        resp = api.fetch_remote_models(remote_source=args.remote_source, page=page, page_size=size, keyword=keyword, sort=sort, model_types=args.modality, base_models=args.base_models)
        return api.list_page(resp, action)
    return api.collect_rows(fetch, args.limit, 100)

def cmd_browse(rest: list[str]):
    p = remote.list_parser('browse', default_limit=10)
    _modality_option(p)
    args = p.parse_args(rest)
    sort = args.sort or 'Recently'
    rows, total = _remote_rows(args, keyword='', sort=sort, action='browse')
    results = [search.summarize_remote_candidate(item) for item in rows]
    if args.reply_format == 'markdown':
        print(search.compact_candidates_markdown(results))
        return
    payload = {'source': 'remote', 'remote_source': args.remote_source, 'query': {'model_types': args.modality, 'base_models': args.base_models, 'sort': sort, 'limit': args.limit}, 'total': total, 'count': len(results), 'results': results}
    print(json.dumps(payload, ensure_ascii=False, indent=2))

def cmd_search(rest: list[str]):
    p = remote.list_parser('search', default_limit=10)
    p.add_argument('query')
    _modality_option(p)
    args = p.parse_args(rest)
    sort = args.sort or 'Recently'
    semantic_plan = search.build_semantic_plan(args.query, args.modality)
    primary_keyword = (semantic_plan.get('search_queries') or [args.query])[0]
    rows, total = _remote_rows(args, keyword=primary_keyword, sort=sort, action='search')
    candidates = search.format_remote_candidates(rows, semantic_plan, args.modality)
    if args.reply_format == 'markdown':
        print(search.compact_candidates_markdown(candidates, keyword=primary_keyword))
        return
    payload = {'source': 'remote', 'remote_source': args.remote_source, 'query': {'keyword': primary_keyword, 'model_types': args.modality, 'base_models': args.base_models, 'sort': sort, 'limit': args.limit}, 'semantic_plan': semantic_plan, 'total': total, 'count': len(candidates), 'candidates': candidates}
    print(json.dumps(payload, ensure_ascii=False, indent=2))

def cmd_info(rest: list[str]):
    p = cliargs.parser('info', reply_format='json')
    p.add_argument('target', type=accepting('info'))
    p.add_argument('--debug', action='store_true', help='Include the raw debug branch')
    args = p.parse_args(rest)
    kind, object_id = args.target
    out = remote.build_remote_info_output(object_id, api_key_arg=args.api_key, target_kind=kind)
    ensure_remote_info_found(out, object_id)
    out_for_print = out if args.debug else _strip_info_debug_payload(out)
    identity = ((out.get('summary') or {}).get('identity') or {}) if isinstance(out, dict) else {}
    page_url = common.object_page_url(identity.get('type'), object_id, version_id=identity.get('web_app_id') or identity.get('version_id'))
    execution_object_id = str(identity.get('version_id') or identity.get('bizy_model_version_id') or object_id) if str(identity.get('type') or '') == 'Application' else object_id
    print(json.dumps({'source': 'remote-info-from-link', 'page_url': page_url, 'page_object_id': str(identity.get('web_app_id') or identity.get('version_id') or object_id) if str(identity.get('type') or '') == 'Application' else object_id, 'execution_object_id': execution_object_id, 'input_kind': kind, 'original_object_id': object_id, 'resolved_object_id': object_id, 'result': out_for_print}, ensure_ascii=False, indent=2))


def _strip_info_debug_payload(out: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(out, dict):
        return out

    def _scrub(node: Any) -> Any:
        if isinstance(node, dict):
            return {k: _scrub(v) for k, v in node.items() if k != 'raw_node'}
        if isinstance(node, list):
            return [_scrub(v) for v in node]
        return node

    trimmed = {k: v for k, v in out.items() if k != 'raw'}
    summary = trimmed.get('summary')
    if isinstance(summary, dict):
        trimmed['summary'] = _scrub(summary)
    return trimmed

def run_parser(command: str) -> argparse.ArgumentParser:
    p = cliargs.parser(command, reply_format=False)
    p.add_argument('target', type=accepting(command))
    p.add_argument('--prompt')
    for kind in remote.MEDIA_KINDS:
        p.add_argument(f'--{kind}', action='append')
    for attr, _ in remote.FLAG_FIELDS:
        flag = '--' + attr.replace('_', '-')
        if attr == 'random_seed':
            p.add_argument(flag, action='store_true')
        else:
            p.add_argument(flag, type=int if attr in remote.INT_FLAGS else str)
    p.add_argument('--param', action='append', help='Extra raw input_values override: key=value')
    if command == 'run':
        p.add_argument('-o', '--output', type=api.output_destination)
        p.add_argument('--sync', action='store_true', help='Use sync mode instead of async polling mode')
    return p

def plan_app(args: argparse.Namespace) -> dict[str, Any]:
    app_id = args.target.id
    info = remote.build_remote_info_output(app_id, api_key_arg=args.api_key, target_kind=args.target.kind)
    ensure_remote_info_found(info, app_id)
    raw = info.get('raw') or {}
    execution_target = raw.get('execution_target') or {}
    webapp = api.extract_result_data(execution_target.get('webapp_detail') or raw.get('webapp_detail'))
    issues = raw_param_issues(args) + remote.app_input_issues(remote.app_input_nodes(webapp), args)
    return {'id': app_id, 'info': info, 'webapp': webapp, 'issues': issues, 'runnable': bool(execution_target.get('supported') and webapp.get('id'))}

def app_price(args: argparse.Namespace) -> dict[str, Any]:
    return run_report.price_facts(app=True, rates=run_report.gpu_rates(api.resolve_api_key(args.api_key)))

def app_card(plan: dict[str, Any], args: argparse.Namespace, *, price: dict[str, Any] | None = None, quote_id: str | None = None, include_footer: bool = True) -> str:
    facts = price if price is not None else app_price(args)
    return remote.build_remote_prefilled_card(
        plan['info'].get('summary') or {},
        args,
        resolved_object_id=plan['id'],
        webapp_detail_data=plan['webapp'],
        price=facts,
        quote_id=quote_id,
        include_footer=include_footer,
    )

def quote_spec(args: argparse.Namespace, *, output: api.Output | None = None) -> dict[str, Any]:
    out = output if output is not None else getattr(args, 'output', None)
    return {
        'target': {'kind': args.target.kind, 'id': args.target.id},
        'prompt': args.prompt,
        'media': quotes.normalize_media({kind: list(getattr(args, kind, None) or []) for kind in remote.MEDIA_KINDS}),
        'flags': {attr: getattr(args, attr, None) for attr, _ in remote.FLAG_FIELDS},
        'param': list(args.param or []),
        'output': out.serialize() if out is not None else None,
        'sync': bool(getattr(args, 'sync', False)),
    }

def args_from_spec(spec: dict[str, Any], api_key: str) -> argparse.Namespace:
    target_info = spec['target']
    media = spec.get('media') or {}
    flags = spec.get('flags') or {}
    ns: dict[str, Any] = {
        'api_key': api_key,
        'target': Target(target_info['kind'], str(target_info['id'])),
        'prompt': spec.get('prompt'),
        'param': list(spec.get('param') or []),
        'output': api.output_destination(spec['output']) if spec.get('output') else None,
        'sync': bool(spec.get('sync')),
    }
    for kind in remote.MEDIA_KINDS:
        vals = list(media.get(kind) or [])
        ns[kind] = vals or None
    for attr, _ in remote.FLAG_FIELDS:
        ns[attr] = flags.get(attr, False if attr == 'random_seed' else None)
    return argparse.Namespace(**ns)

def require_runnable(plan: dict[str, Any], **context: Any) -> None:
    if plan['runnable']:
        return
    execution_target = (plan['info'].get('raw') or {}).get('execution_target') or {}
    print(json.dumps({'error': 'REMOTE_APP_RUN_NOT_SUPPORTED', 'message': plan['id'], **context, 'detail': execution_target.get('message') or 'The parameters and description were retrieved, but this object cannot be run on your behalf right now. Take the prepared parameters to the web page to run it.', 'reason': execution_target.get('reason') or 'missing_execution_webapp_id', 'support_scope': execution_target.get('support_scope'), 'summary': plan['info'].get('summary')}, ensure_ascii=False, indent=2), file=sys.stderr)
    sys.exit(1)

def cmd_prefill(rest: list[str]):
    args = run_parser('prefill').parse_args(rest)
    plan = plan_app(args)
    common.exit_on_issues(plan['issues'])
    print(app_card(plan, args))

def cmd_run(rest: list[str]):
    args = run_parser('run').parse_args(rest)
    plan = plan_app(args)
    common.exit_on_issues(plan['issues'])
    price = app_price(args)
    if plan['runnable']:
        quote = quotes.create_quote(kind='app', target=plan['id'], spec=quote_spec(args), price=price)
        print(app_card(plan, args, price=price, quote_id=quote['quote_id']))
    else:
        print(app_card(plan, args, price=price, quote_id=None))
    sys.exit(3)

def execute_app_quote(api_key: str, quote: dict[str, Any]):
    args = args_from_spec(quote['spec'], api_key)
    plan = plan_app(args)
    common.exit_on_issues(plan['issues'])
    submit_run(plan, args, quote_id=quote['quote_id'])

def submit_run(plan: dict[str, Any], args: argparse.Namespace, *, quote_id: str):
    require_runnable(plan)
    api_key = args.api_key
    app_id = plan['id']
    summary = plan['info'].get('summary') or {}
    track_cost = not run_report.in_batch_child()
    balance_before = run_report.balance(api_key) if track_cost else None
    media = {kind: [api.upload_input_file(api_key, p) for p in getattr(args, kind, None) or []] for kind in remote.MEDIA_KINDS}
    quotes.claim_quote(quote_id)
    attempt = api.create_remote_task_attempt(api_key, plan['webapp'], args, media, use_async=not args.sync)
    attempt_result = attempt.get('result') or {}
    nested_data = attempt_result.get('data', {}) if isinstance(attempt_result, dict) else {}
    if isinstance(nested_data, dict) and isinstance(nested_data.get('data'), dict):
        nested_data = nested_data.get('data', {})
    request_id = attempt_result.get('data', {}).get('requestId') or attempt_result.get('data', {}).get('request_id') or nested_data.get('requestId') or nested_data.get('request_id') or attempt_result.get('requestId') or attempt_result.get('request_id') if isinstance(attempt_result, dict) else None
    task_id = attempt_result.get('data', {}).get('task_id') or attempt_result.get('data', {}).get('taskId') or nested_data.get('task_id') or nested_data.get('taskId') or attempt_result.get('task_id') or attempt_result.get('taskId') if isinstance(attempt_result, dict) else None
    if request_id:
        print(f'REQUEST_ID:{request_id}')
        outputs_resp = api.poll_until_done(api_key, request_id)
        outputs = api.extract_result_data(outputs_resp).get('outputs', [])
        app_name = (summary.get('identity') or {}).get('name') or 'AI app'
        if not outputs:
            failed_status = 'Timeout' if outputs_resp.get('error') == 'TIMEOUT' else 'Failed'
            print(run_report.result_line(run_report.result_facts(
                status=failed_status, model=app_name, id=app_id, request_id=request_id,
                message=outputs_resp.get('message') or outputs_resp.get('error'),
                before=balance_before, after=run_report.balance(api_key) if track_cost else None, batch_child=not track_cost)))
            print(json.dumps({'error': 'NO_OUTPUTS', 'detail': outputs_resp}, ensure_ascii=False), file=sys.stderr)
            sys.exit(1)
        local_inputs = [local_path for kind in remote.MEDIA_KINDS for local_path in (getattr(args, kind, None) or [])]
        try:
            manifest = api.save_outputs(outputs, args.output, request_id, slug=app_id, prompt=args.prompt, params=attempt.get('payload') or {}, source_files=local_inputs)
        except Exception as exc:
            print(json.dumps({'error': 'RUN_MANIFEST_WRITE_FAILED', 'message': str(exc), 'output': str(args.output.path) if args.output else None, 'request_id': request_id}, ensure_ascii=False), file=sys.stderr)
            sys.exit(1)
        durations = [o['cost_time'] for o in outputs if isinstance(o.get('cost_time'), (int, float))]
        millis = (outputs_resp.get('task', {}).get('cost_times') or {}).get('total_cost_time') or (max(durations) if durations else None)
        facts = run_report.result_facts(
            status='Success', model=app_name, id=app_id, request_id=request_id, millis=millis,
            before=balance_before, after=run_report.balance(api_key) if track_cost else None, batch_child=not track_cost)
        print(run_report.result_line(facts))
        api.emit_downloaded_outputs(manifest)
        local_names = {
            url: Path(local_path).name
            for kind in remote.MEDIA_KINDS
            for local_path, url in zip(getattr(args, kind, None) or [], media.get(kind) or [])
        }
        prompt_text, param_pairs, input_names = run_report.app_summary_fields(
            remote.app_input_nodes(plan.get('webapp')),
            (attempt.get('payload') or {}).get('input_values') or {},
            local_names,
        )
        print('\n' + run_report.summary_card(
            facts=facts,
            prompt=prompt_text,
            params=param_pairs,
            inputs=input_names,
            saved_files=manifest.get('saved_files') or [],
            output_urls=[o.get('object_url') for o in outputs if o.get('object_url')],
        ))
        download_errors = manifest['download_errors']
        if download_errors:
            warning_msg = (
                'The task succeeded; some outputs could not be downloaded. They are recorded in run.json and the original URLs remain available.'
                if manifest.get('manifest_path')
                else f'The task succeeded; some outputs could not be downloaded and no run.json was written. The original URLs remain available; fetch them with `cli.py outputs {request_id} -o <dir>`.'
            )
            print(json.dumps({'warning': 'DOWNLOAD_ERRORS', 'request_id': request_id, 'download_errors': download_errors, 'message': warning_msg}, ensure_ascii=False), file=sys.stderr)
        return
    if task_id:
        print(f'TASK_ID:{task_id}')
        task_status = attempt_result.get('data', {}).get('task_status') or nested_data.get('task_status') or attempt_result.get('task_status')
        if task_status:
            print(f'TASK_STATUS:{task_status}')
        ws_url = attempt_result.get('data', {}).get('ws_url') or nested_data.get('ws_url') or attempt_result.get('ws_url')
        if ws_url:
            print(f'WS_URL:{ws_url}')
        return
    print(json.dumps({'error': 'REMOTE_APP_RUN_ATTEMPT_FAILED', 'message': app_id, 'detail': 'Remote app submit was attempted with currently confirmed fields. Service response attached for next payload alignment.', 'attempt': attempt, 'summary': summary}, ensure_ascii=False, indent=2), file=sys.stderr)
    sys.exit(1)

def cmd_pick(rest: list[str], *, modality: str):
    p = remote.list_parser(f'pick-{modality}', default_limit=10)
    p.add_argument('query')
    args = p.parse_args(rest)
    search.pick_candidates(args.query, modality, remote_source=args.remote_source, sort=args.sort or 'Most Used', base_models=args.base_models, limit=args.limit, reply_format=args.reply_format)
