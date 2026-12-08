"""One before/after template for every BizyAir generation path."""
from __future__ import annotations

import os

import common
import dispatch_common

NO_ESTIMATE_LINE = "- **Estimated cost**: not available before the run; the actual charge is shown after it"


def balance(api_key: str):
    import app
    import api
    resp = app._wallet_request(api_key)
    return app._wallet_total(api.extract_result_data(resp)) if api.result_is_ok(resp) else None


def in_batch_child() -> bool:
    return os.environ.get(dispatch_common.RUNTIME_STATE_DISABLED_ENV) == "1"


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


def estimate_line(credits: str | None, usage_based: bool) -> str | None:
    usd = common.format_usd(credits) if credits else None
    if not usd:
        return None
    note = "; the final charge depends on usage" if usage_based else ""
    return f"- **Estimated cost**: {usd} (BizyAir estimate{note})"


def seconds_text(millis) -> str:
    return f"{millis / 1000:.1f}" if isinstance(millis, (int, float)) else "?"


def headline(status, name: str, seconds: str, message, error_code, request_id, status_command: str = "modelzoo-status") -> str:
    if status == "Success":
        return f"✅ Done: {name}, {seconds} s on BizyAir"
    if status == "Timeout":
        return f"⏳ Still running: {name}. Stopped waiting; check it with `cli.py {status_command} {request_id}`. It may still be charged when it finishes."
    code = f" (code {error_code})" if error_code is not None else ""
    return f"❌ Failed: {name} after {seconds} s on BizyAir: {message or ''}{code}"


def cost_lines(before, after, status) -> list[str]:
    usd = common.format_usd
    if status == "Timeout":
        before = None
    if before is None or after is None:
        if after is not None:
            return [f"- Balance: {usd(after)}"]
        return ["- Cost unknown: could not read the balance"]
    span = f"(balance {usd(before)} → {usd(after)})"
    delta = before - after
    if status == "Success":
        return [f"- Cost: {usd(delta)} {span}"] if delta >= 0 else [f"- Cost unknown: the balance rose during the run {span}"]
    return [f"- Not charged {span}"] if delta == 0 else [f"- Balance changed by {usd(delta)} {span}"]
