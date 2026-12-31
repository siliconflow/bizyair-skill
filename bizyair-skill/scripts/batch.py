from __future__ import annotations
import argparse, json, os, secrets, shlex, subprocess, sys, time, traceback
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from paths import (
    is_protected_output_path,
    resolve_batch_outputs_dir,
    resolve_batch_runs_dir,
)
from typing import Any, Iterator

try:
    import fcntl
except ImportError:
    fcntl = None

import api
import app
import common
import dispatch_common
import modelzoo
import quotes
import remote
import run_report
from target import parse_target
from dispatch_common import (
    CONFIGURED_MAX_BATCH_CONCURRENCY_FALLBACK,
    CONFIGURED_MAX_BATCH_TASKS_FALLBACK, ROUTE_TABLE,
    SCENE_NUMBER_MAP, SYSTEM_MAX_BATCH_CONCURRENCY, SYSTEM_MAX_BATCH_TASKS,
)

CLI_SCRIPT = dispatch_common.SCRIPT_DIR / 'cli.py'

SEARCH_FLOW_SLUGS = {
    'remote-search-flow', 'remote-video-search-flow',
    'modelzoo-search-flow', 'modelzoo-video-search-flow',
}

BATCH_HEARTBEAT_FILENAME = 'batch-worker-heartbeat.json'
BATCH_STATUS_FILENAME = 'batch-status.json'
BATCH_WATCHDOG_LOG_FILENAME = 'batch-watchdog.log'
BATCH_WATCHDOG_DEFAULT_INTERVAL = 0.5
BATCH_WATCHDOG_DEFAULT_GRACE = 1.0
BATCH_WATCHDOG_DEFAULT_HEARTBEAT_TIMEOUT = 15.0
BATCH_WATCHDOG_DEFAULT_MAX_SECONDS = 86400.0

BATCH_STATUS_PRESERVED_KEYS = (
    'watchdog_pid',
    'watchdog_status',
    'watchdog_log',
    'watchdog_finished_at',
)


def reject_search_flow_target(target: str, *, task_index: int, phase: str) -> None:
    if target not in SEARCH_FLOW_SLUGS:
        return
    print(json.dumps({
        'error': 'BATCH_SEARCH_FLOW_NOT_SUPPORTED',
        'message': (
            f'batch task #{task_index} resolved to a search entry (menu 6 / 7), which is not an executable model. '
            'Search entries are interactive lookups and cannot be batched directly. '
            'Run the search on its own first to get a concrete model slug or ModelZoo endpoint, then put that in the batch.'
        ),
        'slug': target,
        'task_index': task_index,
        'phase': phase,
    }, ensure_ascii=False, indent=2), file=sys.stderr)
    sys.exit(2)

def resolve_batch_policy() -> dict:
    config = dispatch_common.load_skill_config()
    batch_cfg = config.get('batch') if isinstance(config.get('batch'), dict) else {}
    configured_max_concurrency = batch_cfg.get('max_concurrency', CONFIGURED_MAX_BATCH_CONCURRENCY_FALLBACK)
    configured_max_tasks = batch_cfg.get('max_tasks', CONFIGURED_MAX_BATCH_TASKS_FALLBACK)
    try:
        configured_max_concurrency = int(configured_max_concurrency)
    except Exception:
        configured_max_concurrency = CONFIGURED_MAX_BATCH_CONCURRENCY_FALLBACK
    try:
        configured_max_tasks = int(configured_max_tasks)
    except Exception:
        configured_max_tasks = CONFIGURED_MAX_BATCH_TASKS_FALLBACK
    if configured_max_concurrency < 1:
        configured_max_concurrency = CONFIGURED_MAX_BATCH_CONCURRENCY_FALLBACK
    if configured_max_tasks < 1:
        configured_max_tasks = CONFIGURED_MAX_BATCH_TASKS_FALLBACK
    configured_max_concurrency = min(configured_max_concurrency, SYSTEM_MAX_BATCH_CONCURRENCY)
    configured_max_tasks = min(configured_max_tasks, SYSTEM_MAX_BATCH_TASKS)
    return {'max_concurrency': configured_max_concurrency, 'system_max_concurrency': SYSTEM_MAX_BATCH_CONCURRENCY, 'max_tasks': configured_max_tasks, 'system_max_tasks': SYSTEM_MAX_BATCH_TASKS}

def listify_task_value(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value if str(item or '').strip()]
    text = str(value).strip()
    return [text] if text else []

def task_label(task: dict, index: int) -> str:
    label = str(task.get('label') or task.get('title') or '').strip()
    return label if label else f'Task {index}'

FIELD_PARAMS = tuple(attr for attr, _ in remote.FLAG_FIELDS if attr != 'random_seed')
CHILD_FIELDS = {action.dest for parser in (app.run_parser('run'), modelzoo.run_parser()) for action in parser._actions}
TASK_FIELDS = frozenset({'label', 'model', 'scene'} | CHILD_FIELDS - {'help', 'api_key', 'target'})

def parse_batch_payload(raw: str) -> tuple[list[dict], int | None]:
    parsed = json.loads(raw)
    concurrency = None
    tasks = parsed
    if isinstance(parsed, dict):
        tasks = parsed.get('tasks')
        concurrency = parsed.get('concurrency')
    if not isinstance(tasks, list) or not tasks:
        raise ValueError('batch_json must be a non-empty JSON array or an object with a tasks array')
    normalized: list[dict] = []
    for (index, item) in enumerate(tasks, start=1):
        if isinstance(item, str):
            normalized.append({'prompt': item})
            continue
        if isinstance(item, dict):
            unknown = sorted(set(item) - TASK_FIELDS)
            if unknown:
                raise ValueError(f'batch task #{index} has unknown field(s): {", ".join(unknown)}. Set other target fields with "param": ["key=value"].')
            normalized.append(dict(item))
            continue
        raise ValueError(f'batch task #{index} must be an object or string')
    return (normalized, concurrency)

