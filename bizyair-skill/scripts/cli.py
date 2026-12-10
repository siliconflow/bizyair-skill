#!/usr/bin/env python3
"""BizyAir skill CLI.

Usage:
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
  python3 scripts/cli.py download-workflow <link_or_id> [-o output path] [--version v1.0]
  python3 scripts/cli.py prefill <link_or_id> --prompt "xxx"
  python3 scripts/cli.py run <app_id> --prompt "xxx" [--confirm-run]
  python3 scripts/cli.py pick-image "<keyword>"
  python3 scripts/cli.py pick-video "<keyword>"
  python3 scripts/cli.py batch-prefill --model <route> --batch-json '[...]'
  python3 scripts/cli.py batch-prefill --model <route> --batch-json-file ./batch.json
  python3 scripts/cli.py batch-run --model <route> --batch-json '[...]' --confirm-run
  python3 scripts/cli.py batch-status [<batch-dir-or-batch-status.json>]
  python3 scripts/cli.py modelzoo-list --keyword "flux"
  python3 scripts/cli.py modelzoo-detail <endpoint>
  python3 scripts/cli.py modelzoo-price <endpoint>
  python3 scripts/cli.py modelzoo-run <endpoint> --param key=value [--image local.png --image-mode auto|base64|oss] --confirm-run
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
  python3 scripts/cli.py gallery-app-works <AI app link or ID> [--page 1] [--limit 20]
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
  python3 scripts/cli.py model-repost --source-url https://huggingface.co/owner/repo --confirm-publish
  python3 scripts/cli.py model-publish -n model-name -t LoRA -p /path/a.safetensors \
    -b "FLUX.1 D" -cover cover.jpg -i "intro" [--public] [--dry-run] [--confirm-publish]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import common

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


def _run_script_command(module_name: str, flags: list[str], rest: list[str]) -> None:
    import importlib
    script_name = 'app.py' if module_name == 'app' else f'{module_name}.py'
    sys.argv = [str(SCRIPT_DIR / script_name), *flags, *rest]
    importlib.import_module(module_name).main()


def _run_cli_command(module_name: str | None, function_name: str, kwargs: dict, rest: list[str]) -> None:
    if module_name:
        import importlib
        module = importlib.import_module(module_name)
        handler = getattr(module, function_name)
    else:
        handler = globals()[function_name]
    handler(rest, **kwargs)


_SCRIPT_COMMANDS: dict[str, tuple[str, list[str]]] = {
    'check': ('app', ['--check']),
    'wallet': ('app', ['--wallet']),
    'image-menu': ('dispatch', ['--image-menu']),
    'video-menu': ('dispatch', ['--video-menu']),
    'batch-prefill': ('dispatch', ['--batch-prefill']),
    'batch-run': ('dispatch', ['--batch-run']),
    'batch-status': ('dispatch', ['--batch-status']),
    'info': ('app', ['--info-from-link']),
    'browse': ('app', ['--browse']),
    'search': ('app', ['--search']),
    'prefill': ('app', ['--prefill-card']),
    'run': ('app', ['--run']),
    'pick-image': ('app', ['--pick-image-candidates']),
    'pick-video': ('app', ['--pick-video-candidates']),
}

_CLI_COMMANDS: dict[str, tuple[str | None, str, dict]] = {
    'search-workflows': (None, '_search_workflows', {}),
    'download-workflow': ('workflow_download', 'main', {}),
    'modelzoo-list': (None, '_modelzoo_list', {}),
    'modelzoo-detail': (None, '_modelzoo_detail', {}),
    'modelzoo-price': (None, '_modelzoo_price', {}),
    'modelzoo-run': (None, '_modelzoo_run', {}),
    'modelzoo-status': (None, '_modelzoo_status', {}),
    'pick-modelzoo-image': (None, '_modelzoo_pick', {'modality': 'image'}),
    'pick-modelzoo-video': (None, '_modelzoo_pick', {'modality': 'video'}),
    'gallery': ('gallery', 'cmd_gallery', {}),
    'gallery-search': ('gallery', 'cmd_gallery', {}),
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
    'model-repost': ('repost', 'cmd_model_repost', {}),
}


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(0)

    cmd = sys.argv[1]
    rest = sys.argv[2:]

    if cmd in {'help', '--help', '-h'}:
        print(__doc__)
        return

    if cmd == 'gallery-publish':
        import gallery
        gallery.reject_gallery_publish()

    spec = _SCRIPT_COMMANDS.get(cmd)
    if spec:
        module_name, flags = spec
        _run_script_command(module_name, flags, rest)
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
    import search

    query = ""

    remote_source = "community"
    sort = None
    page = 1
    page_size = 50
    limit = 20
    base_models = None
    reply_format = "json"
    api_key = None

    i = 0
    while i < len(rest):
        flag = rest[i]
        if flag in {
            "--remote-source", "--sort", "--page", "--page-size",
            "--limit", "--base-models", "--reply-format", "--api-key",
        }:
            if i + 1 >= len(rest):
                print(f"Parameter {flag} is missing a value", file=sys.stderr)
                sys.exit(2)
            value = rest[i + 1]
            if flag == "--remote-source":
                remote_source = value
            elif flag == "--sort":
                sort = value
            elif flag == "--page":
                try:
                    page = int(value)
                except ValueError:
                    print("--page must be an integer", file=sys.stderr)
                    sys.exit(2)
            elif flag == "--page-size":
                try:
                    page_size = int(value)
                except ValueError:
                    print("--page-size must be an integer", file=sys.stderr)
                    sys.exit(2)
            elif flag == "--limit":
                try:
                    limit = int(value)
                except ValueError:
                    print("--limit must be an integer", file=sys.stderr)
                    sys.exit(2)
            elif flag == "--base-models":
                base_models = value
            elif flag == "--reply-format":
                reply_format = value
            elif flag == "--api-key":
                api_key = value
            i += 2
            continue
        if not flag.startswith("--") and not query:
            query = flag
        i += 1

    if not query:
        print('Usage: cli.py search-workflows "<keyword>" [--remote-source community|official] '
              '[--sort "Recently"] [--limit 20] [--page-size 50] [--base-models "Qwen-Image"] '
              '[--reply-format json|markdown]', file=sys.stderr)
        sys.exit(2)

    if remote_source not in {"community", "official"}:
        print("--remote-source only supports community or official", file=sys.stderr)
        sys.exit(2)
    if reply_format not in {"json", "markdown"}:
        print("--reply-format only supports json or markdown", file=sys.stderr)
        sys.exit(2)

    import remote
    resolved_sort = remote.resolve_list_sort(sort, remote_source=remote_source, default='Recently')
    if resolved_sort not in remote.SUPPORTED_SORTS:
        print(json.dumps({
            'error': 'SORT_NOT_SUPPORTED',
            'message': 'The public list supports only --sort "Most Used" / Recently / "Most Liked" / Auto.',
            'given': sort,
            'supported': sorted(remote.SUPPORTED_SORTS),
        }, ensure_ascii=False), file=sys.stderr)
        sys.exit(2)
    for flag, value in (('--page', page), ('--page-size', page_size), ('--limit', limit)):
        if value < 1:
            print(f'{flag} must be an integer >= 1', file=sys.stderr)
            sys.exit(2)

    search.cmd_search_workflows(
        query,
        api_key_arg=api_key,
        remote_source=remote_source,
        page=page,
        page_size=page_size,
        sort=resolved_sort,
        base_models=base_models,
        limit=limit,
        reply_format=reply_format,
    )


def _get_key(rest: list[str]) -> str:
    import api
    key_arg = None
    if "--api-key" in rest:
        idx = rest.index("--api-key")
        if idx + 1 < len(rest):
            key_arg = rest[idx + 1]
    return api.require_api_key(key_arg)


def _modelzoo_list(rest: list[str]):
    import modelzoo
    import api as _api

    key = _get_key(rest)
    keyword = ""
    if rest and not rest[0].startswith("--"):
        keyword = rest[0]
    elif "--keyword" in rest:
        idx = rest.index("--keyword")
        if idx + 1 < len(rest):
            keyword = rest[idx + 1]

    limit = None
    if "--limit" in rest:
        idx = rest.index("--limit")
        value = rest[idx + 1] if idx + 1 < len(rest) else None
        try:
            limit = int(str(value).strip())
        except (TypeError, ValueError):
            print("--limit must be an integer >= 1", file=sys.stderr)
            sys.exit(2)
        if limit < 1:
            print("--limit must be an integer >= 1", file=sys.stderr)
            sys.exit(2)

    result = _api.require_ok(modelzoo.list_endpoints(key, keyword=keyword), 'modelzoo-list')
    data = (result.get("data") or {}).get("data") or result.get("data") or {}
    items = data.get("list") or []
    if limit is not None:
        items = items[:limit]
    print(f"{data.get('total', len(items))} endpoints in total:")
    for item in items:
        print(f"  {item.get('endpoint'):50} | {item.get('display_name')} | {item.get('category')}")


def _modelzoo_detail(rest: list[str]):
    import modelzoo
    import api as _api

    endpoint = rest[0] if rest and not rest[0].startswith("--") else ""
    if not endpoint:
        print("Usage: cli.py modelzoo-detail <endpoint> [--full]")
        sys.exit(2)

    key = _get_key(rest)
    result = _api.require_ok(modelzoo.get_detail(key, endpoint), 'modelzoo-detail')
    data = (result.get("data") or {}).get("data") or result.get("data") or {}
    _dump_json(data, value_limit=None if "--full" in rest else DEFAULT_VALUE_LIMIT)


def _modelzoo_price(rest: list[str]):
    import modelzoo
    import api as _api
    import run_report

    endpoint = rest[0] if rest and not rest[0].startswith("--") else ""
    if not endpoint:
        print("Usage: cli.py modelzoo-price <endpoint> [--full]")
        sys.exit(2)

    key = _get_key(rest)
    data = _api.extract_result_data(_api.require_ok(modelzoo.get_price(key, endpoint), 'modelzoo-price'))
    detail = _api.extract_result_data(modelzoo.get_detail(key, endpoint))
    facts = run_report.price_facts(price_data=data, min_credits=detail.get("min_credits"))
    print(run_report.price_line(facts))
    if "--full" in rest or facts["basis"] == "unknown":
        _dump_json(data, value_limit=None if "--full" in rest else DEFAULT_VALUE_LIMIT)


def _modelzoo_run(rest: list[str]):
    import modelzoo
    import api as _api
    import run_report

    run = modelzoo.parse_run_args(rest)
    key = _get_key(rest)
    plan = modelzoo.plan_modelzoo(key, run)
    common.exit_on_issues(plan["issues"])
    endpoint, detail_data, output = run["endpoint"], plan["detail"], run["output"]

    if not run["confirm"]:
        print("🧾 **ModelZoo confirmation card (not submitted yet)**")
        print("\n".join(modelzoo.card_lines(key, plan)))
        print("")
        print("Change a value with `--param name=value`. To submit, append `--confirm-run` to the same command.")
        sys.exit(3)

    track_cost = not run_report.in_batch_child()
    balance_before = run_report.balance(key) if track_cost else None
    media_overrides = {
        kind: [_api.media_input_value(key, p, mode=run["image_mode"] if kind == "images" else "oss", kind=kind[:-1]) for p in files]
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

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=2) as pool:
        after_future = pool.submit(run_report.balance, key) if track_cost else None
        manifest = modelzoo.save_task_outputs(
            outputs,
            output,
            endpoint=endpoint,
            request_id=request_id,
            prompt=plan["normalized"].get("prompt"),
            params=payload,
        ) if ok else {}
    balance_after = after_future.result() if after_future else None

    print("\n" + run_report.result_line(run_report.result_facts(
        status=status, model=detail_data.get("display_name") or endpoint, id=endpoint, request_id=request_id,
        millis=(final.get("cost_times") or {}).get("total_cost_time"), message=final.get("message"),
        error_code=final.get("error_code"), before=balance_before, after=balance_after, batch_child=not track_cost,
        next=f"modelzoo-status {request_id} -o {output or '<dir>'}")))
    if ok:
        for media_type in ("texts", "images", "videos", "audios"):
            for url in outputs.get(media_type) or []:
                print(f"  [{media_type}] {url}")
        for saved in manifest.get("saved_files") or []:
            print(f"  [saved] {saved}")
        if manifest.get("manifest_path"):
            print(f"  [manifest] {manifest['manifest_path']}")
        for error in manifest.get("download_errors") or []:
            print(f"  [download_error] {json.dumps(error, ensure_ascii=False)}", file=sys.stderr)
    else:
        sys.exit(1)


def _modelzoo_status(rest: list[str]):
    import modelzoo
    import api as _api

    request_id = rest[0] if rest and not rest[0].startswith("-") else ""
    if not request_id:
        print("Usage: cli.py modelzoo-status <request_id> [-o DIR] [--full]")
        sys.exit(2)
    if "/" in request_id:
        print(json.dumps({"error": "INVALID_REQUEST_ID", "message": f"Pass the bare request ID, not a link: {request_id!r}; nothing was sent."}, ensure_ascii=False), file=sys.stderr)
        sys.exit(2)

    key = _get_key(rest)
    result = _api.require_ok(modelzoo.query_task(key, request_id), 'modelzoo-status')
    data = (result.get("data") or {}).get("data") or result.get("data") or {}
    output = next((rest[i + 1] for i, flag in enumerate(rest[:-1]) if flag in ("-o", "--output")), None)
    if output and data.get("status") == "Success":
        manifest = modelzoo.save_task_outputs(data.get("outputs"), output, request_id=request_id)
        data = {**data, **{k: manifest[k] for k in ("saved_files", "manifest_path", "download_errors")}}
    _dump_json(data, value_limit=None if "--full" in rest else DEFAULT_VALUE_LIMIT)
    if data.get("download_errors"):
        sys.exit(1)


def _modelzoo_pick(rest: list[str], *, modality: str):
    import modelzoo

    query = ""
    if rest and not rest[0].startswith("--"):
        query = rest[0]

    reply_format = "json"
    limit = 10
    i = 0
    while i < len(rest):
        if rest[i] == "--reply-format" and i + 1 < len(rest):
            reply_format = rest[i + 1]
            i += 2
        elif rest[i] == "--limit" and i + 1 < len(rest):
            try:
                limit = max(1, min(30, int(rest[i + 1])))
            except ValueError:
                pass
            i += 2
        else:
            i += 1

    if not query:
        print("Usage: cli.py pick-modelzoo-image|pick-modelzoo-video \"<keyword>\" [--limit N] [--reply-format json|markdown]")
        sys.exit(2)

    key = _get_key(rest)
    payload = modelzoo.pick_endpoint_candidates(key, query, modality, limit=limit)
    if payload.get("error"):
        print(json.dumps(payload, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)

    if reply_format == "markdown":
        print(payload.get("reply_markdown") or "")
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
