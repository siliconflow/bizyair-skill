from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path


APP_NAME = "bizyair"
SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent

HOME_ENV = "BIZYAIR_HOME"
STATE_DIR_ENV = "BIZYAIR_STATE_DIR"
OUTPUT_DIR_ENV = "BIZYAIR_OUTPUT_DIR"
DEFAULT_OUTPUT_DIRNAME = "bizyair-outputs"


def _expand_path(value: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(str(value)))).resolve()


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def _default_state_root() -> Path:
    xdg_state = os.environ.get("XDG_STATE_HOME", "").strip()
    if xdg_state:
        return (_expand_path(xdg_state) / APP_NAME).resolve()
    if sys.platform == "darwin":
        return (Path.home() / "Library" / "Application Support" / APP_NAME).resolve()
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA", "").strip() or os.environ.get("APPDATA", "").strip()
        if base:
            return (_expand_path(base) / APP_NAME).resolve()
    return (Path.home() / ".local" / "state" / APP_NAME).resolve()


def _temp_state_root() -> Path:
    suffix = f"-{os.getuid()}" if hasattr(os, "getuid") else ""
    return (Path(tempfile.gettempdir()) / f"{APP_NAME}{suffix}").resolve()


def display_path(path: str | Path) -> str:
    raw = str(path)
    home = str(Path.home())
    if raw == home:
        return "~"
    if raw.startswith(home + os.sep):
        return "~" + raw[len(home):]
    return raw


def preferred_config_path() -> Path:
    return (SKILL_ROOT / "config.json").resolve()


def resolve_config_path_for_read() -> Path:
    return preferred_config_path()


def resolve_api_key_path() -> Path:
    # Follow XDG / Windows APPDATA conventions so the key stays in a private user file outside the skill repo.
    xdg_config = os.environ.get("XDG_CONFIG_HOME", "").strip()
    if xdg_config:
        return (_expand_path(xdg_config) / APP_NAME / "api_key").resolve()
    if os.name == "nt":
        appdata = os.environ.get("APPDATA", "").strip()
        if appdata:
            return (_expand_path(appdata) / APP_NAME / "api_key").resolve()
    return (Path.home() / ".config" / APP_NAME / "api_key").resolve()


def read_api_key_file() -> str | None:
    path = resolve_api_key_path()
    try:
        if not path.is_file():
            return None
        # Use utf-8-sig to tolerate Windows Notepad BOM and skip blank or # comment lines.
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            value = line.strip()
            if value and not value.startswith("#"):
                return value
    except OSError:
        return None
    return None


def resolve_runtime_root() -> Path:
    state_override = os.environ.get(STATE_DIR_ENV, "").strip()
    if state_override:
        return _expand_path(state_override)

    home_override = os.environ.get(HOME_ENV, "").strip()
    if home_override:
        return _expand_path(home_override)

    try:
        return _default_state_root()
    except Exception:
        return _temp_state_root()


def resolve_batch_runs_dir() -> Path:
    return (resolve_runtime_root() / "batch_runs").resolve()


def resolve_quotes_dir() -> Path:
    return (resolve_runtime_root() / "quotes").resolve()


def resolve_output_root() -> Path:
    output_override = os.environ.get(OUTPUT_DIR_ENV, "").strip()
    if output_override:
        return _expand_path(output_override)

    home_override = os.environ.get(HOME_ENV, "").strip()
    if home_override:
        return (_expand_path(home_override) / "outputs").resolve()

    try:
        invocation_cwd = Path.cwd().resolve()
    except OSError:
        invocation_cwd = SKILL_ROOT
    if _is_relative_to(invocation_cwd, SKILL_ROOT):
        return (resolve_runtime_root() / "outputs").resolve()
    return (invocation_cwd / DEFAULT_OUTPUT_DIRNAME).resolve()


def resolve_batch_outputs_dir() -> Path:
    return (resolve_output_root() / "batch_runs").resolve()


def protected_output_roots() -> list[Path]:
    roots = [SKILL_ROOT]
    for resolver in (resolve_batch_runs_dir, resolve_quotes_dir):
        try:
            roots.append(resolver())
        except Exception:
            pass
    return [root.resolve() for root in roots]


def is_protected_output_path(path: str | Path) -> bool:
    resolved = _expand_path(str(path))
    return any(_is_relative_to(resolved, root) for root in protected_output_roots())


def load_config_json() -> dict:
    config_path = resolve_config_path_for_read()
    try:
        if config_path.exists():
            parsed = json_load(config_path)
            if isinstance(parsed, dict):
                return parsed
    except Exception:
        pass
    return {}


def json_load(path: Path) -> object:
    import json

    return json.loads(path.read_text(encoding="utf-8"))
