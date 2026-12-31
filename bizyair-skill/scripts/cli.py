#!/usr/bin/env python3
"""BizyAir skill CLI.

Usage:
  python3 scripts/cli.py <command> --help              # every option of one command
  python3 scripts/cli.py check
  python3 scripts/cli.py wallet
  python3 scripts/cli.py status <request_id>          # check task status once (no polling)
  python3 scripts/cli.py outputs <request_id> [-o dir]  # fetch outputs / download
  python3 scripts/cli.py upload <local file>            # local file -> OSS URL
  python3 scripts/cli.py image-menu
  python3 scripts/cli.py video-menu
  python3 scripts/cli.py browse --remote-source community --modality Application --sort "Most Used"
  python3 scripts/cli.py search "<keyword>"
  python3 scripts/cli.py search-workflows "<keyword>" [--sort "Recently"] [--limit 20]
  python3 scripts/cli.py info <link_or_id>
  python3 scripts/cli.py prefill <link_or_id> --prompt "xxx"
  python3 scripts/cli.py run <app_id> --prompt "xxx"            # print app card & save quote_id
  python3 scripts/cli.py pick-image "<keyword>"
  python3 scripts/cli.py pick-video "<keyword>"
  python3 scripts/cli.py batch-prefill --model <route> --batch-json '[...]'
  python3 scripts/cli.py batch-prefill --model <route> --batch-json-file ./batch.json
  python3 scripts/cli.py batch-run --model <route> --batch-json '[...]'   # validate & save batch quote_id
  python3 scripts/cli.py batch-status [<batch-dir-or-batch-status.json>]
  python3 scripts/cli.py modelzoo-list --keyword "flux"
  python3 scripts/cli.py modelzoo-detail <endpoint>
  python3 scripts/cli.py modelzoo-price <endpoint>
  python3 scripts/cli.py modelzoo-run <endpoint> --param key=value [--image local.png]
  python3 scripts/cli.py submit <quote_id>             # execute a saved quote once
  python3 scripts/cli.py modelzoo-status <request_id>
  python3 scripts/cli.py modelzoo-md [--save] [--out dir]   # export the full ModelZoo catalog
  python3 scripts/cli.py app-md [--save] [--out dir]        # export the full community AI app catalog
  python3 scripts/cli.py pick-modelzoo-image "<keyword>"
  python3 scripts/cli.py pick-modelzoo-video "<keyword>"

Works gallery:
  python3 scripts/cli.py gallery [--sort Recently|Recommend] [--limit 20]
  python3 scripts/cli.py gallery-search "<keyword>" [--sort Recently|Recommend]
  python3 scripts/cli.py gallery-search --model "qwen image 2.1" [--limit 10] [--max-scan 2] [--refresh]
  python3 scripts/cli.py gallery-detail <work ID or link>
  python3 scripts/cli.py gallery-app-works <AI app link or ID> [--limit 20]
  python3 scripts/cli.py gallery-like <work ID or link>
  python3 scripts/cli.py gallery-favorite <work ID or link>
  python3 scripts/cli.py gallery-unfavorite <work ID or link>

Personal center:
  python3 scripts/cli.py my-profile                          # profile lookup
  python3 scripts/cli.py my-profile published [--kind creation|app|workflow|model|all]
  python3 scripts/cli.py my-profile forked    [--kind creation|app|workflow|model|all]
  python3 scripts/cli.py my-profile generated [--status all|published|unpublished]
  python3 scripts/cli.py my-profile edit --nickname "new nickname" [--description ...] [--avatar URL] [--homepage github=URL]
  python3 scripts/cli.py my-profile edit ... --confirm      # submit profile changes after confirming
  python3 scripts/cli.py my-profile share                    # share link for the personal page

Model hub, plan and account:
  python3 scripts/cli.py models ["keyword"] [--type LoRA] [--base-model Qwen-Image] [--source community|official]
  python3 scripts/cli.py model-detail <model ID or link>
  python3 scripts/cli.py model-types
  python3 scripts/cli.py plan [--with-tiers]
  python3 scripts/cli.py plan-tiers
  python3 scripts/cli.py notifications [--limit 20]
  python3 scripts/cli.py credits [--limit 20]

Model publishing:
  python3 scripts/cli.py model-publish -n model-name -t LoRA -p /path/a.safetensors \
    -b "FLUX.1 D" -cover cover.jpg -i "intro" [--public] [--dry-run] [--confirm-publish]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import cliargs
import common
from target import accepting

DEFAULT_VALUE_LIMIT = 4000


def _truncate_long_values(obj, limit: int | None):
    if limit is None:
        return obj
    if isinstance(obj, str):
        if len(obj) <= limit:
            return obj
        return obj[:limit] + f'...[truncated {len(obj) - limit} characters; pass --full for the complete text]'
    if isinstance(obj, list):
        return [_truncate_long_values(item, limit) for item in obj]
    if isinstance(obj, dict):
        return {key: _truncate_long_values(value, limit) for key, value in obj.items()}
    return obj


def _dump_json(data, *, value_limit: int | None=DEFAULT_VALUE_LIMIT):
    print(json.dumps(_truncate_long_values(data, value_limit), ensure_ascii=False, indent=2))


def _run_cli_command(module_name: str | None, function_name: str, kwargs: dict, rest: list[str]) -> None:
    if module_name:
        import importlib
        module = importlib.import_module(module_name)
        handler = getattr(module, function_name)
    else:
        handler = globals()[function_name]
    handler(rest, **kwargs)


_CLI_COMMANDS: dict[str, tuple[str | None, str, dict]] = {
    'check': ('app', 'cmd_check', {}),
    'wallet': ('app', 'cmd_wallet', {}),
    'image-menu': ('dispatch', 'cmd_menu', {'modality': 'image'}),
    'video-menu': ('dispatch', 'cmd_menu', {'modality': 'video'}),
    'batch-prefill': ('dispatch', 'cmd_batch', {'command': 'batch-prefill'}),
    'batch-run': ('dispatch', 'cmd_batch', {'command': 'batch-run'}),
    'batch-status': ('dispatch', 'cmd_batch_status', {}),
    'info': ('app', 'cmd_info', {}),
    'browse': ('app', 'cmd_browse', {}),
    'search': ('app', 'cmd_search', {}),
    'prefill': ('app', 'cmd_prefill', {}),
    'run': ('app', 'cmd_run', {}),
    'pick-image': ('app', 'cmd_pick', {'modality': 'image'}),
    'pick-video': ('app', 'cmd_pick', {'modality': 'video'}),
    'search-workflows': (None, '_search_workflows', {}),
    'modelzoo-list': (None, '_modelzoo_list', {}),
    'modelzoo-detail': (None, '_modelzoo_detail', {}),
    'modelzoo-price': (None, '_modelzoo_price', {}),
    'modelzoo-run': (None, '_modelzoo_run', {}),
    'submit': (None, '_submit', {}),
    'modelzoo-status': (None, '_modelzoo_status', {}),
    'pick-modelzoo-image': (None, '_modelzoo_pick', {'modality': 'image'}),
    'pick-modelzoo-video': (None, '_modelzoo_pick', {'modality': 'video'}),
    'gallery': ('gallery', 'cmd_gallery', {'command': 'gallery'}),
    'gallery-search': ('gallery', 'cmd_gallery', {'command': 'gallery-search'}),
    'gallery-app-works': ('gallery', 'cmd_gallery_app_works', {}),
    'gallery-detail': ('gallery', 'cmd_gallery_detail', {}),
    'gallery-like': ('gallery', 'cmd_gallery_like', {}),
    'gallery-favorite': ('gallery', 'cmd_gallery_favorite', {}),
    'gallery-unfavorite': ('gallery', 'cmd_gallery_unfavorite', {}),
    'modelzoo-md': ('catalog', 'cmd_modelzoo_md', {}),
    'app-md': ('catalog', 'cmd_app_md', {}),
    'status': ('tasks', 'cmd_status', {}),
    'outputs': ('tasks', 'cmd_outputs', {}),
    'upload': ('tasks', 'cmd_upload', {}),
    'models': ('hub', 'cmd_models', {}),
    'model-detail': ('hub', 'cmd_model_detail', {}),
    'model-types': ('hub', 'cmd_model_types', {}),
    'my-profile': ('personal', 'cmd_my_profile', {}),
    'plan': ('account', 'cmd_plan', {}),
    'plan-tiers': ('account', 'cmd_plan_tiers', {}),
    'notifications': ('account', 'cmd_notifications', {}),
    'credits': ('account', 'cmd_credits', {}),
    'model-publish': ('publish', 'cmd_model_publish', {}),
}


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(line_buffering=True)

    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(0)

    cmd = sys.argv[1]
    rest = sys.argv[2:]

    if cmd in {'help', '--help', '-h'}:
        print(__doc__)
        return

    spec = _CLI_COMMANDS.get(cmd)
    if spec:
        module_name, function_name, kwargs = spec
        _run_cli_command(module_name, function_name, kwargs, rest)
        return

    print(f"Unknown command: {cmd}")
    print(__doc__)
    sys.exit(2)


def _search_workflows(rest: list[str]):
    import remote
    import search
    p = remote.list_parser('search-workflows', default_limit=20)
    p.add_argument('query')
    args = p.parse_args(rest)
    search.cmd_search_workflows(args)


def _modelzoo_list(rest: list[str]):
    import modelzoo
    import api as _api

    p = cliargs.parser('modelzoo-list')
    cliargs.flag_or_positional(p, '--keyword')
    p.add_argument('--category', dest='categories', type=cliargs.comma_list, action='extend', default=[])
    p.add_argument('--limit', type=cliargs.positive_int, default=20)
    args = p.parse_args(rest)
    key = _api.require_api_key(args.api_key)
    items, total = _api.collect_rows(
        lambda page, size: _api.list_page(
            modelzoo.list_endpoints(key, keyword=args.keyword, categories=args.categories or None, page=page, page_size=size),
            'modelzoo-list',
        ),
        args.limit, 100)
    enriched = [{**item, 'min_price_usd': common.format_usd(item.get('min_credits'))} for item in items]
    if args.reply_format == 'json':
        _dump_json({'keyword': args.keyword, 'categories': args.categories, 'total': total, 'count': len(enriched), 'results': enriched})
        return
    print(f"{total if total is not None else len(enriched)} endpoints in total:")
    for item in enriched:
        price = f" | from {item['min_price_usd']}" if item.get('min_price_usd') else ""
        print(f"  {item.get('endpoint'):50} | {item.get('display_name')} | {item.get('category')}{price}")


def _endpoint_parser(command: str, *, reply_format: bool | str=False):
    p = cliargs.parser(command, reply_format=reply_format)
    p.add_argument('target', type=accepting(command))
    p.add_argument('--full', action='store_true')
    return p


def _modelzoo_detail(rest: list[str]):
    import modelzoo
    import api as _api

    args = _endpoint_parser('modelzoo-detail', reply_format='json').parse_args(rest)
    key = _api.require_api_key(args.api_key)
    result = _api.require_ok(modelzoo.get_detail(key, args.target.id), 'modelzoo-detail')
    data = (result.get("data") or {}).get("data") or result.get("data") or {}
    _dump_json(data, value_limit=None if args.full else DEFAULT_VALUE_LIMIT)


def _modelzoo_price(rest: list[str]):
    import modelzoo
    import api as _api
    import run_report

    args = _endpoint_parser('modelzoo-price', reply_format=True).parse_args(rest)
    endpoint = args.target.id
    key = _api.require_api_key(args.api_key)
    data = _api.extract_result_data(_api.require_ok(modelzoo.get_price(key, endpoint), 'modelzoo-price'))
    detail = _api.extract_result_data(_api.require_ok(modelzoo.get_detail(key, endpoint), 'modelzoo-detail'))
    facts = run_report.price_facts(price_data=data, min_credits=detail.get("min_credits"))
    if args.reply_format == 'json':
        _dump_json({'endpoint': endpoint, 'price': facts, 'price_table': data}, value_limit=None if args.full else DEFAULT_VALUE_LIMIT)
        return
    print(run_report.price_line(facts))
    if args.full or facts["basis"] == "unknown":
        _dump_json(data, value_limit=None if args.full else DEFAULT_VALUE_LIMIT)


def _modelzoo_run(rest: list[str]):
    import modelzoo
    import api as _api
    import quotes

    run = modelzoo.parse_run_args(rest)
    key = _api.require_api_key(run["api_key"])
    plan = modelzoo.plan_modelzoo(key, run)
    common.exit_on_issues(plan["issues"])
    lines, price = modelzoo.card_with_price(key, plan)
    quote = quotes.create_quote(kind="modelzoo", target=run["endpoint"], spec=modelzoo.quote_spec(run), price=price)
    print("🧾 **ModelZoo confirmation card (not submitted yet)**")
    print("\n".join(lines))
    print("")
    print("Change a value with `--param name=value`.")
    print("")
    print(quotes.quote_footer(quote['quote_id']))
    sys.exit(3)


def _execute_modelzoo(key: str, quote: dict):
    import modelzoo
    import api as _api
    import quotes
    import run_report
    from concurrent.futures import ThreadPoolExecutor

    run = modelzoo.run_from_spec(quote["spec"], key)
    output = run["output"]
    plan = modelzoo.plan_modelzoo(key, run)
    common.exit_on_issues(plan["issues"])
    endpoint, detail_data = run["endpoint"], plan["detail"]

    track_cost = not run_report.in_batch_child()
    if track_cost:
        with ThreadPoolExecutor(max_workers=2) as pool:
            bal_future = pool.submit(run_report.balance, key)
            quote_future = pool.submit(modelzoo.quote_indicative_price, key, plan)
            balance_before = bal_future.result()
            quoted_credits = quote_future.result()
        quotes.verify_live_price(quote["quote_id"], quote.get("quoted_usd"), quoted_credits)
    else:
        balance_before = None
        quoted_credits = None
    media_overrides = {
        kind: [_api.upload_input_file(key, p) for p in files]
        for kind, files in plan["media"].items() if files
    }
    payload = modelzoo.build_task_payload(detail_data, plan["normalized"], media_overrides=media_overrides)
    if not payload:
        print(json.dumps({
            "error": "MODELZOO_EMPTY_PAYLOAD",
            "message": "Parameters are empty; the task was not submitted",
            "endpoint": endpoint,
        }, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)

    quotes.claim_quote(quote["quote_id"])
    print(f"Submitting task: {endpoint}")
    print(f"Parameters: {json.dumps(payload, ensure_ascii=False)[:500]}")

    create_result = _api.require_ok(modelzoo.create_task(key, endpoint, payload), 'modelzoo-run create')
    create_data = (create_result.get("data") or {}).get("data") or create_result.get("data") or {}
    request_id = create_data.get("request_id")

    if not request_id:
        print(f"Create failed: {json.dumps(create_result, ensure_ascii=False)[:500]}")
        sys.exit(1)

    print(f"REQUEST_ID:{request_id}")
    print("Polling...")

    final = modelzoo.poll_until_done(key, request_id)
    status = final.get("status")
    outputs = final.get("outputs") or {}
    ok = status == "Success"

    local_inputs = [path for kind in ("images", "audios", "videos") for path in (plan["media"].get(kind) or [])]
    def _save_run() -> dict:
        try:
            return _api.save_outputs(
                outputs,
                output,
                request_id,
                slug=endpoint,
                endpoint=endpoint,
                prompt=plan["normalized"].get("prompt"),
                params=payload,
                source_files=local_inputs,
            )
        except Exception as exc:
            return {
                "saved_files": [],
                "manifest_path": None,
                "download_errors": [{"index": 0, "media_type": "manifest", "error": str(exc)}],
            }

    with ThreadPoolExecutor(max_workers=2) as pool:
        after_future = pool.submit(run_report.balance, key) if track_cost else None
        manifest = _save_run() if ok else {}
    balance_after = after_future.result() if after_future else None

    facts = run_report.result_facts(
        status=status, model=detail_data.get("display_name") or endpoint, id=endpoint, request_id=request_id,
        millis=(final.get("cost_times") or {}).get("total_cost_time"), message=final.get("message") or final.get("error"),
        error_code=final.get("error_code"), before=balance_before, after=balance_after,
        quoted_credits=quoted_credits, batch_child=not track_cost,
        next=f"modelzoo-status {request_id} -o {output.path if output else '<dir>'}")
    print("\n" + run_report.result_line(facts))
    if ok:
        output_urls = []
        for media_type in ("texts", "images", "videos", "audios"):
            for url in outputs.get(media_type) or []:
                print(f"  [{media_type}] {url}")
                if media_type != "texts":
                    output_urls.append(url)
        for saved in manifest.get("saved_files") or []:
            print(f"  [saved] {saved}")
        if manifest.get("manifest_path"):
            print(f"  [manifest] {manifest['manifest_path']}")
        prompt_text, param_pairs, input_names = run_report.modelzoo_summary_fields(detail_data, payload, plan.get("payload"))
        print("\n" + run_report.summary_card(
            facts=facts, prompt=prompt_text, params=param_pairs, inputs=input_names,
            saved_files=manifest.get("saved_files") or [], output_urls=output_urls,
        ))
        download_errors = manifest.get("download_errors") or []
        for error in download_errors:
            print(f"  [download_error] {json.dumps(error, ensure_ascii=False)}", file=sys.stderr)
        if download_errors:
            print(f"  [download_hint] Outputs remain available; retry with: cli.py modelzoo-status {request_id} -o <dir>", file=sys.stderr)
    else:
        sys.exit(1)


def _submit(rest: list[str]):
    import api as _api
    import app as _app
    import batch as _batch
    import quotes

    p = cliargs.parser('submit', reply_format=False)
    p.add_argument('quote_id', help='One-time QUOTE_ID returned by modelzoo-run, run, or batch-run')
    args = p.parse_args(rest)
    quote = quotes.load_quote(args.quote_id)
    key = _api.require_api_key(args.api_key)
    kind = quote.get('kind')
    if kind == 'modelzoo':
        _execute_modelzoo(key, quote)
    elif kind == 'app':
        _app.execute_app_quote(key, quote)
    elif kind == 'batch':
        _batch.execute_batch_quote(key, quote, api_key_arg=args.api_key)
    else:
        quotes.fail('QUOTE_INVALID', f'Unknown quote kind: {kind!r}', quote_id=quote.get('quote_id'))


def _modelzoo_status(rest: list[str]):
    import modelzoo
    import api as _api

    p = _endpoint_parser('modelzoo-status', reply_format='json')
    p.add_argument('-o', '--output', type=_api.output_destination)
    args = p.parse_args(rest)
    request_id = args.target.id
    key = _api.require_api_key(args.api_key)
    result = _api.require_ok(modelzoo.query_task(key, request_id), 'modelzoo-status')
    data = (result.get("data") or {}).get("data") or result.get("data") or {}
    if args.output and data.get("status") == "Success":
        try:
            manifest = _api.save_outputs(data.get("outputs"), args.output, request_id)
            data = {**data, **{k: manifest[k] for k in ("saved_files", "manifest_path", "download_errors")}}
        except Exception as exc:
            data = {**data, "saved_files": [], "manifest_path": None, "download_errors": [{"index": 0, "media_type": "manifest", "error": str(exc)}]}
    _dump_json(data, value_limit=None if args.full else DEFAULT_VALUE_LIMIT)
    if data.get("download_errors"):
        sys.exit(1)


def _modelzoo_pick(rest: list[str], *, modality: str):
    import modelzoo
    import api as _api

    p = cliargs.parser(f'pick-modelzoo-{modality}')
    p.add_argument('query')
    p.add_argument('--limit', type=cliargs.positive_int, default=10)
    args = p.parse_args(rest)
    payload = modelzoo.pick_endpoint_candidates(_api.require_api_key(args.api_key), args.query, modality, limit=args.limit)
    if payload.get("error"):
        print(json.dumps(payload, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)

    if args.reply_format == "markdown":
        print(payload.get("reply_markdown") or "")
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
