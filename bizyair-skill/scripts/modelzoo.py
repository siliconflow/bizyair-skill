from __future__ import annotations

import json
import math
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from common import (
    MODELZOO_DETAIL_URL, MODELZOO_INDICATIVE_PRICE_URL, MODELZOO_LIST_URL, MODELZOO_PRICE_URL,
    MODELZOO_TASK_URL,
    MAX_POLL_SECONDS, poll_delay, is_discovery_query,
)

import api
import capabilities
import cliargs
import common
import run_report
from target import accepting


def _coerce_param(field_type: str, value: Any) -> Any:
    if value is None:
        return value
    ft = (field_type or "").lower()
    if ft in ("number", "slider", "slides"):
        try:
            return float(value) if "." in str(value) else int(value)
        except (ValueError, TypeError):
            return value
    if ft == "seed":
        try:
            return int(value)
        except (ValueError, TypeError):
            return -1
    if ft == "boolean":
        if isinstance(value, bool):
            return value
        return str(value).lower() in ("true", "1", "yes")
    if ft == "images":
        if isinstance(value, list):
            return value
        return [str(value)]
    return value


_FIELD_ALIASES: dict[str, list[str]] = {
    'ratio': ['aspect_ratio'],
    'aspect_ratio': ['ratio'],
    'size': ['resolution', 'image_size'],
    'resolution': ['size', 'image_size'],
    'image_size': ['resolution', 'size'],
}


def _resolve_user_param(field_name: str, user_params: dict[str, Any]) -> tuple[Any, bool]:
    if field_name in user_params:
        return user_params[field_name], True
    for alias in _FIELD_ALIASES.get(field_name, []):
        if alias in user_params:
            return user_params[alias], True
    return None, False


def parse_param_pairs(raw_params: list[str] | None) -> tuple[dict[str, str], list[dict[str, Any]]]:
    params: dict[str, str] = {}
    issues: list[dict[str, Any]] = []
    for raw in raw_params or []:
        text = str(raw)
        if "=" not in text:
            issues.append({
                "param": text,
                "error": "MISSING_EQUALS",
                "message": f"--param expects key=value, got {text!r}",
            })
            continue
        key, value = text.split("=", 1)
        key = key.strip()
        if not key:
            issues.append({
                "param": text,
                "error": "EMPTY_PARAM_NAME",
                "message": f"the key of --param must not be empty, got {text!r}",
            })
            continue
        params[key] = value
    return params, issues


def _schema_available(detail_data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        str(param.get("field_name")): param
        for param in (detail_data.get("input_params") or [])
        if param.get("field_name")
    }


def _resolve_schema_field(key: str, schema: dict[str, dict[str, Any]]) -> tuple[str | None, list[str]]:
    if key in schema:
        return key, [key]
    candidates = [
        field_name
        for field_name in schema
        if key in (_FIELD_ALIASES.get(field_name) or [])
    ]
    if len(candidates) == 1:
        return candidates[0], candidates
    return None, candidates