def abort_invalid_batch_payload(error: str, message: str) -> None:
    print(json.dumps({'error': error, 'message': message}, ensure_ascii=False, indent=2), file=sys.stderr)
    sys.exit(2)

def parse_batch_payload_or_exit(raw: str) -> tuple[list[dict], int | None]:
    try:
        return parse_batch_payload(raw)
    except json.JSONDecodeError as exc:
        abort_invalid_batch_payload('INVALID_BATCH_JSON', f'batch_json must be valid JSON (line {exc.lineno}, column {exc.colno}): {exc.msg}')
    except TypeError as exc:
        abort_invalid_batch_payload('INVALID_BATCH_PAYLOAD', f'batch_json must be a JSON string: {exc}')
    except ValueError as exc:
        abort_invalid_batch_payload('INVALID_BATCH_PAYLOAD', str(exc) or 'batch_json is invalid')
    raise AssertionError('unreachable')

def task_target(base_args: argparse.Namespace, task: dict) -> str:
    scene = task.get('scene') or base_args.scene
    return SCENE_NUMBER_MAP.get(scene, scene) if scene else task.get('model') or base_args.model or 'bpro-t2i'

def is_endpoint(target: str) -> bool:
    try:
        return parse_target(target).kind == 'endpoint'
    except argparse.ArgumentTypeError:
        return False

