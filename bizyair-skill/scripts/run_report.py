from __future__ import annotations

import json
import os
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
        if unit in ("M Tokens", "1000 chars"):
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
            parts = [c if not name or name in str(c) else f"{name} {c}" for name, c in zip(columns, cells)]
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
    usd = _usd(estimate_credits) if estimate_credits else None
    if usd is not None:
        return {"basis": "estimate", "usd": usd, "usage_based": usage_based(price_data, payload or {})}
    tables = _tiers(price_data, min_credits)
    return {"basis": "price_table", "tables": tables} if tables else {"basis": "unknown"}


def result_facts(*, status, model: str, id: str, request_id, millis=None, message=None, error_code=None,
                 before=None, after=None, batch_child: bool = False, next=None) -> dict:
    facts: dict = {"status": status, "model": model, "id": id}
    if isinstance(millis, (int, float)):
        facts["seconds"] = round(millis / 1000, 1)
    if status != "Success":
        if message is not None:
            facts["message"] = message
        if error_code is not None:
            facts["error_code"] = error_code
    facts["request_id"] = request_id
    notes: list[str] = []
    if batch_child:
        notes.append("batch_task_cost_in_batch_total")
    else:
        if status == "Timeout":
            notes.append("timeout_may_still_charge")
            if next:
                facts["next"] = next
        elif before is None or after is None:
            notes.append("balance_unreadable")
        elif before == after and status == "Success":
            notes.append("balance_unchanged")
        elif before - after >= 0:
            facts["charged_usd"] = _usd(before - after)
        else:
            notes.append("balance_rose_during_run")
        if before is not None:
            facts["balance_before_usd"] = _usd(before)
        if after is not None:
            facts["balance_usd"] = _usd(after)
            if after < 0:
                notes.append("overdrawn")
    if notes:
        facts["notes"] = notes
    return facts


def batch_facts(*, tasks: int, succeeded: int, before=None, after=None) -> dict:
    facts: dict = {"status": "BatchDone", "tasks": tasks, "succeeded": succeeded}
    notes: list[str] = []
    if before is None or after is None:
        notes.append("balance_unreadable")
    elif before == after and succeeded:
        notes.append("balance_unchanged")
    elif before >= after:
        facts["charged_usd"] = _usd(before - after)
    else:
        notes.append("balance_rose_during_run")
    if after is not None:
        facts["balance_usd"] = _usd(after)
        if after < 0:
            notes.append("overdrawn")
    facts["notes"] = notes + ["other_tasks_may_overlap"]
    return facts
