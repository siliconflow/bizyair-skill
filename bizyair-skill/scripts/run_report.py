from __future__ import annotations

from collections import Counter
import json
import os
from pathlib import Path
import re

import common

BATCH_CHILD_ENV = "BIZYAIR_BATCH_CHILD"


def gpu_rates(api_key: str) -> dict[str, float] | None:
    import api
    resp = api.safe_request_json("GET", common.GPU_PRICING_URL, api_key)
    data = api.extract_result_data(resp) if api.result_is_ok(resp) else None
    rates = {k: v for k, v in (data or {}).items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
    return rates or None


def gpu_name(key: str) -> str | None:
    m = re.fullmatch(r"NVIDIA_(?:GeForce_)?(.+)\.(\d+)", key)
    if not m:
        return None
    return m[1].replace("_", " ") + (f" ×{m[2]}" if m[2] != "1" else "")


def balance(api_key: str):
    import app
    import api
    resp = app._wallet_request(api_key)
    return app._wallet_total(api.extract_result_data(resp)) if api.result_is_ok(resp) else None


def in_batch_child() -> bool:
    return os.environ.get(BATCH_CHILD_ENV) == "1"


def usage_based(price_data: dict, payload: dict) -> bool:
    for table in price_data.get("price_tables") or []:
        unit = table.get("unit_name")
        if unit in ("M Tokens", "1000 chars", "MP"):
            return True
        if unit == "second" and (table.get("pricing_name") != "Output" or "duration" not in payload):
            return True
        if any("bizyair_pixels" in str(c.get("variable_name")) for c in table.get("columns") or []):
            return True
    return False


def _usd(credits) -> float | None:
    amount = common.credits_to_usd(credits)
    return None if amount is None else round(float(amount), 3)


def _line(tag: str, facts: dict) -> str:
    return f"{tag}: {json.dumps(facts, ensure_ascii=False, separators=(',', ':'))}"


def price_line(facts: dict) -> str:
    return _line("PRICE", facts)


def result_line(facts: dict) -> str:
    return _line("RESULT", facts)


def _tiers(price_data: dict, min_credits=None) -> list[dict]:
    floor = _usd(min_credits)
    tables = []
    for table in price_data.get("price_tables") or []:
        columns = [str(c.get("variable_name") or c.get("field_label") or "") for c in table.get("columns") or []]
        rows = table.get("cells_v2") or []
        tiers = []
        for index, value in enumerate(table.get("pricing_values") or []):
            usd = _usd(value)
            if usd is None:
                continue
            usd = usd if floor is None else max(usd, floor)
            cells = rows[index] if index < len(rows) else []
            cells = cells if isinstance(cells, list) else [cells]
            parts = [
                str(c).strip() if not name or name in str(c) else f"{name} {str(c).strip()}"
                for name, c in zip(columns, cells)
                if str(c or "").strip()
            ]
            tiers.append({"when": " and ".join(parts), "usd": usd} if parts else {"usd": usd})
        if tiers:
            tables.append({"name": table.get("pricing_name"), "unit": table.get("unit_name"), "tiers": tiers})
    return tables


def price_facts(*, estimate_credits: str | None = None, price_data: dict | None = None, payload: dict | None = None,
                app: bool = False, rates: dict[str, float] | None = None, min_credits=None) -> dict:
    if app:
        singles = {gpu_name(k): v for k, v in (rates or {}).items() if k.startswith("NVIDIA_") and k.endswith(".1") and gpu_name(k)}
        if not singles:
            return {"basis": "runtime"}
        return {"basis": "runtime", "gpu_usd_per_hour": singles, "gpu_usd_per_minute": {k: round(v / 60, 3) for k, v in singles.items()}}
    price_data = price_data or {}
    tables = _tiers(price_data, min_credits)
    usd = _usd(estimate_credits) if estimate_credits else None
    if usd is not None:
        is_usage = usage_based(price_data, payload or {})
        facts: dict = {"basis": "estimate", "usd": usd, "usage_based": is_usage}
        if is_usage and tables:
            mp_rates = [tier["usd"] for table in tables if table.get("unit") == "MP" for tier in table.get("tiers") or [] if tier.get("usd")]
            if mp_rates and usd < min(mp_rates):
                facts["usd"] = min(mp_rates)
            facts["tables"] = tables
        return facts
    return {"basis": "price_table", "tables": tables} if tables else {"basis": "unknown"}


BALANCE_NOTE = "balance_change_usd = balance after minus before; it includes other charges in the same window and leaves out ones posted later; this run's price is quoted_usd (or PRICE)"


def balance_snapshot(after) -> tuple[dict, list[str]]:
    facts: dict = {}
    notes: list[str] = []
    if after is None:
        notes.append("balance_unreadable")
    else:
        facts["balance_usd"] = _usd(after)
        if after < 0:
            notes.append("overdrawn")
    return facts, notes


def balance_window(before, after) -> tuple[dict, list[str]]:
    facts, notes = balance_snapshot(after)
    if before is None or after is None:
        if "balance_unreadable" not in notes:
            notes.append("balance_unreadable")
    else:
        facts["balance_change_usd"] = _usd(after - before)
    if before is not None:
        facts["balance_before_usd"] = _usd(before)
    facts["balance_note"] = BALANCE_NOTE
    return facts, notes


def result_facts(*, status, model: str, id: str, request_id, millis=None, message=None, error_code=None,
                 before=None, after=None, quoted_credits=None, batch_child: bool = False, next=None) -> dict:
    facts: dict = {"status": status, "model": model, "id": id}
    if isinstance(millis, (int, float)):
        facts["seconds"] = round(millis / 1000, 1)
    if status != "Success":
        if message is not None:
            facts["message"] = message
        if error_code is not None:
            facts["error_code"] = error_code
    facts["request_id"] = request_id
    quoted = _usd(quoted_credits) if quoted_credits else None
    if status == "Success" and quoted is not None:
        facts["quoted_usd"] = quoted
    notes: list[str] = []
    if batch_child:
        notes.append("batch_task_cost_in_batch_total")
    elif status == "Success":
        window, window_notes = balance_window(before, after)
        facts.update(window)
        notes += window_notes
    else:
        if status in ("Timeout", "Unknown"):
            notes.append("timeout_may_still_charge" if status == "Timeout" else "status_unknown_may_still_charge")
            if next:
                facts["next"] = next
        snap, snap_notes = balance_snapshot(after)
        facts.update(snap)
        notes += snap_notes
    if notes:
        facts["notes"] = notes
    return facts


def batch_facts(*, tasks: int, succeeded: int, before=None, after=None) -> dict:
    window, notes = balance_window(before, after) if succeeded > 0 else balance_snapshot(after)
    facts: dict = {"status": "BatchDone", "tasks": tasks, "succeeded": succeeded, **window}
    if notes:
        facts["notes"] = notes
    return facts


def _short(value, limit: int = 300) -> str:
    if isinstance(value, list):
        text = ", ".join(str(item) for item in value)
    else:
        text = str(value)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _format_signed_usd(value: float) -> str:
    sign = "-" if value < 0 else "+" if value > 0 else ""
    return f"{sign}${abs(value):.3f}"


def _clean_media_item(item, local_names: dict[str, str] | None = None) -> str:
    text = str(item or "").strip()
    if not text:
        return ""
    if text.startswith("<local file: ") and text.endswith(">"):
        return Path(text[13:-1]).name
    if local_names and text in local_names:
        return local_names[text]
    if text.startswith("data:"):
        return "(inline media)"
    return text


def modelzoo_summary_fields(detail_data: dict, payload: dict, display_payload: dict | None = None) -> tuple[str | None, list[tuple[str, object]], list[str]]:
    display = display_payload or payload
    fields = sorted(detail_data.get("input_params") or [], key=lambda f: f.get("sort") or 0)
    by_name = {str(f["field_name"]): f for f in fields if f.get("field_name")}
    order = [str(f["field_name"]) for f in fields if f.get("field_name") in payload]
    order.extend(k for k in payload if k not in by_name)

    prompt: str | None = None
    params: list[tuple[str, object]] = []
    inputs: list[str] = []
    for name in order:
        value = payload[name]
        if value in (None, "", []):
            continue
        ft = str((by_name.get(name) or {}).get("field_type") or "").lower()
        if ft in ("images", "audios", "videos"):
            raw = display.get(name, value)
            items = raw if isinstance(raw, list) else [raw]
            inputs.extend(cleaned for cleaned in (_clean_media_item(i) for i in items) if cleaned)
        elif prompt is None and (name == "prompt" or ft == "customtext"):
            prompt = str(value)
        else:
            params.append((name, value))
    return prompt, params, inputs


def app_summary_fields(nodes: list[dict], input_values: dict, local_names: dict[str, str] | None = None) -> tuple[str | None, list[tuple[str, object]], list[str]]:
    import contract

    by_key = {str(n["variable_name"]): n for n in nodes if n.get("variable_name")}

    def base_label(node: dict, fallback: str) -> str:
        return str(node.get("field_label") or node.get("field_name") or fallback)

    label_counts = Counter(base_label(by_key[k], k) for k in input_values if k in by_key)
    text_keys = [k for k in input_values if k in by_key and contract.is_text_input_field(by_key[k].get("field_type"))]

    prompt: str | None = None
    params: list[tuple[str, object]] = []
    inputs: list[str] = []
    for key, value in input_values.items():
        if value in (None, "", []):
            continue
        node = by_key.get(key) or {}
        if contract.classify_remote_media_slot(node):
            items = value if isinstance(value, list) else [value]
            inputs.extend(cleaned for cleaned in (_clean_media_item(i, local_names) for i in items) if cleaned)
            continue
        is_prompt_key = key in text_keys and (
            len(text_keys) == 1
            or str(node.get("field_name") or "").lower() == "prompt"
            or str(node.get("field_label") or "").lower() == "prompt"
        )
        if prompt is None and is_prompt_key:
            prompt = str(value)
            continue
        label = base_label(node, key)
        if label_counts[label] > 1 and node.get("node_name"):
            label = f"{node['node_name']} · {label}"
        params.append((label, value))
    return prompt, params, inputs


def summary_card(
    *,
    facts: dict,
    prompt: str | None = None,
    params: list[tuple[str, object]] | None = None,
    inputs: list[str] | None = None,
    saved_files: list[str] | None = None,
    output_urls: list[str] | None = None,
) -> str:
    title = facts.get("model") or facts.get("id") or "Run"
    lines = [f"**Run summary · {title}**"]
    if facts.get("id"):
        lines.append(f"- Model: `{facts['id']}`")
    if prompt:
        lines.append(f"- Prompt: `{_short(prompt, 500)}`")
    if params:
        pairs = " · ".join(f"`{k}={_short(v, 120)}`" for k, v in params)
        lines.append(f"- Parameters: {pairs}")
    if inputs:
        lines.append(f"- Inputs: {', '.join(f'`{item}`' for item in inputs)}")

    cost_bits: list[str] = []
    if facts.get("seconds") is not None:
        cost_bits.append(f"{facts['seconds']}s")
    quoted = facts.get("quoted_usd")
    change = facts.get("balance_change_usd")
    bal_raw = facts.get("balance_usd")
    bal = _format_signed_usd(bal_raw).lstrip("+") if bal_raw is not None else None
    bal_suffix = f" (balance {bal})" if bal is not None else ""

    if quoted is not None and change is not None:
        if abs(change + quoted) < 1e-6:
            cost_bits.append(f"${quoted:.3f}{bal_suffix}")
        else:
            cost_bits.append(f"quoted ${quoted:.3f} · wallet change {_format_signed_usd(change)}{bal_suffix}")
    elif quoted is not None:
        cost_bits.append(f"quoted ${quoted:.3f}{bal_suffix}")
    elif change is not None:
        cost_bits.append(f"wallet change {_format_signed_usd(change)}{bal_suffix}")
    elif bal is not None:
        cost_bits.append(f"balance {bal}")
    if cost_bits:
        lines.append(f"- Time & cost: {' · '.join(cost_bits)}")

    saved = [str(p) for p in (saved_files or []) if p]
    urls = [str(u) for u in (output_urls or []) if u]
    if saved:
        for index, path in enumerate(saved):
            url = urls[index] if index < len(urls) else ""
            suffix = f" ({url})" if url else ""
            lines.append(f"- Output: `{path}`{suffix}")
        for url in urls[len(saved):]:
            lines.append(f"- Output: {url}")
    else:
        for url in urls:
            lines.append(f"- Output: {url}")
    return "\n".join(lines)
