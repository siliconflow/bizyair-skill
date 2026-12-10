from __future__ import annotations
import json
from pathlib import Path
from paths import load_config_json
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent

DISPATCH_SCRIPT = SCRIPT_DIR / 'dispatch.py'

def _load_routes_config():
    data = json.loads((SCRIPT_DIR.parent / 'config' / 'routes.json').read_text(encoding='utf-8'))
    table, names, emoji = {}, {}, {}
    for modality in ('image', 'video'):
        for slug, info in (data.get(modality) or {}).items():
            table[slug] = {'endpoint': info['endpoint'], 'modality': modality, 'blurb': info.get('blurb')}
            names[slug] = info.get('name') or slug
            emoji[slug] = info.get('emoji')
    return table, data.get('scene_number_map') or {}, names, emoji

ROUTE_TABLE, SCENE_NUMBER_MAP, MODEL_DISPLAY_NAMES, MODEL_EMOJI = _load_routes_config()

FEATURED = {'image': [(str(n), str(n)) for n in range(1, 6)], 'video': [(str(n), f'v{n}') for n in range(1, 6)]}

CONFIGURED_MAX_BATCH_CONCURRENCY_FALLBACK = 3

SYSTEM_MAX_BATCH_CONCURRENCY = 5

CONFIGURED_MAX_BATCH_TASKS_FALLBACK = 5

SYSTEM_MAX_BATCH_TASKS = 10

def _menu_options(modality: str) -> list[dict[str, Any]]:
    options: list[dict[str, Any]] = [
        {
            'number': number,
            'option_index': int(number),
            'scene_number': scene_key,
            'type': 'model',
            'id': slug,
            'name': MODEL_DISPLAY_NAMES[slug],
            'endpoint': ROUTE_TABLE[slug]['endpoint'],
            'modality': ROUTE_TABLE[slug]['modality'],
        }
        for number, scene_key in FEATURED[modality]
        for slug in [SCENE_NUMBER_MAP.get(scene_key)] if slug in ROUTE_TABLE
    ]
    options.append({'number': '6', 'option_index': 6, 'scene_number': 'v6' if modality == 'video' else '6', 'type': 'modelzoo_search', 'name': 'ModelZoo search'})
    options.append({'number': '7', 'option_index': 7, 'scene_number': 'v7' if modality == 'video' else '7', 'type': 'ai_app_search', 'name': 'AI app search'})
    return options


def build_image_menu_payload() -> dict[str, Any]:
    return {'menu_type': 'image', 'options': _menu_options('image')}


def build_video_menu_payload() -> dict[str, Any]:
    return {'menu_type': 'video', 'options': _menu_options('video')}


def _menu_message(modality: str) -> str:
    lines = ['Pick a model 👇', '', f'[⭐ Featured models · 5 popular {modality} models, text-to-{modality} only: if the user has an input image, pick 6]']
    for option in _menu_options(modality):
        if option['type'] == 'model':
            lines.append(f"{option['number']}. {display_model_name(option['id'])}: {ROUTE_TABLE[option['id']]['blurb']}")
    lines += ['', '[🧪 ModelZoo search · ✨ NEW]', '6. Call underlying model APIs directly: clear parameters; the default for vague or short requests.',
              '', '[🔎 AI app search]', '7. Use only when the user explicitly wants a community AI app / Workflow / a specific playbook; keyword search is slower and can miss.',
              '', 'Just reply 1-7; if you name a model or number explicitly, we follow that instead.']
    return '\n'.join(lines)


def build_image_menu_message() -> str:
    return _menu_message('image')


def build_video_menu_message() -> str:
    return _menu_message('video')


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
