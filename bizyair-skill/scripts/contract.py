from __future__ import annotations
import re
from typing import Any

from common import TEXT_INPUT_FIELD_TYPES

def normalize_prompt_label(value: Any) -> str:
    text = str(value or '').strip()
    text = re.sub('[\\s:：_\\-()\\[\\]{}]+', '', text)
    return text.lower()

def split_remote_binding_key(value: Any) -> tuple[str, str]:
    text = str(value or '').strip()
    if not text:
        return ('', '')
    if ':' not in text:
        return ('', text)
    (node_id, suffix) = text.split(':', 1)
    return (str(node_id).strip(), str(suffix).strip())

def collect_remote_binding_aliases(*values: Any) -> set[str]:
    aliases: set[str] = set()
    for raw in values:
        text = str(raw or '').strip()
        if not text:
            continue
        variants = [text]
        if ':' in text:
            (_, suffix) = split_remote_binding_key(text)
            if suffix:
                variants.append(suffix)
        for variant in variants:
            normalized = normalize_prompt_label(variant)
            if normalized:
                aliases.add(normalized)
            dot_parts = [part for part in re.split('[.:]', variant) if str(part).strip()]
            if dot_parts:
                aliases.add(normalize_prompt_label(dot_parts[-1]))
                aliases.add(normalize_prompt_label('.'.join(dot_parts[-2:])))
                for part in dot_parts:
                    aliases.add(normalize_prompt_label(part))
    return {alias for alias in aliases if alias}

REMOTE_LOGICAL_FIELD_ALIASES = {
    'seed': {'seed', 'randomseed', 'fixedseed'},
    'steps': {'steps', 'step', 'samplingsteps', 'samplingstep', 'numsteps'},
    'duration': {'duration', 'seconds', 'second', 'videoduration'},
    'aspect_ratio': {'aspectratio', 'ratio'},
    'resolution': {'resolution', 'maxresolution', 'size'},
    'width': {'width', 'imagewidth', 'outputwidth', 'targetwidth'},
    'height': {'height', 'imageheight', 'outputheight', 'targetheight'},
    'model_name': {'model', 'modelname', 'checkpoint'},
}

def is_remote_logical_field(logical_name: str, *values: Any) -> bool:
    logical = str(logical_name or '').strip()
    if not logical:
        return False
    raw_values = [str(value or '').strip() for value in values if str(value or '').strip()]
    aliases = collect_remote_binding_aliases(*raw_values)
    if aliases & (REMOTE_LOGICAL_FIELD_ALIASES.get(logical) or set()):
        return True
    return False

def is_remote_seed_field(*values: Any) -> bool:
    return is_remote_logical_field('seed', *values)

def is_text_input_field(field_type: str | None) -> bool:
    return str(field_type or '').strip().lower() in TEXT_INPUT_FIELD_TYPES

def classify_remote_media_slot(node: dict[str, Any]) -> str | None:
    variable_name = str(node.get('variable_name') or '').lower()
    field_name = str(node.get('field_name') or '').lower()
    field_label = str(node.get('field_label') or '').lower()
    node_type = str(node.get('node_type') or '').lower()
    field_type = str(node.get('field_type') or '').lower()
    field_value = node.get('field_value')
    load_like_node = any((token in node_type for token in {'load', 'input'}))
    non_media_field_types = {'boolean', 'bool', 'toggle', 'switch', 'checkbox', 'combo', 'select', 'enum', 'choice', 'option', 'int', 'integer', 'float', 'number', 'slider', 'dropdown'}
    if field_type in non_media_field_types:
        return None
    if isinstance(field_value, bool):
        return None
    if field_type in TEXT_INPUT_FIELD_TYPES and field_name not in {'image', 'images'} and (not load_like_node):
        return None
    if field_name in {'image', 'images'} or 'image' in field_label or 'loadimage' in node_type or ('image' in variable_name and field_type == 'hidden') or ('image' in node_type and load_like_node and (field_type == 'hidden')):
        return 'image'
    if field_name in {'audio', 'audios'} or 'audio' in field_label or ('audio' in node_type and load_like_node and (field_type == 'hidden')) or ('audio' in variable_name and field_type == 'hidden'):
        return 'audio'
    if field_name in {'video', 'videos'} or 'video' in field_label or ('video' in node_type and load_like_node and (field_type == 'hidden')) or ('video' in variable_name and field_type == 'hidden'):
        return 'video'
    return None
