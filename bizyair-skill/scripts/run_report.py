"""One before/after template for every BizyAir generation path."""
from __future__ import annotations

import math
import os
import re
from decimal import Decimal

import common
import dispatch_common

NO_ESTIMATE_LINE = "- **Estimated cost**: not available before the run; the actual charge is shown after it"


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


def pricing_line(rates: dict[str, float] | None) -> str:
    singles = [f"{gpu_name(k)} ${v:.2f}/h" for k, v in (rates or {}).items() if k.startswith("NVIDIA_") and k.endswith(".1")]
    if not singles:
        return NO_ESTIMATE_LINE
    return f"- **Pricing**: billed by runtime: seconds × the GPU's hourly rate ÷ 3600, rounded up to $0.001 ({', '.join(singles)} per GPU). The exact charge is shown after the run."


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


def charge_text(credits, millis, rates) -> str:
    usd = common.format_usd
    if not isinstance(millis, (int, float)) or millis <= 0:
        return usd(credits)
    seconds = Decimal(str(millis)) / 1000
    matches = {k: v for k, v in (rates or {}).items()
               if math.ceil(seconds * Decimal(str(v)) / 3600 * 1000) == credits}
    names = {gpu_name(k) for k in matches} - {None}
    if len(set(matches.values())) == 1 and len(names) == 1:
        return f"{usd(credits)} = {seconds:.1f} s × ${next(iter(matches.values())):.2f}/h ({names.pop()}), rounded up"
    return f"{usd(credits)} for {seconds:.1f} s, about ${Decimal(credits) / 1000 / seconds * 3600:.2f}/h"


def cost_lines(before, after, status, millis=None, rates=None) -> list[str]:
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
        return [f"- Cost: {charge_text(delta, millis, rates)} {span}"] if delta >= 0 else [f"- Cost unknown: the balance rose during the run {span}"]
    return [f"- Not charged {span}"] if delta == 0 else [f"- Balance changed by {usd(delta)} {span}"]