def task_command(target: str, task: dict, *, task_index: int, phase: str) -> list[str]:
    prompt = task.get('prompt')
    values = {name: task[name] for name in FIELD_PARAMS if task.get(name) not in (None, '')}
    params = listify_task_value(task.get('param'))
    image_urls = listify_task_value(task.get('image_urls'))
    media = [arg for kind in ('image', 'audio', 'video') for path in listify_task_value(task.get(kind)) for arg in (f'--{kind}', path)]
    if target in ROUTE_TABLE or is_endpoint(target):
        pairs = ([f'prompt={prompt}'] if prompt else []) + [f'{name}={value}' for name, value in values.items()] + (['seed=-1'] if task.get('random_seed') and 'seed' not in values else []) + params
        endpoint = ROUTE_TABLE[target]['endpoint'] if target in ROUTE_TABLE else target
        return ['modelzoo-run', endpoint, *(arg for pair in pairs for arg in ('--param', pair)), *media, *(arg for url in image_urls for arg in ('--image-url', url))]
    if image_urls:
        print(json.dumps({'error': 'BATCH_IMAGE_URLS_UNSUPPORTED_TARGET', 'message': f'batch task #{task_index} uses image_urls, but the target {target} is an AI app. Use local image files or --param for AI apps.', 'task_index': task_index, 'phase': phase}, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(2)
    flags = [arg for name, value in values.items() for arg in ('--' + name.replace('_', '-'), str(value))]
    return ['run', target, *(['--prompt', str(prompt)] if prompt else []), *flags, *(['--random-seed'] if task.get('random_seed') else []),
            *(arg for pair in params for arg in ('--param', pair)), *media, *(['--sync'] if task.get('sync') else [])]

def plan_task(base_args: argparse.Namespace, task: dict, index: int, phase: str) -> dict[str, Any]:
    target = task_target(base_args, task)
    reject_search_flow_target(target, task_index=index, phase=phase)
    command = task_command(target, task, task_index=index, phase=phase)
    context = {'task_index': index, 'label': task_label(task, index), 'phase': phase}
    entry = {'index': index, 'label': context['label'], 'model': target, 'display_name': dispatch_common.display_model_name(target), 'command': command}
    raw_out = task.get('output')
    out_dest = api.output_destination(str(raw_out)) if raw_out is not None and str(raw_out).strip() else None
    if command[0] == 'modelzoo-run':
        key = api.require_api_key(base_args.api_key)
        run_dict = modelzoo.parse_run_args(command[1:])
        plan = modelzoo.plan_modelzoo(key, run_dict)
        common.exit_on_issues(plan['issues'], **context)
        entry['display_name'] = (plan.get('detail') or {}).get('display_name') or entry['display_name']
        return {'kind': 'modelzoo', 'entry': entry, 'key': key, 'target': run_dict['endpoint'], 'spec': modelzoo.quote_spec(run_dict, output=out_dest), 'plan': plan}
    args = app.run_parser('run').parse_args(command[1:])
    args.api_key = base_args.api_key
    plan = app.plan_app(args)
    common.exit_on_issues(plan['issues'], **context)
    if phase == 'batch_run':
        app.require_runnable(plan, **context)
    entry['display_name'] = ((plan.get('info') or {}).get('summary') or {}).get('identity', {}).get('name') or entry['display_name']
    return {'kind': 'app', 'entry': entry, 'args': args, 'target': plan['id'], 'spec': app.quote_spec(args, output=out_dest), 'plan': plan}

def _card_and_price(bundle: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    if bundle['kind'] == 'modelzoo':
        lines, price = modelzoo.card_with_price(bundle['key'], bundle['plan'])
        return '\n'.join(lines), price
    price = app.app_price(bundle['args'])
    return app.app_card(bundle['plan'], bundle['args'], price=price, include_footer=False), price

def request_id_from_log(log_path: str | None) -> str | None:
    try:
        lines = Path(str(log_path)).read_text(encoding='utf-8', errors='replace').splitlines()
    except OSError:
        return None
    ids = [line.split('REQUEST_ID:', 1)[1].strip() for line in lines if line.startswith('REQUEST_ID:')]
    return ids[-1] if ids else None

def inspect_task_run_manifest(output_path: str | None, request_id: str | None) -> tuple[dict | None, str | None, str | None]:
    manifest_path = api.output_destination(output_path).manifest(request_id) if output_path and request_id else None
    if manifest_path is None or not manifest_path.exists():
        return None, 'run_manifest_missing', 'run.json was not found under the task output path'
    try:
        raw = manifest_path.read_text(encoding='utf-8')
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        return None, 'run_manifest_invalid', f'run.json is not valid JSON: {exc.msg} (line {exc.lineno}, column {exc.colno})'
    except Exception as exc:
        return None, 'run_manifest_invalid', f'run.json could not be read: {type(exc).__name__}: {exc}'
    if not isinstance(data, dict):
        return None, 'run_manifest_invalid', 'run.json root must be a JSON object'
    if not data:
        return None, 'run_manifest_invalid', 'run.json is empty'
    if request_id and str(data.get('request_id') or '') != str(request_id):
        return None, 'run_manifest_request_id_mismatch', f"run.json belongs to {data.get('request_id')!r}, expected {request_id!r}"
    return data, None, str(manifest_path)

def _batch_balance(api_key: str | None):
    key = api.resolve_api_key(api_key)
    return run_report.balance(key) if key else None

def build_batch_prefill_reply(tasks: list[dict], *, quote_id: str | None = None, total_usd: float | None = None) -> str:
    lines = ['**Batch confirmation cards (not submitted yet)**', '']
    for item in tasks:
        card = '\n'.join(line for line in item['card_markdown'].strip().splitlines() if not line.startswith('PRICE: ')).strip()
        lines.append(f"### {item['label']}")
        lines.append(card)
        price = item.get('price') if isinstance(item.get('price'), dict) else {}
        task_usd = quotes.quoted_usd(price)
        if task_usd is not None:
            lines.append(f'- **Estimated price**: `${task_usd:.3f}`')
        elif price.get('basis') == 'runtime':
            per_min = price.get('gpu_usd_per_minute') or {}
            rate_text = ', '.join(f'{gpu} `${rate:.3f}/min`' for gpu, rate in per_min.items())
            lines.append(f'- **Billing**: per GPU minute ({rate_text})' if rate_text else '- **Billing**: per GPU minute (final charge after run)')
        lines.append('')
    if total_usd is not None:
        lines.append(f'Total estimated price: `${total_usd:.3f}`')
        lines.append('')
    if quote_id:
        lines.append(f'Nothing was submitted yet (valid {quotes.QUOTE_TTL_SECONDS // 60} min).')
    else:
        lines.append('Nothing was submitted. Run `batch-run` with the same options to generate a quote before submitting.')
    return '\n'.join(lines).strip()

def build_batch_run_reply(tasks: list[dict], batch_dir: str | None = None) -> str:
    lines = ['I have submitted these tasks as separate tasks:', '']
    for item in tasks:
        lines.append(f"- **{item['label']}**: queued in the batch, log at `{item['log_path']}`")
    lines.append('')
    lines.append('I will follow up on each task result separately rather than merging them into one.')
    if batch_dir:
        lines.append('')
        lines.append(status_next_line(batch_dir))
    return '\n'.join(lines).strip()

def resolve_batch_concurrency(base_args: argparse.Namespace, requested: int | None, task_count: int) -> tuple[int, int, dict]:
    policy = resolve_batch_policy()
    cli_value = getattr(base_args, 'batch_concurrency', None)
    raw_value = cli_value if cli_value is not None else requested
    if raw_value is None:
        raw_value = policy['max_concurrency']
    try:
        normalized = int(raw_value)
    except Exception as exc:
        raise ValueError('batch concurrency must be an integer') from exc
    if normalized < 1:
        raise ValueError('batch concurrency must be at least 1')
    effective = min(normalized, policy['system_max_concurrency'], max(task_count, 1))
    return (normalized, effective, policy)

def write_json_file_atomic(path: Path, payload: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f'.{path.name}.{os.getpid()}.{time.time_ns()}.tmp')
    try:
        with open(tmp_path, 'w', encoding='utf-8') as handle:
            handle.write(json.dumps(payload, ensure_ascii=False, indent=2) + '\n')
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    finally:
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass


def _acquire_file_lock(handle) -> None:
    if fcntl is not None:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        return
    if os.name == 'nt':
        import msvcrt
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write('\0')
            handle.flush()
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)


def _release_file_lock(handle) -> None:
    if fcntl is not None:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        return
    if os.name == 'nt':
        import msvcrt
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


@contextmanager
def batch_status_lock(status_path: Path) -> Iterator[None]:
    status_path = Path(status_path)
    status_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = status_path.with_name(status_path.name + '.lock')
    lock_handle = open(lock_path, 'a+', encoding='utf-8')
    try:
        _acquire_file_lock(lock_handle)
        yield
    finally:
        try:
            _release_file_lock(lock_handle)
        except OSError:
            pass
        lock_handle.close()


def read_batch_status_file(status_path: Path) -> dict | None:
    try:
        data = json.loads(Path(status_path).read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def write_batch_status_file_unlocked(status_path: Path, payload: dict) -> None:
    write_json_file_atomic(status_path, payload)


def write_batch_status_file(status_path: Path, payload: dict) -> None:
    with batch_status_lock(status_path):
        current = read_batch_status_file(status_path)
        if current:
            for key in BATCH_STATUS_PRESERVED_KEYS:
                if key not in payload and key in current:
                    payload[key] = current[key]
        write_batch_status_file_unlocked(status_path, payload)


def update_batch_status_if_not_final(status_path: Path, updates: dict) -> dict:
    with batch_status_lock(status_path):
        payload = read_batch_status_file(status_path) or {}
        if payload.get('scheduler_status') in {'completed', 'failed', 'cancelled'}:
            return payload
        payload.update(updates)
        write_batch_status_file_unlocked(status_path, payload)
        return payload


def write_worker_heartbeat(heartbeat_path: Path, *, status: str = 'running') -> None:
    try:
        write_json_file_atomic(heartbeat_path, {
            'pid': os.getpid(),
            'at': time.time(),
            'scheduler_status': status,
        })
    except Exception:
        pass


def _watchdog_env_float(name: str, default: float) -> float:
    try:
        value = float(os.environ.get(name, default))
    except Exception:
        return default
    return value if value >= 0 else default


def _windows_pid_is_alive(pid: int) -> bool:
    import ctypes
    from ctypes import wintypes
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    STILL_ACTIVE = 259
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        return False
    try:
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return False
        return code.value == STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)


def pid_is_alive(pid: int | None) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == 'nt':
        return _windows_pid_is_alive(pid)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def create_unique_batch_dirs() -> tuple[str, Path, Path]:
    base_name = time.strftime('%Y%m%d-%H%M%S')
    runs_root = resolve_batch_runs_dir()
    outputs_root = resolve_batch_outputs_dir()
    for attempt in range(100):
        suffix = '' if attempt == 0 else f'-{secrets.token_hex(3)}'
        candidate_name = f'{base_name}{suffix}'
        batch_dir = runs_root / candidate_name
        batch_output_dir = outputs_root / candidate_name
        try:
            batch_dir.mkdir(parents=True, exist_ok=False)
        except FileExistsError:
            continue
        if batch_output_dir == batch_dir:
            return candidate_name, batch_dir, batch_output_dir
        try:
            batch_output_dir.mkdir(parents=True, exist_ok=False)
        except FileExistsError:
            try:
                batch_dir.rmdir()
            except OSError:
                pass
            continue
        except Exception:
            try:
                batch_dir.rmdir()
            except OSError:
                pass
            raise
        return candidate_name, batch_dir, batch_output_dir
    raise RuntimeError('unable to allocate a unique batch directory after 100 attempts')


def launch_batch_watchdog(status_path: Path, worker_pid: int, watchdog_log: Path) -> subprocess.Popen:
    watchdog_env = dict(os.environ)
    watchdog_env.pop('BIZYAIR_API_KEY', None)
    watchdog_env['PYTHONDONTWRITEBYTECODE'] = '1'
    log_handle = open(watchdog_log, 'a', encoding='utf-8')
    try:
        return subprocess.Popen(
            [
                sys.executable,
                str(dispatch_common.DISPATCH_SCRIPT),
                '--batch-watchdog-file', str(status_path.resolve()),
                '--batch-worker-pid', str(worker_pid),
            ],
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            text=True,
            encoding='utf-8',
            errors='replace',
            env=watchdog_env,
            start_new_session=True,
            close_fds=True,
        )
    finally:
        log_handle.close()


def handle_batch_watchdog(status_file: str, worker_pid: int | None = None) -> None:
    status_path = Path(status_file).resolve()
    supervisor_log = status_path.with_name('batch-supervisor.log')
    interval = _watchdog_env_float('BIZYAIR_BATCH_WATCHDOG_INTERVAL', BATCH_WATCHDOG_DEFAULT_INTERVAL)
    grace = _watchdog_env_float('BIZYAIR_BATCH_WATCHDOG_GRACE', BATCH_WATCHDOG_DEFAULT_GRACE)
    heartbeat_timeout = _watchdog_env_float('BIZYAIR_BATCH_WATCHDOG_HEARTBEAT_TIMEOUT', BATCH_WATCHDOG_DEFAULT_HEARTBEAT_TIMEOUT)
    max_seconds = _watchdog_env_float('BIZYAIR_BATCH_WATCHDOG_MAX_SECONDS', BATCH_WATCHDOG_DEFAULT_MAX_SECONDS)
    started_at = time.time()
    last_heartbeat_at = started_at
    while time.time() - started_at < max_seconds:
        with batch_status_lock(status_path):
            payload = read_batch_status_file(status_path)
            if payload:
                if payload.get('scheduler_status') in {'completed', 'failed', 'cancelled'}:
                    if payload.get('watchdog_status') in {None, 'starting', 'running'}:
                        payload['watchdog_status'] = 'completed'
                        payload['watchdog_finished_at'] = int(time.time())
                        write_batch_status_file_unlocked(status_path, payload)
                    return
                heartbeat_raw = payload.get('worker_heartbeat_path')
                heartbeat_path = Path(heartbeat_raw) if heartbeat_raw else status_path.with_name(BATCH_HEARTBEAT_FILENAME)
                try:
                    last_heartbeat_at = max(last_heartbeat_at, heartbeat_path.stat().st_mtime)
                except OSError:
                    pass
                pid = worker_pid if worker_pid is not None else payload.get('scheduler_pid')
                pid_alive = pid_is_alive(pid)
                heartbeat_age = time.time() - last_heartbeat_at
                pid_gone = (not pid_alive) and (time.time() - started_at >= grace)
                heartbeat_lost = heartbeat_age > heartbeat_timeout
                if pid_gone or heartbeat_lost:
                    reason = 'worker_process_lost'
                    detail = (
                        'batch worker process exited unexpectedly'
                        if pid_gone
                        else f'batch worker heartbeat stopped for {heartbeat_age:.1f}s'
                    )
                    mark_batch_tasks_failed(payload, reason=reason)
                    payload['scheduler_status'] = 'failed'
                    payload['worker_error'] = detail
                    payload['watchdog_status'] = 'failed'
                    payload['watchdog_finished_at'] = int(time.time())
                    write_batch_status_file_unlocked(status_path, payload)
                    append_supervisor_log(supervisor_log, f'watchdog marked batch failed: {detail}')
                    return
        time.sleep(interval)
    append_supervisor_log(supervisor_log, 'watchdog timed out without a final scheduler status')

def build_public_batch_payload(payload: dict[str, Any]) -> dict[str, Any]:
    public_payload = dict(payload)
    public_payload.pop('system_max_concurrency', None)
    public_payload.pop('system_max_tasks', None)
    return public_payload

def resolve_batch_status_path(target: str | None) -> Path | None:
    if target is None or str(target).strip() == '':
        runs_root = resolve_batch_runs_dir()
        if not runs_root.exists():
            return None
        candidates = sorted(path for path in runs_root.iterdir() if path.is_dir())
        if not candidates:
            return None
        return candidates[-1] / BATCH_STATUS_FILENAME
    candidate = Path(str(target)).expanduser()
    if candidate.is_dir():
        return candidate / BATCH_STATUS_FILENAME
    return candidate

def build_batch_status_reply(tasks: list[dict], batch_dir: str | None) -> str:
    active = any(task.get('status') in ('queued', 'running') for task in tasks)
    lines = ['This batch is still in progress.' if active else 'This batch has ended.', '']
    for item in tasks:
        files = ', '.join(f'`{f}`' for f in item.get('saved_files') or [])
        lines.append(f"- **{item.get('label')}**: {item.get('status')}" + (f", saved {files}" if files else ''))
    if active and batch_dir:
        lines += ['', status_next_line(batch_dir)]
    return '\n'.join(lines)

def build_batch_status_summary(status_path: Path, payload: dict) -> dict:
    tasks = [task for task in (payload.get('tasks') or []) if isinstance(task, dict)]
    task_status_counts: dict[str, int] = {}
    for task in tasks:
        status = str(task.get('status') or 'unknown')
        task_status_counts[status] = task_status_counts.get(status, 0) + 1
    return {
        'mode': 'batch_status',
        'status_path': str(Path(status_path).resolve()),
        'batch_dir': payload.get('batch_dir'),
        'batch_output_dir': payload.get('batch_output_dir'),
        'scheduler_status': payload.get('scheduler_status'),
        'watchdog_status': payload.get('watchdog_status'),
        'worker_error': payload.get('worker_error'),
        'task_count': payload.get('task_count') if payload.get('task_count') is not None else len(tasks),
        'task_status_counts': task_status_counts,
        'reply_markdown': build_batch_status_reply(tasks, payload.get('batch_dir')),
        'tasks': [
            {
                'index': task.get('index'),
                'label': task.get('label'),
                'model': task.get('model'),
                'status': task.get('status'),
                'exit_code': task.get('exit_code'),
                'request_id': task.get('request_id'),
                'failure_reason': task.get('failure_reason'),
                'output_path': task.get('output_path'),
                'saved_files': task.get('saved_files') or [],
            }
            for task in tasks
        ],
    }

def handle_batch_status(target: str | None, reply_format: str) -> None:
    status_path = resolve_batch_status_path(target)
    if status_path is None:
        print(json.dumps({
            'error': 'BATCH_STATUS_NOT_FOUND',
            'message': 'No batch run directory was found on this machine; pass a specific batch directory or batch-status.json path.',
            'target': target,
        }, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(2)
    payload = read_batch_status_file(status_path)
    if payload is None:
        print(json.dumps({
            'error': 'BATCH_STATUS_NOT_FOUND',
            'message': 'The specified batch-status.json does not exist, is unreadable, or is not a JSON object.',
            'status_path': str(status_path),
        }, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(2)
    summary = build_batch_status_summary(status_path, payload)
    print(json.dumps(summary, ensure_ascii=False, indent=2) if reply_format == 'json' else summary['reply_markdown'])
    tasks = [t for t in payload.get('tasks') or [] if isinstance(t, dict)]
    if tasks and all(t.get('status') in ('completed', 'failed') for t in tasks):
        key = api.resolve_api_key(None)
        facts = run_report.batch_facts(tasks=len(tasks), succeeded=sum(t['status'] == 'completed' for t in tasks), before=payload.get('balance_before_credits'), after=payload['balance_after_credits'] if 'balance_after_credits' in payload else (run_report.balance(key) if key else None))
        print(run_report.result_line(facts), file=sys.stderr)

def enforce_batch_task_limits(base_args: argparse.Namespace, *, task_count: int, policy: dict, phase: str) -> None:
    if task_count > policy['system_max_tasks']:
        print(json.dumps({'error': 'BATCH_TASK_LIMIT_EXCEEDED', 'message': f"Batch task count {task_count} exceeds hard system max {policy['system_max_tasks']} during {phase}. Split into smaller batches.", 'phase': phase, 'task_count': task_count, 'configured_max_tasks': policy['max_tasks'], 'system_max_tasks': policy['system_max_tasks']}, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(2)
    if task_count > policy['max_tasks'] and (not getattr(base_args, 'batch_task_count_approved', False)):
        print(json.dumps({'error': 'BATCH_TASK_COUNT_REQUIRES_APPROVAL', 'message': f"Batch task count {task_count} exceeds configured max_tasks {policy['max_tasks']} during {phase}. If the user asked for this many tasks, rerun with --batch-task-count-approved.", 'phase': phase, 'task_count': task_count, 'configured_max_tasks': policy['max_tasks'], 'system_max_tasks': policy['system_max_tasks']}, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(2)

def enforce_task_output_paths(tasks: list[dict], *, phase: str) -> None:
    seen_outputs: dict[str, int] = {}
    for (index, task) in enumerate(tasks, start=1):
        raw = task.get('output') if isinstance(task, dict) else None
        if raw is None or str(raw).strip() == '':
            continue
        candidate = Path(str(raw))
        output_key = os.path.normcase(str(candidate.expanduser().resolve()))
        if output_key in seen_outputs:
            print(json.dumps({
                'error': 'BATCH_OUTPUT_PATH_DUPLICATE',
                'message': f'batch tasks #{seen_outputs[output_key]} and #{index} use the same output path; results and manifests would overwrite each other. Give each task its own output path.',
                'task_index': index,
                'conflict_task_index': seen_outputs[output_key],
                'output': str(candidate),
                'phase': phase,
            }, ensure_ascii=False, indent=2), file=sys.stderr)
            sys.exit(2)
        seen_outputs[output_key] = index
        if is_protected_output_path(candidate):
            print(json.dumps({
                'error': 'BATCH_OUTPUT_PATH_FORBIDDEN',
                'message': (
                    f'batch task #{index} has an output inside a protected directory (skill install directory or runtime batch directory), so it was rejected. '
                    'Use a workspace output directory instead, or omit the field to use the default batch output directory.'
                ),
                'task_index': index,
                'output': str(candidate),
                'phase': phase,
            }, ensure_ascii=False, indent=2), file=sys.stderr)
            sys.exit(2)

def launch_logged_process(command: list[str], log_path: Path, *, env: dict[str, str] | None=None) -> tuple[subprocess.Popen, object]:
    log_handle = open(log_path, 'w', encoding='utf-8')
    proc = subprocess.Popen(command, stdout=log_handle, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, env=env)
    return (proc, log_handle)

def append_supervisor_log(log_path: Path, message: str) -> None:
    timestamp = time.strftime('%Y-%m-%d %H:%M:%S')
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, 'a', encoding='utf-8') as handle:
        handle.write(f'[{timestamp}] {message}\n')

def mark_batch_tasks_failed(payload: dict, *, reason: str, running_only: bool=False) -> None:
    for task in payload.get('tasks') or []:
        if not isinstance(task, dict):
            continue
        if running_only and task.get('status') != 'running':
            continue
        if not running_only and task.get('status') not in {'queued', 'running'}:
            continue
        task['status'] = 'failed'
        task.setdefault('failure_reason', reason)

def handle_batch_worker(worker_file: str) -> None:
    worker_path = Path(worker_file)
    payload = json.loads(worker_path.read_text(encoding='utf-8'))
    tasks = payload.get('tasks') or []
    concurrency = int(payload.get('effective_concurrency') or CONFIGURED_MAX_BATCH_CONCURRENCY_FALLBACK)
    status_path = Path(payload['status_path'])
    supervisor_log = Path(payload.get('supervisor_log') or status_path.with_name('batch-supervisor.log'))
    heartbeat_path = Path(payload.get('worker_heartbeat_path') or status_path.with_name(BATCH_HEARTBEAT_FILENAME)).resolve()
    payload['worker_heartbeat_path'] = str(heartbeat_path)
    payload['worker_pid'] = os.getpid()
    payload['scheduler_pid'] = os.getpid()
    payload['scheduler_status'] = 'running'
    payload['started_at'] = int(time.time())
    write_batch_status_file(status_path, payload)
    write_worker_heartbeat(heartbeat_path)
    append_supervisor_log(supervisor_log, f'worker started with {len(tasks)} task(s), concurrency={concurrency}')
    active: list[dict] = []
    next_index = 0
    try:
        while next_index < len(tasks) or active:
            write_worker_heartbeat(heartbeat_path)
            while next_index < len(tasks) and len(active) < concurrency:
                task = tasks[next_index]
                child_env = dict(os.environ)
                child_env[run_report.BATCH_CHILD_ENV] = '1'
                (proc, log_handle) = launch_logged_process(task['command'], Path(task['log_path']), env=child_env)
                task['pid'] = proc.pid
                task['status'] = 'running'
                append_supervisor_log(supervisor_log, f"launched task#{task.get('index')} pid={proc.pid} label={task.get('label')}")
                active.append({'proc': proc, 'log_handle': log_handle, 'task': task})
                next_index += 1
                write_batch_status_file(status_path, payload)
            if not active:
                break
            time.sleep(1)
            write_worker_heartbeat(heartbeat_path)
            still_active: list[dict] = []
            for entry in active:
                proc = entry['proc']
                task = entry['task']
                ret = proc.poll()
                if ret is None:
                    still_active.append(entry)
                    continue
                entry['log_handle'].close()
                task['exit_code'] = ret
                task['request_id'] = request_id_from_log(task.get('log_path'))
                if ret != 0:
                    task['status'] = 'failed'
                else:
                    manifest, manifest_error, manifest_detail = inspect_task_run_manifest(task.get('output_path'), task['request_id'])
                    if manifest_error:
                        task['status'] = 'failed'
                        task['failure_reason'] = manifest_error
                        task['manifest_error'] = manifest_detail
                        append_supervisor_log(
                            supervisor_log,
                            f"task#{task.get('index')} pid={task.get('pid')} exit_code=0 but run.json check failed: {manifest_error}: {manifest_detail}",
                        )
                    else:
                        task['status'] = 'completed'
                        task['request_id'] = manifest.get('request_id') or task['request_id']
                        task['saved_files'] = manifest.get('saved_files') or []
                        task['run_manifest'] = manifest.get('manifest_path') or manifest_detail
                        task['download_errors'] = manifest.get('download_errors') or []
                append_supervisor_log(supervisor_log, f"task#{task.get('index')} pid={task.get('pid')} finished status={task['status']} exit_code={ret}")
                write_batch_status_file(status_path, payload)
            active = still_active
    except Exception:
        mark_batch_tasks_failed(payload, reason='worker_crashed')
        payload['scheduler_status'] = 'failed'
        payload['worker_error'] = traceback.format_exc()
        write_batch_status_file(status_path, payload)
        append_supervisor_log(supervisor_log, payload['worker_error'].rstrip())
        raise
    finally:
        for entry in active:
            try:
                entry['log_handle'].close()
            except Exception:
                pass
    payload['balance_after_credits'] = _batch_balance(None)
    payload['scheduler_status'] = 'completed'
    payload['finished_at'] = int(time.time())
    write_batch_status_file(status_path, payload)
    append_supervisor_log(supervisor_log, 'worker finished')

def status_next_line(batch_dir) -> str:
    return f'Next: `batch-status {shlex.quote(str(batch_dir))}`. Do not resubmit the batch: that creates a new batch and charges every task again.'

def enforce_batch_gates(base_args: argparse.Namespace, tasks: list[dict], requested_concurrency: int | None, *, phase: str) -> tuple[int, int, dict]:
    enforce_task_output_paths(tasks, phase=phase)
    try:
        (requested_concurrency, effective_concurrency, policy) = resolve_batch_concurrency(base_args, requested_concurrency, len(tasks))
    except ValueError as exc:
        print(json.dumps({
            'error': 'BATCH_CONCURRENCY_INVALID',
            'message': str(exc) or 'batch concurrency is invalid',
            'requested_concurrency': getattr(base_args, 'batch_concurrency', None),
            'phase': phase,
        }, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(2)
    enforce_batch_task_limits(base_args, task_count=len(tasks), policy=policy, phase=phase)
    if requested_concurrency > policy['system_max_concurrency']:
        print(json.dumps({'error': 'BATCH_CONCURRENCY_LIMIT_EXCEEDED', 'message': f"Requested concurrency {requested_concurrency} exceeds hard system max {policy['system_max_concurrency']}. Lower the concurrency and try again.", 'requested_concurrency': requested_concurrency, 'configured_max_concurrency': policy['max_concurrency'], 'system_max_concurrency': policy['system_max_concurrency']}, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(2)
    if requested_concurrency > policy['max_concurrency'] and (not getattr(base_args, 'batch_concurrency_approved', False)):
        print(json.dumps({'error': 'BATCH_CONCURRENCY_REQUIRES_APPROVAL', 'message': f"Requested concurrency {requested_concurrency} exceeds configured max_concurrency {policy['max_concurrency']}. If the user asked for this concurrency, rerun with --batch-concurrency-approved.", 'requested_concurrency': requested_concurrency, 'configured_max_concurrency': policy['max_concurrency'], 'system_max_concurrency': policy['system_max_concurrency']}, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(2)
    return (requested_concurrency, effective_concurrency, policy)

def handle_batch_prefill(base_args: argparse.Namespace) -> None:
    (tasks, file_concurrency) = parse_batch_payload_or_exit(base_args.batch_json)
    enforce_batch_gates(base_args, tasks, file_concurrency, phase='batch_prefill')
    payload_tasks = []
    for (index, task) in enumerate(tasks, start=1):
        bundle = plan_task(base_args, task, index, 'batch_prefill')
        entry = bundle['entry']
        card_markdown, _price = _card_and_price(bundle)
        payload_tasks.append({'index': index, 'label': entry['label'], 'model': entry['model'], 'display_name': entry['display_name'], 'card_markdown': card_markdown})
    print(json.dumps({'mode': 'batch_prefill', 'task_count': len(payload_tasks), 'tasks': payload_tasks, 'reply_markdown': build_batch_prefill_reply(payload_tasks)}, ensure_ascii=False, indent=2))

def handle_batch_quote(base_args: argparse.Namespace) -> None:
    (tasks, requested_concurrency) = parse_batch_payload_or_exit(base_args.batch_json)
    (requested_concurrency, effective_concurrency, _policy) = enforce_batch_gates(base_args, tasks, requested_concurrency, phase='batch_run')
    payload_tasks = []
    saved_tasks = []
    for (index, task) in enumerate(tasks, start=1):
        bundle = plan_task(base_args, task, index, 'batch_run')
        entry = bundle['entry']
        card_markdown, price = _card_and_price(bundle)
        task_usd = quotes.quoted_usd(price) if price.get('basis') == 'estimate' else None
        payload_tasks.append({
            'index': index,
            'label': entry['label'],
            'model': entry['model'],
            'display_name': entry['display_name'],
            'price': price,
            'card_markdown': card_markdown,
        })
        saved_tasks.append({
            'index': index,
            'label': entry['label'],
            'model': entry['model'],
            'display_name': entry['display_name'],
            'kind': bundle['kind'],
            'target': bundle['target'],
            'spec': bundle['spec'],
            'quoted_usd': task_usd,
        })
    all_estimates = bool(saved_tasks) and all(item['quoted_usd'] is not None for item in saved_tasks)
    total_usd = round(sum(item['quoted_usd'] for item in saved_tasks if item['quoted_usd'] is not None), 3) if all_estimates else None
    price_summary = {'usd': total_usd, 'basis': 'estimate' if all_estimates else 'mixed'}
    spec = {
        'tasks': saved_tasks,
        'requested_concurrency': requested_concurrency,
        'batch_concurrency': getattr(base_args, 'batch_concurrency', None),
        'batch_concurrency_approved': bool(getattr(base_args, 'batch_concurrency_approved', False)),
        'batch_task_count_approved': bool(getattr(base_args, 'batch_task_count_approved', False)),
    }
    quote = quotes.create_quote(
        kind='batch',
        target=base_args.model or base_args.scene or 'batch',
        spec=spec,
        price=price_summary,
    )
    reply_markdown = build_batch_prefill_reply(payload_tasks, quote_id=quote['quote_id'], total_usd=total_usd)
    print(json.dumps({
        'mode': 'batch_quote',
        'quote_id': quote['quote_id'],
        'quoted_usd': quote['quoted_usd'],
        'task_count': len(payload_tasks),
        'requested_concurrency': requested_concurrency,
        'effective_concurrency': effective_concurrency,
        'tasks': payload_tasks,
        'next': quotes.quote_footer(quote['quote_id']),
        'reply_markdown': reply_markdown,
    }, ensure_ascii=False, indent=2))

def execute_batch_quote(api_key: str, quote: dict[str, Any], *, api_key_arg: str | None = None) -> None:
    spec = quote['spec']
    items = [dict(t) for t in (spec.get('tasks') or [])]
    gate_args = argparse.Namespace(
        batch_concurrency=spec.get('batch_concurrency'),
        batch_concurrency_approved=bool(spec.get('batch_concurrency_approved')),
        batch_task_count_approved=bool(spec.get('batch_task_count_approved')),
    )
    (requested_concurrency, effective_concurrency, policy) = enforce_batch_gates(
        gate_args,
        [{'output': (item.get('spec') or {}).get('output')} for item in items],
        spec.get('requested_concurrency'),
        phase='batch_run',
    )
    mz_plans: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for item in items:
        context = {'task_index': item['index'], 'label': item['label'], 'phase': 'batch_run'}
        if item['kind'] == 'modelzoo':
            plan = modelzoo.plan_modelzoo(api_key, modelzoo.run_from_spec(item['spec'], api_key))
            common.exit_on_issues(plan['issues'], **context)
            mz_plans.append((item, plan))
        elif item['kind'] == 'app':
            plan = app.plan_app(app.args_from_spec(item['spec'], api_key))
            common.exit_on_issues(plan['issues'], **context)
            app.require_runnable(plan, **context)
        else:
            quotes.fail('QUOTE_INVALID', f"Unknown batch task kind: {item.get('kind')!r}", quote_id=quote['quote_id'])
    if mz_plans:
        with ThreadPoolExecutor(max_workers=min(5, len(mz_plans))) as pool:
            live_credits = list(pool.map(lambda pair: modelzoo.quote_indicative_price(api_key, pair[1]), mz_plans))
        for (item, _plan), credits in zip(mz_plans, live_credits):
            quotes.verify_live_price(quote['quote_id'], item.get('quoted_usd'), credits, task_index=item['index'])
    quotes.claim_quote(quote['quote_id'])
    child_ttl = int(BATCH_WATCHDOG_DEFAULT_MAX_SECONDS)
    _batch_name, batch_dir, batch_output_dir = create_unique_batch_dirs()
    status_path = batch_dir / 'batch-status.json'
    worker_file = batch_dir / 'batch-payload.json'
    supervisor_log = batch_dir / 'batch-supervisor.log'
    heartbeat_path = batch_dir / BATCH_HEARTBEAT_FILENAME
    watchdog_log = batch_dir / BATCH_WATCHDOG_LOG_FILENAME
    payload_tasks = []
    for item in items:
        index = item['index']
        raw_out = (item.get('spec') or {}).get('output')
        if raw_out:
            out_dest = api.output_destination(str(raw_out))
            output_path = out_dest.path
        else:
            output_path = (batch_output_dir / f'task-{index:02d}-output').resolve()
            out_dest = api.output_destination(str(output_path) + '/')
        child_spec = {**item['spec'], 'output': out_dest.serialize()}
        child_usd = item.get('quoted_usd')
        child_price = {'usd': child_usd, 'basis': 'estimate'} if child_usd is not None else None
        child_quote = quotes.create_quote(kind=item['kind'], target=item['target'], spec=child_spec, price=child_price, ttl_seconds=child_ttl)
        command = [sys.executable, str(CLI_SCRIPT), 'submit', child_quote['quote_id']]
        payload_tasks.append({
            'index': index,
            'label': item['label'],
            'model': item['model'],
            'display_name': item['display_name'],
            'status': 'queued',
            'quote_id': child_quote['quote_id'],
            'log_path': str((batch_dir / f'task-{index:02d}.log').resolve()),
            'output_path': str(output_path),
            'command': command,
        })
    reply_markdown = f"These tasks are queued for batch execution as separate tasks.\n\n- Configured task limit: {policy['max_tasks']}\n- Task count this time: {len(payload_tasks)}\n- Configured concurrency limit: {policy['max_concurrency']}\n- Concurrency you requested: {requested_concurrency}\n- Effective concurrency limit: {effective_concurrency}\n\n" + build_batch_run_reply(payload_tasks, str(batch_dir.resolve()))
    payload = {'mode': 'batch_run', 'version': 2, 'task_count': len(payload_tasks), 'requested_concurrency': requested_concurrency, 'effective_concurrency': effective_concurrency, 'configured_max_concurrency': policy['max_concurrency'], 'system_max_concurrency': policy['system_max_concurrency'], 'configured_max_tasks': policy['max_tasks'], 'system_max_tasks': policy['system_max_tasks'], 'batch_dir': str(batch_dir.resolve()), 'batch_output_dir': str(batch_output_dir.resolve()), 'status_path': str(status_path.resolve()), 'supervisor_log': str(supervisor_log.resolve()), 'worker_heartbeat_path': str(heartbeat_path.resolve()), 'scheduler_status': 'queued', 'balance_before_credits': _batch_balance(api_key), 'tasks': payload_tasks}
    write_batch_status_file(status_path, payload)
    write_json_file_atomic(worker_file, payload)
    worker_env = dict(os.environ)
    if api_key_arg:
        worker_env['BIZYAIR_API_KEY'] = api_key_arg
    log_handle = open(supervisor_log, 'a', encoding='utf-8')
    try:
        worker_proc = subprocess.Popen([sys.executable, str(dispatch_common.DISPATCH_SCRIPT), '--batch-worker-file', str(worker_file.resolve())], stdout=log_handle, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, encoding='utf-8', errors='replace', env=worker_env, start_new_session=True, close_fds=True)
    except Exception as exc:
        log_handle.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] failed to launch batch worker: {exc}\n")
        log_handle.flush()
        payload['scheduler_status'] = 'failed'
        payload['worker_error'] = f'failed to launch batch worker: {exc}'
        payload['watchdog_status'] = 'not_started'
        mark_batch_tasks_failed(payload, reason='worker_launch_failed')
        write_batch_status_file(status_path, payload)
        raise
    finally:
        log_handle.close()
    try:
        watchdog_proc = launch_batch_watchdog(status_path, worker_proc.pid, watchdog_log)
        watchdog_pid = watchdog_proc.pid
        watchdog_status = 'running'
    except Exception as exc:
        watchdog_pid = None
        watchdog_status = 'launch_failed'
        append_supervisor_log(supervisor_log, f'failed to launch batch watchdog: {exc}')
    payload = update_batch_status_if_not_final(status_path, {
        'scheduler_pid': worker_proc.pid,
        'scheduler_status': 'running',
        'watchdog_pid': watchdog_pid,
        'watchdog_status': watchdog_status,
        'watchdog_log': str(watchdog_log.resolve()),
    })
    print(json.dumps({**build_public_batch_payload(payload), 'reply_markdown': reply_markdown}, ensure_ascii=False, indent=2))