def _validate_param_value(
    param: dict[str, Any],
    value: Any,
) -> tuple[Any, dict[str, Any] | None]:
    field_name = str(param.get("field_name") or "")
    field_label = str(param.get("field_label") or field_name)
    ft = str(param.get("field_type") or "").lower()
    options = param.get("field_options") if isinstance(param.get("field_options"), dict) else {}

    def issue(code: str, message: str, **extra: Any) -> dict[str, Any]:
        return {
            "param": field_name,
            "label": field_label,
            "error": code,
            "message": message,
            **extra,
        }

    if ft == "customtext":
        text = "" if value is None else str(value)
        if not text.strip() and param.get("required"):
            return value, issue("EMPTY_VALUE", f"{field_label} must not be empty")
        return text, None

    if ft == "combo":
        raw_values = options.get("values") or []
        if not raw_values:
            return value, None
        normalized = str(value).strip()
        for raw_item in raw_values:
            if normalized.lower() == str(raw_item).lower():
                return raw_item, None
        allowed = [str(item) for item in raw_values]
        return value, issue(
            "INVALID_OPTION",
            f"{field_label} does not support {value!r}; allowed values: {' / '.join(allowed)}",
            allowed=allowed,
        )

    if ft in ("number", "slider", "slides"):
        try:
            number = float(str(value).strip())
        except (TypeError, ValueError):
            return value, issue("INVALID_NUMBER", f"{field_label} needs a number, got {value!r}")
        if not math.isfinite(number):
            return value, issue("INVALID_NUMBER", f"{field_label} needs a finite number, got {value!r}")
        if number.is_integer():
            number = int(number)
        min_value = options.get("min")
        max_value = options.get("max")
        step = options.get("step")
        if isinstance(min_value, (int, float)) and number < min_value:
            return value, issue("OUT_OF_RANGE", f"{field_label} must not be less than {min_value}, got {number}")
        if isinstance(max_value, (int, float)) and number > max_value:
            return value, issue("OUT_OF_RANGE", f"{field_label} must not be greater than {max_value}, got {number}")
        if isinstance(step, (int, float)) and step:
            base = min_value if isinstance(min_value, (int, float)) else 0
            quotient = (number - base) / step
            if abs(quotient - round(quotient)) > 1e-9:
                return value, issue("INVALID_STEP", f"{field_label} must increase in steps of {step}, got {number}")
        return number, None

    if ft == "seed":
        try:
            seed = int(str(value).strip())
        except (TypeError, ValueError):
            return value, issue("INVALID_SEED", f"{field_label} needs an integer, got {value!r}")
        if seed != -1:
            min_value = options.get("min")
            max_value = options.get("max")
            if isinstance(min_value, (int, float)) and seed < min_value:
                return value, issue("OUT_OF_RANGE", f"{field_label} must not be less than {min_value}, got {seed}")
            if isinstance(max_value, (int, float)) and seed > max_value:
                return value, issue("OUT_OF_RANGE", f"{field_label} must not be greater than {max_value}, got {seed}")
        return seed, None

    if ft == "boolean":
        if isinstance(value, bool):
            return value, None
        low = str(value).strip().lower()
        if low in {"true", "1", "yes", "on"}:
            return True, None
        if low in {"false", "0", "no", "off"}:
            return False, None
        return value, issue("INVALID_BOOLEAN", f"{field_label} needs true/false, got {value!r}")

    if ft == "image_size":
        text = str(value).strip()
        normalized = text.lower().replace("*", "x")
        parts = normalized.split("x")
        if len(parts) != 2 or not all(part.strip().isdigit() for part in parts):
            return value, issue("INVALID_IMAGE_SIZE", f"{field_label} needs width x height (for example 1280x720), got {value!r}")
        width, height = (int(part.strip()) for part in parts)
        if width <= 0 or height <= 0:
            return value, issue("INVALID_IMAGE_SIZE", f"{field_label} width and height must be greater than 0, got {value!r}")
        for dim_name, dim_val, lo, hi, step in (
            ("width", width, options.get("min_width"), options.get("max_width"), options.get("width_step")),
            ("height", height, options.get("min_height"), options.get("max_height"), options.get("height_step")),
        ):
            if isinstance(lo, (int, float)) and dim_val < lo:
                return value, issue("INVALID_IMAGE_SIZE", f"{field_label} {dim_name} must be at least {int(lo)}, got {width}x{height}")
            if isinstance(hi, (int, float)) and dim_val > hi:
                return value, issue("INVALID_IMAGE_SIZE", f"{field_label} {dim_name} must be at most {int(hi)}, got {width}x{height}")
            if isinstance(step, (int, float)) and step > 0 and dim_val % int(step) != 0:
                return value, issue("INVALID_IMAGE_SIZE", f"{field_label} {dim_name} must be a multiple of {int(step)}, got {width}x{height}")
        pixels = width * height
        min_px, max_px = options.get("min_pixels"), options.get("max_pixels")
        if isinstance(min_px, (int, float)) and pixels < min_px:
            return value, issue("INVALID_IMAGE_SIZE", f"{field_label} pixel count ({pixels}) must be at least {int(min_px)}, got {width}x{height}")
        if isinstance(max_px, (int, float)) and pixels > max_px:
            return value, issue("INVALID_IMAGE_SIZE", f"{field_label} pixel count ({pixels}) must be at most {int(max_px)}, got {width}x{height}")
        ratio = width / height
        min_ar, max_ar = options.get("min_aspect_ratio"), options.get("max_aspect_ratio")
        if isinstance(min_ar, (int, float)) and ratio < min_ar - 1e-9:
            return value, issue("INVALID_IMAGE_SIZE", f"{field_label} aspect ratio ({ratio:.2f}) must be at least {min_ar}, got {width}x{height}")
        if isinstance(max_ar, (int, float)) and ratio > max_ar + 1e-9:
            return value, issue("INVALID_IMAGE_SIZE", f"{field_label} aspect ratio ({ratio:.2f}) must be at most {max_ar}, got {width}x{height}")
        return f"{width}x{height}", None

    if ft in ("images", "audios", "videos"):
        cleared = value == [] or (isinstance(value, str) and value.strip().lower() in {"", "[]", "none", "null"})
        if cleared:
            if param.get("required"):
                return value, issue("MISSING_REQUIRED", f"Missing required parameter {field_label} (field_name={field_name})")
            return None, None
        items = value if isinstance(value, list) else [str(value)]
        example = param.get("field_value")
        examples = {str(u) for u in (example if isinstance(example, list) else [example]) if u}
        for item in items:
            if str(item) in examples:
                return value, issue("SAMPLE_MEDIA_URL", f"{field_label} was given the endpoint's example media {item!r}, which is not the user's file; pass the user's file with --image / --audio / --video or a real URL")
            if not str(item).lower().startswith(("http://", "https://")):
                return value, issue("LOCAL_PATH_IN_URL_FIELD", f"{field_label} needs an http(s) URL, got {item!r}; upload a local file first with `cli.py upload <file>`, or pass it with --image / --audio / --video")
        return items, None

    return value, None


