from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from common import normalized_text

SKILL_ROOT = Path(__file__).resolve().parent.parent
CAPABILITIES_PATH = SKILL_ROOT / 'config' / 'capabilities.json'
_CACHE: dict[str, Any] | None = None


def load_capabilities() -> dict[str, Any]:
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    try:
        parsed = json.loads(CAPABILITIES_PATH.read_text(encoding='utf-8'))
    except Exception:
        parsed = {}
    caps = parsed.get('capabilities') if isinstance(parsed, dict) else {}
    _CACHE = caps if isinstance(caps, dict) else {}
    return _CACHE


def detect(query: str | None) -> dict[str, Any] | None:
    q = normalized_text(query)
    if not q:
        return None
    best_len = 0
    best: tuple[str, dict[str, Any]] | None = None
    for name, cap in load_capabilities().items():
        if not isinstance(cap, dict):
            continue
        for alias in cap.get('aliases') or []:
            a = normalized_text(alias)
            if not a or a not in q:
                continue
            if len(a) > best_len:
                best_len = len(a)
                best = (name, cap)
    if not best:
        return None
    name, cap = best
    return {'name': name, **cap}


def get_capability(name: str | None) -> dict[str, Any] | None:
    if not name:
        return None
    cap = load_capabilities().get(name)
    if not isinstance(cap, dict):
        return None
    return {'name': name, **cap}


def search_terms(query: str | None, capability: dict[str, Any] | None) -> list[str]:
    terms: list[str] = []
    if capability:
        for term in capability.get('search_terms') or []:
            term = str(term).strip()
            if term and term not in terms:
                terms.append(term)
    if not terms:
        q = str(query or '').strip()
        if q:
            terms.append(q)
    return terms[:3]


def preferred_endpoints(capability: dict[str, Any] | None) -> set[str]:
    if not capability:
        return set()
    return {str(x).strip() for x in (capability.get('preferred_endpoints') or []) if str(x).strip()}


def dedicated_endpoints(capability: dict[str, Any] | None) -> set[str]:
    if not capability:
        return set()
    return {str(x).strip() for x in (capability.get('dedicated_endpoints') or []) if str(x).strip()}


def suggested_prompt(capability: dict[str, Any] | None) -> str | None:
    if not capability:
        return None
    prompt = capability.get('suggested_prompt')
    return str(prompt) if prompt else None


def fallback_policy(capability: dict[str, Any] | None) -> str | None:
    if not capability:
        return None
    if capability.get('fallback_policy'):
        return str(capability['fallback_policy'])
    if capability.get('do_not_search_apps'):
        return 'prefer_modelzoo_then_apps'
    return None
