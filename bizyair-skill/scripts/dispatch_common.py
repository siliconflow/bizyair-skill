from __future__ import annotations
import json
from pathlib import Path
from paths import load_config_json
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent

DISPATCH_SCRIPT = SCRIPT_DIR / 'dispatch.py'

def _load_routes_config():
    config_dir = SCRIPT_DIR.parent / 'config'
    data = json.loads((config_dir / 'routes.json').read_text(encoding='utf-8'))
    table = {}
    names = {}
    for slug, info in (data.get('image') or {}).items():
        table[slug] = {'endpoint': info['endpoint'], 'modality': 'image'}
        if info.get('name'):
            names[slug] = info['name']
    for slug, info in (data.get('video') or {}).items():
        table[slug] = {'endpoint': info['endpoint'], 'modality': 'video'}
        if info.get('name'):
            names[slug] = info['name']
    return table, data.get('scene_number_map') or {}, names

def _load_menus_config():
    config_dir = SCRIPT_DIR.parent / 'config'
    data = json.loads((config_dir / 'menus.json').read_text(encoding='utf-8'))
    return data.get('image_menu', ''), data.get('video_menu', '')

_rt, _snm, _cfg_names = _load_routes_config()
_im, _vm = _load_menus_config()
ROUTE_TABLE = _rt
IMAGE_SCENE_MENU = _im
VIDEO_SCENE_MENU = _vm
SCENE_NUMBER_MAP = _snm
MODEL_DISPLAY_NAMES = _cfg_names

CONFIGURED_MAX_BATCH_CONCURRENCY_FALLBACK = 3

SYSTEM_MAX_BATCH_CONCURRENCY = 5

CONFIGURED_MAX_BATCH_TASKS_FALLBACK = 5

SYSTEM_MAX_BATCH_TASKS = 10

def _menu_options(entries: list[tuple[str, str]], *, modality: str) -> list[dict[str, Any]]:
    options: list[dict[str, Any]] = []
    for display_number, scene_key in entries:
        slug = SCENE_NUMBER_MAP.get(scene_key)
        if not slug or slug not in ROUTE_TABLE:
            continue
        options.append({
            'number': display_number,
            'option_index': int(display_number),
            'scene_number': scene_key,
            'type': 'model',
            'id': slug,
            'name': MODEL_DISPLAY_NAMES.get(slug) or slug,
            'endpoint': ROUTE_TABLE[slug].get('endpoint'),
            'modality': ROUTE_TABLE[slug].get('modality') or modality,
        })
    options.append({'number': '6', 'option_index': 6, 'scene_number': 'v6' if modality == 'video' else '6', 'type': 'modelzoo_search', 'name': 'ModelZoo search'})
    options.append({'number': '7', 'option_index': 7, 'scene_number': 'v7' if modality == 'video' else '7', 'type': 'ai_app_search', 'name': 'AI app search'})
    return options


def build_image_menu_payload() -> dict[str, Any]:
    return {'menu_type': 'image', 'options': _menu_options([('1', '1'), ('2', '2'), ('3', '3'), ('4', '4'), ('5', '5')], modality='image')}


def build_video_menu_payload() -> dict[str, Any]:
    return {'menu_type': 'video', 'options': _menu_options([('1', 'v1'), ('2', 'v2'), ('3', 'v3'), ('4', 'v4'), ('5', 'v5')], modality='video')}


def build_image_menu_message() -> str:
    return f'{IMAGE_SCENE_MENU}\nJust reply 1-7; if you name a model or number explicitly, we follow that instead.'

def build_video_menu_message() -> str:
    return f'{VIDEO_SCENE_MENU}\nJust reply 1-7; if you name a model or number explicitly, we follow that instead.'

MODEL_EMOJI = {'bpro-t2i': '📷', 'fkmax-t2i': '🖼️', 'seedream5-t2i': '🌈', 'o2-t2i': '🎨', 'b2-t2i': '⚡', 'v31pro-t2v': '🎬', 'happyhorse-t2v': '🐎', 'kling30-t2v': '🐉', 'wan27-t2v': '🌊', 'seedance2-t2v': '💃'}


def model_bare_name(model: str | None) -> str:
    slug = model or ''
    return MODEL_DISPLAY_NAMES.get(slug) or slug or 'this model'


def display_model_name(model: str | None) -> str:
    slug = model or ''
    bare = model_bare_name(slug)
    emoji = MODEL_EMOJI.get(slug)
    return f'{emoji} {bare}' if emoji else bare

def load_skill_config() -> dict:
    return load_config_json()