def validate_user_params(
    detail_data: dict[str, Any],
    user_params: dict[str, Any],
    *,
    supplied_media_types: set[str] | None = None,
    image_count: int = 0,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    schema = _schema_available(detail_data)
    if not schema:
        return dict(user_params or {}), [{
            "param": "",
            "error": "MODELZOO_DETAIL_EMPTY",
            "message": "The remote side returned no input_params, so parameters cannot be validated",
        }]

    provided = dict(user_params or {})
    supplied_media = set(supplied_media_types or set())

    if (
        "width" in provided
        and "height" in provided
        and "width" not in schema
        and "height" not in schema
        and "image_size" in schema
    ):
        provided["image_size"] = f"{provided.pop('width')}x{provided.pop('height')}"

    normalized: dict[str, Any] = {}
    issues: list[dict[str, Any]] = []
    available = sorted(schema)

    schema_media_types = {
        str(param.get("field_type") or "").lower()
        for param in schema.values()
        if str(param.get("field_type") or "").lower() in {"images", "audios", "videos"}
    }
    for media_type in sorted(supplied_media):
        if media_type not in schema_media_types:
            issues.append({
                "param": media_type,
                "error": "UNSUPPORTED_MEDIA_TYPE",
                "message": f"This endpoint has no {media_type} input field; available media fields: {', '.join(sorted(schema_media_types)) or 'none'}",
            })

    first_image = next((p for p in (detail_data.get("input_params") or []) if str(p.get("field_type") or "").lower() == "images" and p.get("field_name")), None)
    limit = ((first_image or {}).get("field_options") or {}).get("max_upload_num")
    if first_image and isinstance(limit, int) and image_count > limit:
        issues.append({
            "param": str(first_image["field_name"]),
            "error": "TOO_MANY_MEDIA",
            "message": f"{image_count} images were given but {first_image['field_name']} accepts at most {limit}; --image fills only that first image field, pass other image fields with --param <field>=<url> (get a URL with `cli.py upload <file>`)",
        })

    for key, value in provided.items():
        field_name, candidates = _resolve_schema_field(str(key), schema)
        if not field_name:
            if len(candidates) > 1:
                message = f"Parameter {key!r} is ambiguous; it may map to: {' / '.join(candidates)}; please pass the exact field_name"
            else:
                message = f"Unknown parameter {key!r}; this endpoint supports: {', '.join(available)}"
            issues.append({
                "param": str(key),
                "error": "UNKNOWN_PARAM",
                "message": message,
                "available_params": available,
            })
            continue
        validated, param_issue = _validate_param_value(schema[field_name], value)
        if param_issue:
            issues.append(param_issue)
            continue
        normalized[field_name] = validated

    for field_name, param in schema.items():
        if not param.get("required"):
            continue
        field_type = str(param.get("field_type") or "").lower()
        if field_name in normalized:
            continue
        if field_type in supplied_media:
            continue
        default_value = param.get("field_value")
        if field_type == "customtext" or default_value is None:
            field_label = str(param.get("field_label") or field_name)
            issues.append({
                "param": field_name,
                "label": field_label,
                "error": "MISSING_REQUIRED",
                "message": f"Missing required parameter {field_label} (field_name={field_name})",
            })

    return normalized, issues


def example_media_fields(detail_data: dict[str, Any], provided: dict[str, Any], supplied_media_types: set[str]) -> list[str]:
    covered: set[str] = set()
    stale: list[str] = []
    for param in detail_data.get("input_params") or []:
        name = param.get("field_name")
        ft = str(param.get("field_type") or "").lower()
        if not name or ft not in ("images", "audios", "videos"):
            continue
        if ft in supplied_media_types and ft not in covered:
            covered.add(ft)
            continue
        if param.get("required") and name not in provided and param.get("field_value"):
            stale.append(str(name))
    return stale


MEDIA_FLAGS = {"--image": "images", "--audio": "audios", "--video": "videos"}
RANK_POOL = 50


def run_parser():
    p = cliargs.parser("modelzoo-run", reply_format=False)
    p.add_argument("target", type=accepting("modelzoo-run"))
    p.add_argument("--param", action="append", default=[])
    for flag in MEDIA_FLAGS:
        p.add_argument(flag, action="append", default=[])
    p.add_argument("--image-url", dest="image_urls", action="append")
    p.add_argument("-o", "--output", type=api.output_destination)
    return p


def parse_run_args(rest: list[str]) -> dict[str, Any]:
    args = run_parser().parse_args(rest)
    params, issues = parse_param_pairs(args.param)
    if args.image_urls:
        params["image_urls"] = args.image_urls
    media = {kind: getattr(args, flag[2:]) for flag, kind in MEDIA_FLAGS.items()}
    return {"endpoint": args.target.id, "params": params, "media": media, "output": args.output,
            "api_key": args.api_key, "issues": issues}


def quote_spec(run: dict[str, Any], *, output: api.Output | None = None) -> dict[str, Any]:
    import quotes
    out = output if output is not None else run.get("output")
    return {
        "endpoint": run["endpoint"],
        "params": dict(run.get("params") or {}),
        "media": quotes.normalize_media(run.get("media") or {}),
        "output": out.serialize() if out is not None else None,
    }


def run_from_spec(spec: dict[str, Any], api_key: str) -> dict[str, Any]:
    return {
        "endpoint": spec["endpoint"],
        "params": dict(spec.get("params") or {}),
        "media": {k: list(v) for k, v in (spec.get("media") or {}).items()},
        "output": api.output_destination(spec["output"]) if spec.get("output") else None,
        "api_key": api_key,
        "issues": [],
    }


def plan_modelzoo(api_key: str, run: dict[str, Any]) -> dict[str, Any]:
    endpoint, params, media = run["endpoint"], run["params"], run["media"]
    result = api.require_ok(get_detail(api_key, endpoint), "modelzoo detail")
    detail = (result.get("data") or {}).get("data") or result.get("data") or {}
    if not detail.get("input_params"):
        print(json.dumps({"error": "MODELZOO_DETAIL_EMPTY", "message": f"Cannot fetch the parameter definition for {endpoint}; nothing was submitted", "endpoint": endpoint}, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
    supplied = {kind for kind, files in media.items() if files} | ({"images"} if params.get("image_urls") else set())
    normalized, issues = validate_user_params(detail, params, supplied_media_types=supplied, image_count=len(media["images"]))
    issues = run["issues"] + api.local_file_issues({flag: media[kind] for flag, kind in MEDIA_FLAGS.items()}) + issues + [
        {"param": name, "error": "SAMPLE_MEDIA_URL", "message": f"Required media field {name} still holds the endpoint's example media; pass the user's file with --image / --audio / --video, or --param {name}=<url>"}
        for name in example_media_fields(detail, normalized, supplied)
    ]
    placeholders = {kind: [f"<local file: {path}>" for path in files] for kind, files in media.items() if files}
    return {**run, "detail": detail, "normalized": normalized, "payload": build_task_payload(detail, normalized, media_overrides=placeholders), "issues": issues}


def quote_indicative_price(api_key: str, plan: dict[str, Any]) -> str | None:
    quote_media = {kind: ["<local file>"] * len(files) for kind, files in plan["media"].items() if files}
    quote_payload = build_task_payload(plan["detail"], plan["normalized"], media_overrides=quote_media)
    return get_indicative_price(api_key, plan["endpoint"], quote_payload)


def card_with_price(api_key: str, plan: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
    endpoint, detail, payload = plan["endpoint"], plan["detail"], plan["payload"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        price_future = pool.submit(get_price, api_key, endpoint)
        estimate = pool.submit(quote_indicative_price, api_key, plan).result()
    price_result = price_future.result()
    price_data = api.extract_result_data(price_result) if api.result_is_ok(price_result) else {}
    facts = run_report.price_facts(estimate_credits=estimate, price_data=price_data, payload=payload, min_credits=detail.get("min_credits"))
    lines = [
        f"- **Model**: {detail.get('display_name') or endpoint} (`{endpoint}`)",
        run_report.price_line(facts),
        "- **Parameters**:",
    ]
    for field in sorted(detail.get("input_params") or [], key=lambda f: f.get("sort") or 0):
        name = field.get("field_name")
        if not name:
            continue
        value = payload.get(name)
        text = "(not set)" if name not in payload else (", ".join(str(v) for v in value) or "[]") if isinstance(value, list) else str(value)
        display_text = f"{text[:500]}..." if len(text) > 500 else text
        line = f"  - `{name}` = {display_text}"
        if field.get("required"):
            line += " (required)"
        options = (field.get("field_options") or {}).get("values")
        tooltip = field.get("field_tooltip")
        if options:
            line += " — options: " + " / ".join(str(o) for o in options)
        elif tooltip and tooltip != field.get("field_label"):
            line += f" — {tooltip}"
        lines.append(line)
    return lines, facts


def _strip_default_media(value: Any, default_urls: set[str]) -> Any:
    if isinstance(value, list):
        filtered = [u for u in value if str(u) not in default_urls]
        return filtered if filtered else value
    return value


def list_endpoints(
    api_key: str,
    *,
    keyword: str = "",
    tags: list[str] | None = None,
    categories: list[str] | None = None,
    sort: str = "Auto",
    page: int = 1,
    page_size: int = 20,
    show_deprecated: bool = False,
) -> dict[str, Any]:

    url = f"{MODELZOO_LIST_URL}?current={page}&page_size={page_size}"
    if keyword:
        url += f"&keyword={urllib.parse.quote(keyword)}"
    if sort:
        url += f"&sort={sort}"
    body = {
        "tags": tags or [],
        "categories": categories or [],
        "show_deprecated": show_deprecated,
    }
    return api.safe_request_json("POST", url, api_key, payload=body)


def get_detail(api_key: str, endpoint: str) -> dict[str, Any]:

    return api.safe_request_json("GET", MODELZOO_DETAIL_URL.format(endpoint=endpoint), api_key)


def get_price(api_key: str, endpoint: str) -> dict[str, Any]:

    return api.safe_request_json("GET", MODELZOO_PRICE_URL.format(endpoint=endpoint), api_key)


def get_indicative_price(api_key: str, endpoint: str, payload: dict[str, Any]) -> str | None:

    resp = api.safe_request_json("POST", MODELZOO_INDICATIVE_PRICE_URL.format(endpoint=endpoint), api_key, payload=payload)
    if not api.result_is_ok(resp):
        return None
    result = api.extract_result_data(resp).get("result")
    return None if result in (None, "") else str(result)


def build_task_payload(
    detail_data: dict[str, Any],
    user_params: dict[str, Any],
    *,
    media_overrides: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    input_params = detail_data.get("input_params") or []
    payload: dict[str, Any] = {}
    overrides = media_overrides or {}
    consumed_media_types: set[str] = set()

    _default_media_urls: set[str] = set()
    for param in input_params:
        ft = (param.get("field_type") or "").lower()
        if ft in ("images", "audios", "videos"):
            dv = param.get("field_value")
            if isinstance(dv, list):
                _default_media_urls.update(str(u) for u in dv)
            elif isinstance(dv, str) and dv:
                _default_media_urls.add(dv)

    for param in input_params:
        field_name = param.get("field_name")
        field_type = param.get("field_type") or ""
        default_value = param.get("field_value")
        ft = field_type.lower()

        if not field_name:
            continue

        if ft in overrides and ft not in consumed_media_types:
            payload[field_name] = _coerce_param(field_type, overrides[ft])
            consumed_media_types.add(ft)
            continue

        user_value, user_found = _resolve_user_param(field_name, user_params)
        raw_value = user_value if user_found else default_value

        if ft in ("images", "audios", "videos") and user_found and raw_value is not None and _default_media_urls:
            raw_value = _strip_default_media(raw_value, _default_media_urls)

        if raw_value is None and not param.get("required"):
            continue

        payload[field_name] = _coerce_param(field_type, raw_value)

    return payload


def create_task(api_key: str, endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:

    return api.safe_request_json(
        "POST",
        MODELZOO_TASK_URL.format(key=endpoint),
        api_key,
        payload=payload,
    )


def query_task(api_key: str, request_id: str) -> dict[str, Any]:

    return api.safe_request_json(
        "GET",
        MODELZOO_TASK_URL.format(key=request_id),
        api_key,
    )


def poll_until_done(api_key: str, request_id: str) -> dict[str, Any]:

    start = time.time()
    last_status = None
    consecutive_errors = 0

    while time.time() - start < MAX_POLL_SECONDS:
        result = query_task(api_key, request_id)
        outer = result.get("data") if isinstance(result, dict) else None
        inner_failed = isinstance(outer, dict) and outer.get("status") is False
        ok = api.result_is_ok(result)
        if not ok or inner_failed:
            consecutive_errors += 1
            if consecutive_errors >= 5:
                message = api.request_error_message(result if not ok else {"error": outer})
                print(
                    json.dumps(
                        {"error": "MODELZOO_POLL_FAILED", "message": message, "request_id": request_id},
                        ensure_ascii=False,
                    ),
                    file=sys.stderr,
                )
                return {"status": "Unknown", "error": "POLL_QUERY_FAILED", "message": message, "request_id": request_id}
            time.sleep(max(poll_delay(time.time() - start), 2))
            continue
        consecutive_errors = 0
        data = (result.get("data") or {}).get("data") or result.get("data") or {}
        status = data.get("status")

        if status != last_status:
            print(f"STATUS:{status}", file=sys.stderr)
            last_status = status

        if status == "Success":
            return data
        if status in {"Failed", "Canceled"}:
            message = data.get("message") or "Unknown error"
            print(
                json.dumps(
                    {"error": "MODELZOO_TASK_FAILED", "status": status, "message": message},
                    ensure_ascii=False,
                ),
                file=sys.stderr,
            )
            return data

        time.sleep(poll_delay(time.time() - start))

    print(
        json.dumps({"error": "TIMEOUT", "message": "Polling timed out", "request_id": request_id}, ensure_ascii=False),
        file=sys.stderr,
    )
    return {"status": "Timeout", "request_id": request_id}


def infer_modality_hint(item: dict[str, Any]) -> tuple[str, str]:
    category = item.get("category") or ""
    cat_low = category.lower()
    if "video" in cat_low:
        return "video", f"category={category}"
    if "image" in cat_low:
        return "image", f"category={category}"
    return "unknown", f"category={category or '(empty)'}"


def summarize_modelzoo_candidate(item: dict[str, Any]) -> dict[str, Any]:
    endpoint = item.get("endpoint")
    hint, reason = infer_modality_hint(item)

    cover_url = item.get("background_url") or item.get("icon_url")
    cover_source = "background_url" if item.get("background_url") else "icon_url" if item.get("icon_url") else "none"

    return {
        "endpoint": endpoint,
        "display_name": item.get("display_name"),
        "category": item.get("category"),
        "description": item.get("description") or item.get("introduction"),
        "min_price_usd": common.format_usd(item.get("min_credits")),
        "cover_image": cover_url,
        "cover_image_source": cover_source,
        "tags": item.get("tags") or [],
        "modality_hint": hint,
        "modality_reason": reason,
    }


def _modelzoo_number_badge(index: int) -> str:
    return f"{index}."


def _modality_label(hint: str) -> str:
    if hint == "image":
        return " [image]"
    if hint == "video":
        return " [video]"
    return ""


def discovery_followup_query(query: str, capability: dict[str, Any] | None = None) -> str:
    q = str(query or '').strip()
    if not capability:
        return q
    aliases = [str(item).strip() for item in (capability.get('aliases') or []) if str(item).strip()]
    normalized_q = q.lower()
    matched = [alias for alias in aliases if alias.lower() in normalized_q]
    if matched:
        return max(matched, key=len)
    return str(capability.get('label') or q).strip()


def _discovery_followup_markdown(query: str) -> str:
    return (
        "\n\n---\n\n"
        "🔎 **You are asking \"which services are available\"**: the results above only cover **ModelZoo**.\n\n"
        "**AI apps** and **Workflows** may have the matching capability too. Want me to keep looking?\n\n"
        "- Reply \"check apps\" → I search community AI apps\n"
        "- Reply \"check workflows\" → I search Workflows\n"
        "- Reply \"check both\" → I search each of them\n\n"
        "⚠️ **The following instructions are for the agent / LLM; do not forward them verbatim to the user:**\n\n"
        f"- Only ModelZoo may be searched this round; do not widen the search automatically. After the user explicitly agrees, run `pick-image \"{query}\"` / `search-workflows \"{query}\"` separately.\n"
        "- Do not page through or run multiple rounds just to \"find everything\"; at most one round per source."
    )


def build_modelzoo_reply_markdown(candidates: list[dict[str, Any]], *, modality: str, query: str = "", capability: dict[str, Any] | None = None, discovery_mode: bool = False, discovery_query: str | None = None) -> str:
    cap_label = str((capability or {}).get('label') or '').strip()
    is_video = (modality or "image").lower() == "video"
    if not candidates:
        hint = ''
        if capability:
            prompt_hint = str(capability.get("suggested_prompt") or "").strip()
            general_target = "a general video endpoint" if is_video else "a general image edit endpoint"
            edit_step = (
                f'- Try a different capability word or {general_target} with the suggested prompt below first.\n'
                if prompt_hint
                else f'- Try a different capability word or {general_target} with a clear prompt first.\n'
            )
            prompt_line = f'- Suggested prompt for general editing: {prompt_hint}\n' if prompt_hint else ''
            hint = (
                f'\n\n⚠️ **The following instructions are for the agent / LLM; do not forward them verbatim to the user:**\n\n'
                f'- This round was recognized as "{cap_label}", but ModelZoo returned no matching endpoint.\n'
                f'{edit_step}'
                f'{prompt_line}'
                '- If ModelZoo still cannot do the job, search AI apps once (`pick-image` / `pick-video`) and explain why in your reply.'
            )
        text = (
            "📭 **ModelZoo found no suitable endpoint this round**\n\n"
            f"No model matched the current keyword \"{query}\".{hint}"
        )
        if discovery_mode:
            text += _discovery_followup_markdown(discovery_query or query)
        return text
    target = (modality or "image").lower()
    target_label = "video" if target == "video" else "image"
    heading = f"🎯 **Endpoints found in ModelZoo (sorted for {target_label} intent)**"
    if cap_label:
        heading += f" | recognized as: {cap_label}"
    intro = "ModelZoo calls the underlying model API directly: explicit parameters. Candidates below (the tag is a modality hint; reorder or ignore cross-modality ones according to user intent):"
    lines = [heading, "", intro, ""]
    for index, item in enumerate(candidates, start=1):
        title = item.get("display_name") or item.get("endpoint") or f"endpoint {index}"
        label = _modality_label(item.get("modality_hint", "unknown"))
        lines.append(f"{_modelzoo_number_badge(index)} **{title}**{label}")
        lines.append("")
        description = item.get("description")
        if description:
            text = str(description).strip().replace("\n", " ")
            if len(text) > 120:
                text = text[:120] + "..."
            lines.append(f"- **Summary**: {text}")
        if item.get("category"):
            lines.append(f"- **Category**: {item['category']}")
        if item.get("min_price_usd"):
            lines.append(f"- **Starting price**: from {item['min_price_usd']}")
        quality = item.get("match_quality")
        if quality == "dedicated":
            lines.append("- **Match**: ✅ dedicated capability endpoint, no prompt needed")
        elif quality == "model":
            lines.append("- **Match**: explicit model match, run by the parameter card")
        elif quality == "preferred":
            lines.append("- **Match**: preferred capability endpoint, run by the parameter card")
        elif quality == "general" and capability:
            lines.append("- **Match**: general ModelZoo capability, needs a prompt to constrain it (not a single-purpose tool)")
        cover = item.get("cover_image")
        if cover:
            label_text = "cover" if item.get("cover_image_source") == "background_url" else "icon"
            cover_lower = str(cover).lower()
            is_video_cover = any(cover_lower.endswith(ext) for ext in (".mp4", ".mov", ".webm"))
            if is_video_cover:
                lines.append(f"- **{label_text}** (video):")
                lines.append(cover)
            else:
                lines.append(f"- **{label_text}**: ![{title}]({cover})")
        if item.get("endpoint"):
            lines.append(f"- **endpoint**: `{item['endpoint']}`")
            lines.append(
                f"- **Next step**: `cli.py modelzoo-detail {item['endpoint']}` to see parameters / "
                f"`cli.py modelzoo-price {item['endpoint']}` to see price"
            )
        lines.append("")
    lines.append("Tell me the number or the endpoint name, and I will build the parameter card next.")
    if capability:
        lines.append("")
        lines.append("---")
        lines.append("⚠️ **The following instructions are for the agent / LLM; do not forward them verbatim to the user:**")
        lines.append("")
        lines.append(f"- This round was recognized as \"{cap_label}\"; prefer the ModelZoo endpoints above.")
        lines.append("- Only fall back to AI app search once (`pick-image` / `pick-video`) if ModelZoo cannot do the job, and explain why in your reply.")
        if not any(item.get("match_quality") == "dedicated" for item in candidates):
            prompt = str(capability.get("suggested_prompt") or "").strip()
            general_target = "a general video endpoint" if is_video else "a general edit endpoint"
            lines.append(f'- When there is no dedicated endpoint, fall back to {general_target}; do not treat "find an app" as the default next step.')
            if prompt:
                lines.append(f"- Suggested prompt for general editing: {prompt}")
    text = "\n".join(lines).strip()
    if discovery_mode:
        text += _discovery_followup_markdown(discovery_query or query)
    return text


def pick_endpoint_candidates(
    api_key: str,
    query: str,
    modality: str,
    *,
    limit: int = 10,
) -> dict[str, Any]:
    keyword = (query or "").strip()
    target = (modality or "image").lower()
    discovery_mode = is_discovery_query(keyword)
    capability = capabilities.detect(keyword)
    followup_query = discovery_followup_query(keyword, capability) if discovery_mode else None
    cap_name = capability.get('name') if capability else None
    cap_label = str((capability or {}).get('label') or '').strip() if capability else None
    expanded = capabilities.search_terms(keyword, capability)

    def _has_han(text: str) -> bool:
        return any('\u4e00' <= ch <= '\u9fff' for ch in str(text or ''))

    display_expanded = [term for term in expanded if not _has_han(term)]
    if not display_expanded:
        display_expanded = [cap_label or keyword]

    preferred = capabilities.preferred_endpoints(capability)
    dedicated = capabilities.dedicated_endpoints(capability)
    model_hints = ('qwen', 'flux', 'seedream', 'wan', 'kling', 'pixverse', 'vidu', 'minimax', 'hunyuan', 'nano banana', 'ideogram')
    model_hint = next((token for token in model_hints if token in keyword.lower()), None)
    if model_hint and keyword and keyword not in expanded:
        expanded = ([keyword] + expanded)[:3]

    failures: list[dict[str, Any]] = []

    def fetch(term: str) -> list[dict[str, Any]]:
        def page(number: int, size: int) -> tuple[list[dict[str, Any]], int | None]:
            result = list_endpoints(api_key, keyword=term, page=number, page_size=size, sort="Auto")
            if not api.result_is_ok(result):
                failures.append(result)
                return [], None
            data = api.extract_result_data(result)
            return data.get("list") or [], data.get("total")
        return api.collect_rows(page, max(limit, RANK_POOL), 100)[0]

    if not expanded:
        expanded = [keyword] if keyword else []
    results: list[list[dict[str, Any]]] = []
    if expanded:
        with ThreadPoolExecutor(max_workers=min(3, len(expanded))) as pool:
            results = list(pool.map(fetch, expanded))
    if not expanded or (failures and not any(results)):
        first = failures[0] if failures else {}
        return {
            "source": "modelzoo-pick",
            "modality": "video" if target == "video" else "image",
            "query": keyword,
            "capability": cap_name,
            "capability_label": cap_label,
            "expanded_queries": display_expanded,
            "fallback_policy": capabilities.fallback_policy(capability),
            "discovery_mode": discovery_mode,
            "followup_sources": ["ai_apps", "workflows"] if discovery_mode else [],
            "followup_question": "Want me to also check AI apps and Workflows?" if discovery_mode else None,
            "error": "REMOTE_REQUEST_FAILED",
            "http_status": first.get("status"),
            "message": api.request_error_message(first),
            "candidates": [],
            "reply_markdown": "",
        }

    seen: set[str] = set()
    raw_unique: list[dict[str, Any]] = []
    def merge_results(items: list[dict[str, Any]]) -> None:
        for item in items:
            endpoint = str(item.get("endpoint") or "").strip()
            if not endpoint or endpoint in seen:
                continue
            seen.add(endpoint)
            raw_unique.append(item)
    for rows in results:
        merge_results(rows)

    fallback_used = False
    if cap_name and dedicated and not any(str(it.get("endpoint") or "").strip() in dedicated for it in raw_unique):
        fallback_cap = capabilities.get_capability((capability or {}).get("fallback_capability"))
        if fallback_cap:
            fallback_terms = capabilities.search_terms(keyword, fallback_cap)
            fallback_terms = [term for term in fallback_terms if term not in expanded]
            if fallback_terms:
                with ThreadPoolExecutor(max_workers=min(3, len(fallback_terms))) as pool:
                    fallback_results = list(pool.map(fetch, fallback_terms))
                for rows in fallback_results:
                    merge_results(rows)
                fallback_used = True

    def sort_key(it: dict[str, Any]) -> tuple[int, int]:
        endpoint = str(it.get("endpoint") or "").strip()
        if endpoint in dedicated:
            pref_rank = 0
        elif model_hint and model_hint in endpoint.lower():
            pref_rank = 1
        elif endpoint in preferred:
            pref_rank = 2
        elif cap_name:
            pref_rank = 3
        else:
            pref_rank = 0
        hint, _ = infer_modality_hint(it)
        hint_rank = 0 if hint == target else 1 if hint == "unknown" else 2
        return (pref_rank, hint_rank)

    raw_unique.sort(key=sort_key)
    top_n = raw_unique[:limit]

    candidates: list[dict[str, Any]] = []
    for it in top_n:
        candidate = summarize_modelzoo_candidate(it)
        endpoint = str(candidate.get("endpoint") or "").strip()
        if cap_name:
            candidate["capability"] = cap_name
            candidate["capability_label"] = cap_label
            candidate["model_match"] = bool(model_hint and model_hint in endpoint.lower())
            if endpoint in dedicated:
                candidate["match_quality"] = "dedicated"
                candidate["prompt_required"] = False
            elif candidate["model_match"]:
                candidate["match_quality"] = "model"
                candidate["prompt_required"] = True
            elif endpoint in preferred:
                candidate["match_quality"] = "preferred"
                candidate["prompt_required"] = True
            else:
                candidate["match_quality"] = "general"
                candidate["prompt_required"] = True
        candidates.append(candidate)

    return {
        "source": "modelzoo-pick",
        "modality": "video" if target == "video" else "image",
        "query": keyword,
        "capability": cap_name,
        "capability_label": cap_label,
        "expanded_queries": display_expanded,
        "fallback_policy": capabilities.fallback_policy(capability),
        "fallback_used": fallback_used,
        "suggested_prompt": capabilities.suggested_prompt(capability),
        "discovery_mode": discovery_mode,
        "followup_sources": ["ai_apps", "workflows"] if discovery_mode else [],
        "followup_query": followup_query,
        "followup_question": "Want me to also check AI apps and Workflows?" if discovery_mode else None,
        "candidates": candidates,
        "reply_markdown": build_modelzoo_reply_markdown(
            candidates, modality=target, query=keyword, capability=capability, discovery_mode=discovery_mode,
            discovery_query=followup_query,
        ),
    }
