from __future__ import annotations
import argparse, json, re, sys, urllib.parse
from pathlib import Path
from typing import Any

import api
import contract
import common
import run_report
from common import (
    BIZYAIR_INFO_HOSTS, BIZY_MODEL_DETAIL_URL, COMMUNITY_URL, OFFICIAL_URL,
)

SUPPORTED_REMOTE_TYPES = {
    'Application', 'Workflow', 'MCP', 'Checkpoint', 'LoRA', 'VAE', 'UNet',
    'CLIP', 'CLIP Vision', 'ControlNet', 'Upscaler', 'Embedding', 'Other',
}

REMOTE_TYPE_ALIASES = {
    'image': 'Application', 'application': 'Application', 'app': 'Application',
    'video': 'Workflow', 'workflow': 'Workflow', 'mcp': 'MCP',
    'model': 'Checkpoint', 'checkpoint': 'Checkpoint', 'lora': 'LoRA',
    'vae': 'VAE', 'unet': 'UNet', 'clip': 'CLIP', 'clip vision': 'CLIP Vision',
    'controlnet': 'ControlNet', 'upscaler': 'Upscaler', 'embedding': 'Embedding',
    'other': 'Other',
}

SUPPORTED_SORTS = {'Most Used', 'Recently', 'Most Liked', 'Auto'}
SORT_ALIASES = {
    'recent': 'Recently', 'recently': 'Recently', 'new': 'Recently', 'latest': 'Recently',
    'most used': 'Most Used', 'popular': 'Most Used', 'most liked': 'Most Liked',
    'liked': 'Most Liked', 'auto': 'Auto',
}

def resolve_list_sort(value: str | None, *, remote_source: str='community', default: str | None=None) -> str:
    raw = str(value or '').strip()
    if not raw:
        if default:
            return default
        return 'Auto' if common.normalized_text(remote_source) == 'official' else 'Most Used'
    return SORT_ALIASES.get(raw.lower(), raw)

def resolve_remote_type(value: str | None) -> str | None:
    if value is None or not str(value).strip():
        return None
    raw = str(value).strip()
    return REMOTE_TYPE_ALIASES.get(common.normalized_text(raw), raw)

def normalize_remote_type(modality: str | None) -> str | None:
    return resolve_remote_type(modality)

def remote_list_endpoint(remote_source: str) -> str:
    return OFFICIAL_URL if common.normalized_text(remote_source) == 'official' else COMMUNITY_URL

def is_workflow_identity(detail_result: dict[str, Any] | None, fallback_model: dict[str, Any] | None=None) -> bool:
    detail_data = api.extract_result_data(detail_result)
    fallback = fallback_model or {}
    kind = str(detail_data.get('type') or fallback.get('type') or '').strip().lower()
    return kind == 'workflow'

def collect_workflow_ref_ids(detail_result: dict[str, Any] | None, webapp_detail: dict[str, Any] | None, version_detail: dict[str, Any] | None) -> dict[str, Any]:
    detail_data = api.extract_result_data(detail_result)
    webapp_data = api.extract_result_data(webapp_detail)
    version_data = api.extract_result_data(version_detail)
    first_version = {}
    versions = detail_data.get('versions') or []
    if versions and isinstance(versions[0], dict):
        first_version = versions[0]
    return {'ref_bizy_model_id': version_data.get('ref_bizy_model_id') or webapp_data.get('ref_bizy_model_id') or first_version.get('ref_bizy_model_id') or detail_data.get('ref_bizy_model_id'), 'ref_web_app_id': version_data.get('ref_web_app_id') or webapp_data.get('ref_web_app_id') or first_version.get('ref_web_app_id') or detail_data.get('ref_web_app_id')}

def build_workflow_info_only_message() -> str:
    return 'This is a pure ComfyUI workflow with no corresponding AI app version, so it cannot be run directly for now~ You can open it on the BizyAir web page and load it into the ComfyUI editor to run.'

def build_missing_execution_mapping_message() -> str:
    return 'I have already organized the info and parameters for you~ but the backend does not have a stable execution route for it yet, so to be safe we will not run it directly this round. Would you like to take the parameters and try on the web page?'

def build_workflow_ref_app_ready_message() -> str:
    return 'All set~ the channel for this workflow is fully open, so I can run it for you at any time~'

def resolve_execution_webapp_id(detail_result: dict[str, Any] | None, version_detail: dict[str, Any] | None, fallback_model: dict[str, Any] | None=None) -> Any:
    version_data = api.extract_result_data(version_detail)
    for candidate in (version_data.get('id'), version_data.get('bizy_model_version_id'), version_data.get('version_id')):
        if candidate not in (None, '', [], {}):
            return candidate
    detail_data = api.extract_result_data(detail_result)
    versions = detail_data.get('versions') or []
    if versions and isinstance(versions[0], dict) and versions[0].get('id') is not None:
        return versions[0]['id']
    for candidate in (detail_data.get('bizy_model_version_id'), detail_data.get('version_id')):
        if candidate not in (None, '', [], {}):
            return candidate
    fallback = fallback_model or {}
    fallback_versions = fallback.get('versions') or []
    if fallback_versions and isinstance(fallback_versions[0], dict) and fallback_versions[0].get('id') is not None:
        return fallback_versions[0]['id']
    return None


def resolve_remote_execution_target(api_key: str, detail_result: dict[str, Any] | None, webapp_detail: dict[str, Any] | None, version_detail: dict[str, Any] | None, *, fallback_model: dict[str, Any] | None=None) -> dict[str, Any]:
    webapp_data = api.extract_result_data(webapp_detail)
    if not is_workflow_identity(detail_result, fallback_model=fallback_model):
        supported = bool(webapp_data.get('id'))
        resolved_from = None
        if not supported:
            fallback_id = resolve_execution_webapp_id(detail_result, version_detail, fallback_model=fallback_model)
            if fallback_id is not None:
                retry = api.fetch_remote_webapp_detail(api_key, fallback_id)
                retry_data = api.extract_result_data(retry)
                if retry_data.get('id'):
                    webapp_detail = retry
                    webapp_data = retry_data
                    supported = True
                    resolved_from = str(fallback_id)
        target = {'supported': supported, 'mode': 'direct_webapp' if supported else 'missing_webapp_mapping', 'reason': None if supported else 'missing_webapp_mapping', 'webapp_detail': webapp_detail or {}, 'web_app_id': webapp_data.get('id'), 'resolved_from': resolved_from, 'support_scope': {'info': True, 'parameter_card': True, 'execute': supported}, 'message': None if supported else build_missing_execution_mapping_message(), 'feedback_channel': None}
        return target
    ref_ids = collect_workflow_ref_ids(detail_result, webapp_detail, version_detail)
    candidate_ids: list[str] = []
    for candidate in [ref_ids.get('ref_bizy_model_id'), ref_ids.get('ref_web_app_id')]:
        if candidate in (None, '', [], {}):
            continue
        candidate_text = str(candidate)
        if candidate_text not in candidate_ids:
            candidate_ids.append(candidate_text)
    for candidate in candidate_ids:
        resolved = api.fetch_remote_webapp_detail(api_key, candidate)
        resolved_data = api.extract_result_data(resolved)
        if resolved_data.get('id'):
            return {'supported': True, 'mode': 'workflow_ref_app', 'reason': None, 'webapp_detail': resolved, 'web_app_id': resolved_data.get('id'), 'ref_bizy_model_id': ref_ids.get('ref_bizy_model_id'), 'ref_web_app_id': ref_ids.get('ref_web_app_id') or resolved_data.get('id'), 'resolved_from': candidate, 'support_scope': {'info': True, 'parameter_card': True, 'execute': True}, 'message': build_workflow_ref_app_ready_message(), 'feedback_channel': None}
    return {'supported': False, 'mode': 'workflow_info_only', 'reason': 'workflow_without_ref_app', 'webapp_detail': {}, 'web_app_id': None, 'ref_bizy_model_id': ref_ids.get('ref_bizy_model_id'), 'ref_web_app_id': ref_ids.get('ref_web_app_id'), 'support_scope': {'info': True, 'parameter_card': True, 'execute': False}, 'message': build_workflow_info_only_message(), 'feedback_channel': None}

def preflight_remote_app_run(api_key: str, bizy_model_id: str | int) -> dict[str, Any]:
    detail_attempt = api.fetch_remote_detail(api_key, bizy_model_id)
    original_detail = api.unwrap_result_payload(detail_attempt) if detail_attempt.get('ok') else None
    webapp_detail_attempt = api.fetch_remote_webapp_detail(api_key, bizy_model_id)
    webapp_data = api.extract_result_data(webapp_detail_attempt)
    prefer_webapp = should_prefer_webapp_identity(original_detail, webapp_detail_attempt)
    id_collision = detect_model_webapp_collision(original_detail, webapp_detail_attempt) if prefer_webapp else None
    fallback_model = None
    if prefer_webapp:
        version_id = webapp_data.get('id')
        version_detail = api.fetch_remote_version_detail(api_key, version_id) if version_id is not None else {}
        effective_detail = build_webapp_app_detail(bizy_model_id, webapp_detail_attempt, version_detail)
    else:
        detail = original_detail
        detail_data = api.extract_result_data(detail)
        if not api.result_is_ok(detail_attempt) or not detail_data.get('versions'):
            fallback_model = api.find_remote_model_by_id(bizy_model_id, remote_source='community')
            if fallback_model is None:
                fallback_model = api.find_remote_model_by_id(bizy_model_id, remote_source='official')
        versions = detail_data.get('versions') or (fallback_model or {}).get('versions') or []
        version_id = None
        if versions and isinstance(versions[0], dict):
            version_id = versions[0].get('id')
        if version_id is None:
            version_id = detail_data.get('bizy_model_version_id') or detail_data.get('version_id')
        version_detail = api.fetch_remote_version_detail(api_key, version_id) if version_id is not None else {}
        effective_detail = detail
    workflow = api.fetch_remote_workflow(api_key, version_id) if version_id is not None else {}
    if not api.extract_result_data(workflow):
        workflow = api.fetch_remote_workflow_from_url(webapp_data.get('web_app_workflow_url'))
    execution_target = resolve_remote_execution_target(api_key, effective_detail, webapp_detail_attempt, version_detail, fallback_model=fallback_model)
    effective_webapp_detail = execution_target.get('webapp_detail') or webapp_detail_attempt
    resolved_contract = contract.resolve_remote_input_contract(execution_target=execution_target, webapp_detail=effective_webapp_detail, workflow=workflow)
    summary = build_remote_info_summary(bizy_model_id=str(bizy_model_id), detail_result=effective_detail, webapp_detail=effective_webapp_detail, fallback_model=fallback_model, version_detail=version_detail, workflow=workflow, execution_target=execution_target, resolved_contract=resolved_contract)
    return {
        'bizy_model_id': str(bizy_model_id),
        'version_id': version_id,
        'fallback_model': fallback_model,
        'detail': effective_detail,
        'raw_detail': original_detail,
        'id_collision': id_collision,
        'webapp_detail': effective_webapp_detail,
        'version_detail': version_detail,
        'workflow': workflow,
        'execution_target': execution_target,
        'resolved_contract': resolved_contract,
        'summary': summary,
    }

def collect_workflow_summary(workflow: dict[str, Any]) -> dict[str, Any]:
    nodes = workflow.get('nodes', []) if isinstance(workflow, dict) else []
    node_types: dict[str, int] = {}
    image_inputs = 0
    audio_inputs = 0
    video_inputs = 0
    prompt_like_nodes: list[str] = []
    save_like_nodes: list[str] = []
    widget_candidates: list[dict[str, Any]] = []
    preferred_param_names = {'prompt', 'text', 'seed', 'steps', 'cfg', 'strength', 'width', 'height', 'aspect_ratio', 'size', 'duration', 'model', 'images', 'image', 'audio', 'video'}
    noise_node_keywords = ['save', 'preview']
    noise_value_markers = ['comfyui']
    for node in nodes:
        node_type = str(node.get('type') or 'Unknown')
        node_types[node_type] = node_types.get(node_type, 0) + 1
        lowered = node_type.lower()
        if 'loadimage' in lowered:
            image_inputs += 1
        if 'audio' in lowered and ('load' in lowered or 'input' in lowered):
            audio_inputs += 1
        if 'video' in lowered and ('load' in lowered or 'input' in lowered):
            video_inputs += 1
        if any((x in lowered for x in ['prompt', 'text', 'banana', 'qwen', 'gemini', 'flux', 'wan'])):
            if node_type not in prompt_like_nodes:
                prompt_like_nodes.append(node_type)
        if any((x in lowered for x in noise_node_keywords)):
            if node_type not in save_like_nodes:
                save_like_nodes.append(node_type)
        widget_values = node.get('widgets_values')
        inputs = node.get('inputs') or []
        outputs = node.get('outputs') or []
        output_names = [str(o.get('name') or '') for o in outputs]
        if isinstance(widget_values, list):
            for (idx, value) in enumerate(widget_values):
                widget_name = None
                if idx < len(inputs):
                    widget_name = inputs[idx].get('name') or inputs[idx].get('label')
                if not widget_name and idx < len(output_names):
                    widget_name = output_names[idx]
                widget_name = str(widget_name or f'widget_{idx}')
                if not isinstance(value, (str, int, float, bool)) or str(value) == '':
                    continue
                widget_candidates.append({'node_id': node.get('id'), 'node_type': node_type, 'name': widget_name, 'value': value, 'confidence': 'confirmed_from_resolved_workflow'})
    top_node_types = sorted(node_types.items(), key=lambda kv: (-kv[1], kv[0]))[:12]
    key_parameters = []
    seen_param_keys: set[tuple[str, str]] = set()
    for item in widget_candidates:
        name_low = str(item['name']).lower()
        node_low = str(item['node_type']).lower()
        value_low = str(item['value']).lower()
        if any((k in node_low for k in noise_node_keywords)):
            continue
        if any((marker == value_low for marker in noise_value_markers)):
            continue
        looks_key = name_low in preferred_param_names or any((k in name_low for k in ['prompt', 'seed', 'ratio', 'size', 'width', 'height', 'steps', 'cfg', 'strength', 'duration', 'model'])) or ('image' in name_low and 'load' not in node_low) or ('audio' in name_low and 'load' not in node_low) or ('video' in name_low and 'load' not in node_low)
        if not looks_key:
            continue
        dedupe = (str(item['node_type']), str(item['name']))
        if dedupe in seen_param_keys:
            continue
        seen_param_keys.add(dedupe)
        key_parameters.append(item)
        if len(key_parameters) >= 12:
            break
    return {'node_count': len(nodes), 'top_node_types': [{'type': k, 'count': v} for (k, v) in top_node_types], 'detected_inputs': {'image_like_loaders': image_inputs, 'audio_like_loaders': audio_inputs, 'video_like_loaders': video_inputs}, 'prompt_like_nodes': prompt_like_nodes[:8], 'save_like_nodes': save_like_nodes[:8], 'key_parameters': key_parameters, 'confidence': {'node_shape': 'confirmed_from_resolved_workflow', 'key_parameters': 'heuristic_from_resolved_workflow'}}


def build_brief_summary(identity: dict[str, Any], capability: dict[str, Any], human_summary: dict[str, Any]) -> str:
    name = identity.get('name') or identity.get('bizy_model_id') or 'unknown app'
    task = capability.get('task_type') or 'unknown_task'
    base_model = capability.get('base_model_hint') or identity.get('base_model')
    input_hint = human_summary.get('input_hint', {})
    image_count = input_hint.get('images')
    brief_parts = [str(name)]
    task_map = {'multi_image_edit_or_fusion': 'multi-image edit/fusion', 'image_to_image': 'image to image', 'text_to_image_or_general_workflow': 'text to image / general workflow', 'audio_conditioned_generation': 'audio-conditioned generation', 'video_or_animation': 'video/animation'}
    brief_parts.append(task_map.get(str(task), str(task)))
    if isinstance(image_count, int) and image_count > 0:
        brief_parts.append(f'{image_count} explicit image input(s)')
    elif image_count == 0 and task == 'text_to_image_or_general_workflow':
        brief_parts.append('no explicit image input')
    if base_model:
        brief_parts.append(f'base model: {base_model}')
    param_map = {str(item.get('name')): item.get('value') for item in human_summary.get('important_params', [])}
    if param_map.get('aspect_ratio'):
        brief_parts.append(f"aspect ratio {param_map['aspect_ratio']}")
    if param_map.get('image_size'):
        brief_parts.append(f"size {param_map['image_size']}")
    return ', '.join(brief_parts)

def get_remote_contract_binding_keys(contract_data: dict[str, Any], logical_name: str) -> list[str]:
    return contract.get_remote_contract_binding_keys(contract_data, logical_name)

def build_remote_executable_draft(*, bizy_model_id: str, detail_result: dict[str, Any] | None, webapp_detail: dict[str, Any] | None, fallback_model: dict[str, Any] | None, version_detail: dict[str, Any] | None, workflow: dict[str, Any] | None, execution_target: dict[str, Any] | None=None, resolved_contract: dict[str, Any] | None=None) -> dict[str, Any]:
    execution = execution_target or {}
    runtime_webapp_detail = execution.get('webapp_detail') or webapp_detail or {}
    webapp_detail_data = api.extract_result_data(runtime_webapp_detail)
    workflow_data = api.extract_result_data(workflow)
    input_hints = contract.collect_required_input_hints(workflow_data)
    resolved = resolved_contract or contract.resolve_remote_input_contract(execution_target=execution, webapp_detail=webapp_detail, workflow=workflow)
    required_inputs = list(resolved.get('required_inputs') or [])
    hidden_media_slots = collect_hidden_remote_media_slots(webapp_detail_data) if webapp_detail_data else {}
    existing_required_types = {str(item.get('type')) for item in required_inputs}
    for media_type in ['image', 'audio', 'video']:
        if media_type in existing_required_types:
            continue
        hidden_count = len(hidden_media_slots.get(media_type, []))
        if hidden_count > 0:
            required_inputs.append({'type': media_type, 'count': hidden_count, 'required': True})
    if execution and (not execution.get('supported')):
        return {'required_inputs': required_inputs, 'candidate_fields': resolved.get('candidate_fields') or input_hints.get('candidate_fields', []), 'resolved_contract': resolved, 'status': 'info_only', 'support_scope': execution.get('support_scope'), 'message': execution.get('message')}
    return {'required_inputs': required_inputs, 'candidate_fields': resolved.get('candidate_fields') or input_hints.get('candidate_fields', []), 'resolved_contract': resolved, 'status': 'draft_from_detail_version_workflow', 'execution_mode': execution.get('mode') or 'direct_webapp', 'execution_web_app_id': webapp_detail_data.get('id')}

def build_remote_info_summary(*, bizy_model_id: str, detail_result: dict[str, Any] | None, webapp_detail: dict[str, Any] | None, fallback_model: dict[str, Any] | None, version_detail: dict[str, Any] | None, workflow: dict[str, Any] | None, execution_target: dict[str, Any] | None=None, resolved_contract: dict[str, Any] | None=None) -> dict[str, Any]:
    version_data = api.extract_result_data(version_detail)
    workflow_data = api.extract_result_data(workflow) or workflow
    workflow_summary = collect_workflow_summary(workflow_data or {}) if workflow_data else {}
    capability = {}
    detail_data = api.extract_result_data(detail_result)
    webapp_detail_data = api.extract_result_data(webapp_detail)
    fallback = fallback_model or {}
    execution = execution_target or {}
    resolved = resolved_contract or contract.resolve_remote_input_contract(execution_target=execution, webapp_detail=webapp_detail, workflow=workflow)
    id_role = detail_data.get('id_role')
    identity = {
        'input_id': bizy_model_id,
        'id_role': id_role,
        'bizy_model_id': None if id_role == 'app_version' else bizy_model_id,
        'bizy_model_version_id': version_data.get('id') or detail_data.get('bizy_model_version_id') or webapp_detail_data.get('id'),
        'web_app_id': webapp_detail_data.get('id'),
        'execution_web_app_id': execution.get('web_app_id'),
        'version_id': version_data.get('id') or detail_data.get('bizy_model_version_id') or (fallback.get('versions', [{}])[0].get('id') if fallback.get('versions') else None) or (webapp_detail_data.get('id') if id_role == 'app_version' else None),
        'name': detail_data.get('name') or webapp_detail_data.get('name') or fallback.get('name') or version_data.get('name'),
        'type': detail_data.get('type') or fallback.get('type'),
        'base_model': version_data.get('base_model') or webapp_detail_data.get('base_model') or (fallback.get('versions', [{}])[0].get('base_model') if fallback.get('versions') else None),
        'intro': version_data.get('intro') or webapp_detail_data.get('intro'),
        'sign': version_data.get('sign') or (fallback.get('versions', [{}])[0].get('sign') if fallback.get('versions') else None),
        'path': version_data.get('path') or (fallback.get('versions', [{}])[0].get('file_name') if fallback.get('versions') else None),
        'draft_id': version_data.get('draft_id') or (fallback.get('versions', [{}])[0].get('draft_id') if fallback.get('versions') else None),
        'public': version_data.get('public'),
        'available': version_data.get('available'),
    }
    specialized_parameters = []
    important_params = specialized_parameters or [{'name': item.get('name'), 'value': item.get('value'), 'node_type': item.get('node_type'), 'confidence': item.get('confidence')} for item in workflow_summary.get('key_parameters', [])[:8] if str(item.get('name') or '').lower() not in {'prompt', 'text', 'example_prompt'}]
    important_params = [item for item in important_params if str(item.get('name') or '').lower() not in {'prompt', 'text', 'example_prompt'}]
    human_summary = {'task_guess': capability.get('task_type'), 'input_profile': capability.get('input_profile') or {}, 'input_hint': {'images': workflow_summary.get('detected_inputs', {}).get('image_like_loaders'), 'audios': workflow_summary.get('detected_inputs', {}).get('audio_like_loaders'), 'videos': workflow_summary.get('detected_inputs', {}).get('video_like_loaders')}, 'likely_nodes': [item.get('type') for item in workflow_summary.get('top_node_types', [])[:5]], 'important_params': important_params}
    brief = build_brief_summary(identity, capability, human_summary)
    executable_draft = build_remote_executable_draft(bizy_model_id=bizy_model_id, detail_result=detail_result, webapp_detail=webapp_detail, fallback_model=fallback_model, version_detail=version_detail, workflow=workflow, execution_target=execution, resolved_contract=resolved)
    execution_support = {'supported': bool(execution.get('support_scope', {}).get('execute', execution.get('supported'))), 'mode': execution.get('mode') or 'direct_webapp', 'support_scope': execution.get('support_scope') or {'info': True, 'parameter_card': True, 'execute': True}, 'ref_bizy_model_id': execution.get('ref_bizy_model_id'), 'ref_web_app_id': execution.get('ref_web_app_id'), 'message': execution.get('message')}
    return {'identity': identity, 'capability': capability, 'brief': brief, 'workflow_summary': workflow_summary, 'human_summary': human_summary, 'resolved_contract': resolved, 'execution_support': execution_support, 'executable_draft': executable_draft}

def remote_identity_kind(identity: dict[str, Any]) -> str:
    kind = common.normalized_text(identity.get('type'))
    if kind in {'workflow', 'application'}:
        return kind
    if identity.get('web_app_id') or identity.get('execution_web_app_id'):
        return 'application'
    if identity.get('base_model'):
        return 'workflow'
    return 'unknown'

def remote_identity_label(identity: dict[str, Any]) -> str:
    return {'workflow': 'Workflow', 'application': 'App'}.get(remote_identity_kind(identity), 'Object')

def remote_identity_label_zh(identity: dict[str, Any]) -> str:
    return {'workflow': 'Workflow', 'application': 'AI app'}.get(remote_identity_kind(identity), 'Object (type not labeled by the platform)')

MEDIA_KINDS = ('image', 'audio', 'video')
FLAG_FIELDS = (('seed', 'seed'), ('random_seed', 'seed'), ('steps', 'steps'), ('duration', 'duration'), ('width', 'width'), ('height', 'height'), ('aspect_ratio', 'aspect_ratio'), ('resolution', 'resolution'), ('model_name', 'model_name'))
INT_FLAGS = {'seed', 'steps', 'duration', 'width', 'height'}
RANDOM_SEED_SOURCES = {'--random-seed', 'empty seed field'}

def app_input_nodes(webapp_detail_data: dict[str, Any] | None, resolved_contract: dict[str, Any] | None=None) -> list[dict[str, Any]]:
    nodes = (webapp_detail_data or {}).get('input_nodes') or [field.get('raw_node') or {} for field in (resolved_contract or {}).get('fields') or []]
    return [node for node in nodes if node.get('variable_name')]

def short_value(value: Any, limit: int=80) -> str:
    text = ' '.join(str(value).split())
    return text if len(text) <= limit else text[:limit - 1] + '…'

def resolve_param_key(nodes: list[dict[str, Any]], key: str) -> list[str]:
    low = key.strip().lower()
    keys = [str(node['variable_name']) for node in nodes]
    exact = [item for item in keys if item.lower() == low]
    return exact or [str(node['variable_name']) for node in nodes if low in {str(node.get('field_name') or '').strip().lower(), str(node.get('field_label') or '').strip().lower()}]

def plan_app_inputs(nodes: list[dict[str, Any]], args: argparse.Namespace, media: dict[str, list[str]] | None=None) -> dict[str, Any]:
    media = media if media is not None else {kind: list(getattr(args, kind, None) or []) for kind in MEDIA_KINDS}
    rows = []
    for node in nodes:
        kind = contract.classify_remote_media_slot(node)
        rows.append({'key': str(node['variable_name']), 'node': node, 'media': kind, 'hidden_media': kind is not None and str(node.get('field_type') or '').lower() == 'hidden', 'value': node.get('field_value'), 'set_by': None})
    issues: list[dict[str, Any]] = []
    for kind in MEDIA_KINDS:
        slots = [row for row in rows if row['media'] == kind]
        files = list(media.get(kind) or [])
        for index, (row, value) in enumerate(zip(slots, files), start=1):
            row.update(value=value, set_by=f'--{kind} #{index}')
        if len(files) > len(slots):
            issues.append({'error': 'INVALID_PARAM', 'param': f'--{kind}', 'message': f'{len(files)} --{kind} file(s) given, but this app has {len(slots)} {kind} field(s): {", ".join(row["key"] for row in slots) or "none"}.', 'fields': [row['key'] for row in slots]})
    for row in rows:
        if row['set_by']:
            continue
        node = row['node']
        hit = match_remote_field_override(node.get('field_name'), args) or match_remote_field_override(node.get('field_label'), args)
        if hit:
            row['set_by'], row['value'] = hit
        elif contract.is_remote_seed_field(node.get('field_name'), node.get('field_label')) and not isinstance(row['value'], bool) and row['value'] in (None, '', 0, '0'):
            row.update(value=api.generate_seed(), set_by='empty seed field')
    prompt = getattr(args, 'prompt', None)
    if prompt:
        text_rows = [row for row in rows if contract.is_text_input_field(row['node'].get('field_type'))]
        if len(text_rows) == 1:
            text_rows[0].update(value=prompt, set_by='--prompt')
        else:
            text_fields = [{'key': row['key'], 'node_name': row['node'].get('node_name'), 'field_value': short_value(row['node'].get('field_value'))} for row in text_rows]
            message = f'This app has {len(text_rows)} text fields, so --prompt cannot tell which one to fill. Set each with --param <key>=<text>: ' + '; '.join(f'{item["key"]} ({item["node_name"]})' for item in text_fields) if text_rows else 'This app has no text field, so --prompt has nowhere to go. Drop --prompt, or set a field with --param <key>=<value>.'
            issues.append({'error': 'INVALID_PARAM', 'param': '--prompt', 'message': message, 'text_fields': text_fields})
    for item in getattr(args, 'param', None) or []:
        if '=' not in str(item):
            continue
        key, value = str(item).split('=', 1)
        key = key.strip()
        matches = resolve_param_key(nodes, key)
        if len(matches) == 1:
            next(row for row in rows if row['key'] == matches[0]).update(value=api.coerce_value(value), set_by='--param')
        elif matches:
            issues.append({'error': 'AMBIGUOUS_PARAM', 'param': key, 'message': f'Parameter {key!r} maps to several fields: {", ".join(matches)}; use the full key instead, e.g. --param "{matches[0]}=...".', 'candidates': matches})
        else:
            issues.append({'error': 'UNKNOWN_PARAM', 'param': key, 'message': f'Parameter {key!r} matches no input field of this app; valid keys: {", ".join(row["key"] for row in rows) or "none"}.', 'valid_keys': [row['key'] for row in rows]})
    return {'rows': rows, 'issues': issues}

def app_input_issues(nodes: list[dict[str, Any]], args: argparse.Namespace) -> list[dict[str, Any]]:
    issues = []
    for kind in MEDIA_KINDS:
        for path in getattr(args, kind, None) or []:
            if not Path(str(path)).is_file():
                reason = 'is a URL; download it first, or put the URL straight into the field with --param <key>=<url>' if '://' in str(path) else 'does not exist'
                issues.append({'error': 'FILE_NOT_FOUND', 'param': f'--{kind}', 'file': str(path), 'message': f'--{kind} needs a local file; {str(path)!r} {reason}.'})
    return issues + plan_app_inputs(nodes, args)['issues']

def field_options_text(node: dict[str, Any]) -> str:
    options = node.get('field_options')
    if isinstance(options, str):
        try:
            options = json.loads(options)
        except ValueError:
            return ''
    if not isinstance(options, dict):
        return ''
    field_type = str(node.get('field_type') or '').lower()
    if field_type == 'number':
        bounds = [f'{name} {options[name]}' for name in ('min', 'max', 'step', 'precision') if options.get(name) is not None]
        return 'range: ' + ', '.join(bounds) if bounds else ''
    values = options.get('values')
    if isinstance(values, list) and values and field_type != 'hidden':
        return 'options: ' + ' / '.join(f'`{value}`' for value in values)
    return ''

def format_app_field_line(row: dict[str, Any]) -> str:
    node = row['node']
    if row['set_by'] in RANDOM_SEED_SOURCES:
        value = 'random, drawn at submit'
    else:
        value = f"`{short_value(row['value'])}`" if row['value'] not in (None, '') else '(empty)'
    if row['set_by']:
        value += f" (set by {row['set_by']})"
    elif row['hidden_media'] and row['value'] not in (None, ''):
        value += f" (on-site demo {row['media']}; a run needs your own file via --{row['media']})"
    parts = [f"`{row['key']}`", str(node.get('node_name') or '-'), str(node.get('field_label') or '-'), str(node.get('field_type') or '-'), value]
    options = field_options_text(node)
    if options:
        parts.append(options)
    return '- ' + ' | '.join(parts)

def build_remote_prefilled_card(summary: dict[str, Any], args: argparse.Namespace, *, input_kind: str | None=None, original_object_id: str | None=None, resolved_object_id: str | None=None, draft_resolution: dict[str, Any] | None=None, webapp_detail_data: dict[str, Any] | None=None, price: dict[str, Any] | None=None) -> str:
    identity = summary.get('identity') or {}
    execution_support = summary.get('execution_support') or {}
    draft = summary.get('executable_draft') or {}
    supported = bool(execution_support.get('supported'))
    resolved_contract = summary.get('resolved_contract') or draft.get('resolved_contract') or {}
    name = identity.get('name') or f"BizyAir {remote_identity_label(identity)} {resolved_object_id or original_object_id or ''}".strip()
    lines = [f'🧾 **{name} — confirmation card**']
    if supported:
        lines.append('I have prefilled everything confirmable from this request; please check it.')
    else:
        lines.append('I gathered what could be confirmed this round into one card; for this kind of object we currently stop at the parameter layer and do not submit a run.')
    lines.append('')
    lines.append(f'- **Object**: {name}')
    if price is not None:
        lines.append(run_report.price_line(price))
    lines.append(f'- **Type**: {remote_identity_label_zh(identity)}')
    display_object_id = resolved_object_id
    identity_version_id = identity.get('version_id') or identity.get('bizy_model_version_id')
    if str(identity.get('type') or '') == 'Application' and identity_version_id not in (None, ''):
        display_object_id = str(identity_version_id)
    if display_object_id:
        lines.append(f'- **ID**: `{display_object_id}`')
    if resolved_object_id and display_object_id and str(resolved_object_id) != str(display_object_id):
        lines.append(f'- **Input ID**: `{resolved_object_id}` (model hub asset ID; execution/page use the version ID above)')
    if input_kind == 'workflow_link' and draft_resolution and draft_resolution.get('matched') and original_object_id and resolved_object_id and (original_object_id != resolved_object_id):
        lines.append(f'- **Page restore**: workflow page ID `{original_object_id}` resolved to public object `{resolved_object_id}`')
    collision = summary.get('id_collision')
    if collision:
        lines.append(f"- **ID collision**: `{collision.get('requested_id')}` is both this app version and a model hub asset (`{(collision.get('model') or {}).get('name')}`); this card is the app. To see the asset, run `model-detail {collision.get('requested_id')}`.")
    status_text = '✅ ready to run' if supported else '⚠️ currently stops at the info/parameter layer; not executed directly'
    lines.append(f'- **Current status**: {status_text}')
    lines.append('- **Billing confirmation**: credits are charged only on submit; one confirmation submits once. If you are not happy with the result, check the outputs first and do not rerun automatically; a rerun needs a new confirmation.')
    plan = plan_app_inputs(app_input_nodes(webapp_detail_data, resolved_contract), args)
    lines.append('')
    lines.append(f"### Input fields ({len(plan['rows'])})")
    if plan['rows']:
        lines.append('Each line: `--param` key | node name | field label | type | value. Change any field with `--param <key>=<value>`.')
    else:
        lines.append('This app lists no input fields.')
    lines.extend(format_app_field_line(row) for row in plan['rows'])
    landed = {row['set_by'] for row in plan['rows']}
    for attr, _ in FLAG_FIELDS:
        flag = '--' + attr.replace('_', '-')
        if getattr(args, attr, None) not in (None, False) and flag not in landed:
            lines.append(f'- ⚠️ `{flag}` matched no field by name, so it is not applied.')
    lines.extend(f"- ⚠️ {issue['message']}" for issue in plan['issues'])
    lines.append('')
    if supported:
        lines.append('Nothing was submitted. To submit, run `run` with the same target and options plus `--confirm-run`.')
    else:
        lines.append('For this kind of object I am stopping at the parameter layer; if you want to push further, I can help complete this card.')
    return '\n'.join(lines)

def resolve_info_target(target: str) -> dict[str, Any]:
    raw = str(target or '').strip()
    if not raw:
        return {'ok': False, 'error': 'EMPTY_INFO_TARGET', 'message': 'Please provide a BizyAir app/workflow link or numeric id'}
    if raw.isdigit():
        return {'ok': True, 'input_kind': 'raw_id', 'input_value': raw, 'resolved_object_id': raw}
    normalized = raw
    if '://' not in normalized and any(normalized.startswith(h + '/') for h in BIZYAIR_INFO_HOSTS):
        normalized = f'https://{normalized}'
    parsed = urllib.parse.urlparse(normalized)
    if not parsed.scheme or not parsed.netloc:
        trailing_digits = re.search('(\\d+)(?:/)?$', raw)
        if trailing_digits:
            resolved = trailing_digits.group(1)
            return {'ok': True, 'input_kind': 'path_like_id', 'input_value': raw, 'resolved_object_id': resolved}
        return {'ok': False, 'error': 'UNSUPPORTED_INFO_TARGET', 'message': 'Unsupported info target format', 'input_value': raw}
    host = parsed.netloc.lower().split(':', 1)[0]
    if host not in BIZYAIR_INFO_HOSTS:
        return {'ok': False, 'error': 'UNSUPPORTED_INFO_HOST', 'message': f'Only BizyAir links are supported for --info-from-link (hosts: {", ".join(sorted(BIZYAIR_INFO_HOSTS))})', 'input_value': raw, 'host': host}
    segments = [seg for seg in (parsed.path or '').split('/') if seg]
    if len(segments) >= 2 and segments[0] == 'creation' and segments[1].isdigit():
        return {'ok': False, 'error': 'UNSUPPORTED_INFO_TARGET', 'input_kind': 'creation_link', 'input_value': raw, 'normalized_url': normalized, 'resolved_object_id': segments[1], 'message': 'This is a work link from the work gallery, not an AI app / Workflow; use gallery-detail to view works.'}
    query = urllib.parse.parse_qs(parsed.query or '')
    query_id = (query.get('id') or [None])[0]
    if len(segments) >= 3 and segments[0] == 'community' and (segments[1] == 'app') and segments[2].isdigit():
        return {'ok': True, 'input_kind': 'app_link', 'input_value': raw, 'normalized_url': normalized, 'resolved_object_id': segments[2]}
    if segments and segments[0] == 'comfy-ui' and query_id and str(query_id).isdigit():
        return {'ok': True, 'input_kind': 'workflow_link', 'input_value': raw, 'normalized_url': normalized, 'resolved_object_id': str(query_id)}
    if query_id and str(query_id).isdigit():
        return {'ok': True, 'input_kind': 'bizyair_link_with_query_id', 'input_value': raw, 'normalized_url': normalized, 'resolved_object_id': str(query_id)}
    for segment in reversed(segments):
        if segment.isdigit():
            return {'ok': True, 'input_kind': 'bizyair_link_with_path_id', 'input_value': raw, 'normalized_url': normalized, 'resolved_object_id': segment}
    return {'ok': False, 'error': 'INFO_TARGET_ID_NOT_FOUND', 'message': 'Could not extract a BizyAir object id from the provided link', 'input_value': raw}

def webapp_is_application(webapp_detail: dict[str, Any] | None) -> bool:
    data = api.extract_result_data(webapp_detail)
    if not data.get('id'):
        return False
    return bool(data.get('name') or data.get('input_nodes'))


def build_webapp_app_detail(requested_id: str | int, webapp_detail: dict[str, Any] | None,
                            version_detail: dict[str, Any] | None=None) -> dict[str, Any]:
    webapp = api.extract_result_data(webapp_detail)
    version = api.extract_result_data(version_detail)
    version_id = webapp.get('id')
    version_entry = {
        'id': version_id,
        'name': webapp.get('name'),
        'base_model': webapp.get('base_model') or version.get('base_model'),
        'sign': version.get('sign'),
        'path': version.get('path') or version.get('file_name'),
        'public': version.get('public'),
        'available': version.get('available'),
        'version': version.get('version') or version.get('version_name'),
        'ref_bizy_model_id': webapp.get('ref_bizy_model_id') or version.get('ref_bizy_model_id'),
        'ref_web_app_id': webapp.get('ref_web_app_id') or version.get('ref_web_app_id'),
    }
    return {
        'ok': True,
        'status': 200,
        'data': {
            'code': 20000,
            'message': 'Ok',
            'status': True,
            'data': {
                'id': requested_id,
                'bizy_model_id': None,
                'bizy_model_version_id': version_id,
                'id_role': 'app_version',
                'name': webapp.get('name'),
                'type': 'Application',
                'base_model': webapp.get('base_model') or version.get('base_model'),
                'ref_bizy_model_id': webapp.get('ref_bizy_model_id') or version.get('ref_bizy_model_id'),
                'versions': [version_entry] if version_id not in (None, '') else [],
            },
        },
    }


def detect_model_webapp_collision(detail_result: dict[str, Any] | None,
                                  webapp_detail: dict[str, Any] | None) -> dict[str, Any] | None:
    model = api.extract_result_data(detail_result)
    webapp = api.extract_result_data(webapp_detail)
    if not model.get('id') or not webapp.get('id'):
        return None
    return {
        'requested_id': str(model.get('id')),
        'model': {'id': model.get('id'), 'name': model.get('name'), 'type': model.get('type')},
        'webapp': {'id': webapp.get('id'), 'name': webapp.get('name')},
        'resolution': 'webapp_app_version',
        'hint': 'This numeric ID is both a model hub object and an app version ID; info/run/prefill resolve it as an app page first. To look up the model hub object, use model-detail.',
    }


def should_prefer_webapp_identity(detail_result: dict[str, Any] | None,
                                  webapp_detail: dict[str, Any] | None) -> bool:
    if not webapp_is_application(webapp_detail):
        return False
    model = api.extract_result_data(detail_result)
    return str(model.get('type') or '').strip().lower() != 'workflow'


def build_remote_info_output(app_id: str, *, api_key_arg: str | None=None, include_workflow: bool=False) -> dict[str, Any]:
    api_key = api.require_api_key(api_key_arg)
    if not api_key:
        print(json.dumps({'error': 'NO_REMOTE_CREDENTIAL', 'message': 'Remote detail/info requires api key', 'supported_inputs': {'api_key': f'--api-key / BIZYAIR_API_KEY / {common.config_display_path()} -> credentials.api_key'}}, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
    webapp_detail_attempt = api.fetch_remote_webapp_detail(api_key, app_id)
    webapp_data = api.extract_result_data(webapp_detail_attempt)
    detail_attempt = api.safe_request_json('GET', f'{BIZY_MODEL_DETAIL_URL}/{app_id}/detail', api_key)
    original_detail = api.unwrap_result_payload(detail_attempt) if detail_attempt.get('ok') else None
    prefer_webapp = should_prefer_webapp_identity(original_detail, webapp_detail_attempt)
    id_collision = detect_model_webapp_collision(original_detail, webapp_detail_attempt) if prefer_webapp else None
    fallback_model = None
    id_diagnosis = None
    if prefer_webapp:
        version_id = webapp_data.get('id')
        version_detail = api.fetch_remote_version_detail(api_key, version_id) if version_id is not None else None
        effective_detail = build_webapp_app_detail(app_id, webapp_detail_attempt, version_detail)
    else:
        detail = original_detail
        if not detail_attempt.get('ok'):
            fallback_model = api.find_remote_model_by_id(app_id, remote_source='community')
            if fallback_model is None:
                fallback_model = api.find_remote_model_by_id(app_id, remote_source='official')
            id_diagnosis = api.diagnose_remote_numeric_id(api_key, app_id)
        versions: list[dict[str, Any]] = []
        if isinstance(detail, dict):
            versions = api.extract_result_data(detail).get('versions', []) or []
        elif fallback_model:
            versions = fallback_model.get('versions', []) or []
        version_id = versions[0].get('id') if versions else None
        version_detail = api.fetch_remote_version_detail(api_key, version_id) if version_id is not None else None
        effective_detail = detail
    workflow_raw = api.fetch_remote_workflow(api_key, version_id) if include_workflow and version_id is not None else None
    if include_workflow and (not api.extract_result_data(workflow_raw)):
        workflow_raw = api.fetch_remote_workflow_from_url(api.extract_result_data(webapp_detail_attempt).get('web_app_workflow_url'))
    workflow = api.extract_result_data(workflow_raw) or workflow_raw
    execution_target = resolve_remote_execution_target(api_key, effective_detail, webapp_detail_attempt, version_detail, fallback_model=fallback_model)
    effective_webapp_detail = execution_target.get('webapp_detail') or webapp_detail_attempt
    resolved_contract = contract.resolve_remote_input_contract(execution_target=execution_target, webapp_detail=effective_webapp_detail, workflow=workflow)
    summary = build_remote_info_summary(bizy_model_id=str(app_id), detail_result=effective_detail, webapp_detail=effective_webapp_detail, fallback_model=fallback_model, version_detail=version_detail, workflow=workflow, execution_target=execution_target, resolved_contract=resolved_contract)
    summary['id_collision'] = id_collision
    summary['workflow_summary_included'] = bool(include_workflow)
    if not include_workflow:
        summary['workflow_summary_status'] = 'not_requested'
    out: dict[str, Any] = {
        'source': 'remote',
        'auth_mode': 'api_key_only',
        'summary': summary,
        'raw': {
            'detail': original_detail if detail_attempt.get('ok') else None,
            'detail_error': None if detail_attempt.get('ok') else {'status': detail_attempt.get('status'), 'error': detail_attempt.get('error')},
            'effective_detail_source': 'webapp_app_detail' if prefer_webapp else 'model_detail',
            'id_collision': id_collision,
            'id_diagnosis': id_diagnosis,
            'webapp_detail': api.unwrap_result_payload(effective_webapp_detail) if api.result_is_ok(effective_webapp_detail) else None,
            'webapp_detail_error': None if not isinstance(webapp_detail_attempt, dict) or webapp_detail_attempt.get('ok') else {'status': webapp_detail_attempt.get('status'), 'error': webapp_detail_attempt.get('error')},
            'fallback_model': fallback_model,
            'version_detail': version_detail,
            'execution_target': execution_target,
            'resolved_contract': resolved_contract,
        },
    }
    if include_workflow:
        out['raw']['resolved_workflow'] = workflow_raw
    return out

def resolve_remote_prefill_target(target: str, *, api_key_arg: str | None=None) -> dict[str, Any]:
    resolved = resolve_info_target(target)
    if not resolved.get('ok'):
        return resolved
    if resolved.get('input_kind') == 'workflow_link':
        return {'ok': False, 'error': 'WORKFLOW_LINK_NOT_SUPPORTED', 'input_kind': 'workflow_link', 'input_value': resolved.get('input_value'), 'draft_id': resolved.get('resolved_object_id'), 'message': common.WORKFLOW_LINK_NOT_SUPPORTED_MESSAGE}
    original_object_id = str(resolved['resolved_object_id'])
    final_object_id = original_object_id
    return {'ok': True, 'input_kind': resolved.get('input_kind'), 'input_value': resolved.get('input_value'), 'normalized_url': resolved.get('normalized_url'), 'original_object_id': original_object_id, 'resolved_object_id': final_object_id, 'draft_resolution': None}

def match_remote_field_override(field_name: Any, args: argparse.Namespace) -> tuple[str, Any] | None:
    if not str(field_name or '').strip():
        return None
    for attr, logical in FLAG_FIELDS:
        value = getattr(args, attr, None)
        if value is None or value is False or not contract.is_remote_logical_field(logical, field_name):
            continue
        flag = '--' + attr.replace('_', '-')
        if attr == 'random_seed':
            return flag, api.generate_seed()
        return flag, int(value) if attr in INT_FLAGS else value
    return None

def collect_hidden_remote_media_slots(webapp_detail_data: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    result: dict[str, list[dict[str, Any]]] = {'image': [], 'audio': [], 'video': []}
    for node in webapp_detail_data.get('input_nodes', []) or []:
        media_type = contract.classify_remote_media_slot(node)
        if not media_type:
            continue
        if str(node.get('field_type') or '').lower() != 'hidden':
            continue
        if node.get('field_value') in (None, '', [], {}):
            continue
        result[media_type].append(node)
    return result

def collect_raw_param_override_keys(args: argparse.Namespace) -> set[str]:
    keys: set[str] = set()
    for item in getattr(args, 'param', None) or []:
        if '=' not in item:
            continue
        (key, _) = item.split('=', 1)
        normalized = str(key).strip().lower()
        if normalized:
            keys.add(normalized)
    return keys

def summarize_missing_remote_media(preflight: dict[str, Any], args: argparse.Namespace, uploaded_urls: list[str] | None=None, uploaded_audios: list[str] | None=None, uploaded_videos: list[str] | None=None) -> dict[str, Any]:
    execution_target = preflight.get('execution_target') or {}
    runtime_webapp_detail = execution_target.get('webapp_detail') or preflight.get('webapp_detail')
    webapp_detail_data = api.extract_result_data(runtime_webapp_detail)
    resolved_contract = preflight.get('resolved_contract') or {}
    hidden_slots = collect_hidden_remote_media_slots(webapp_detail_data) if webapp_detail_data else {'image': [], 'audio': [], 'video': []}
    contract_media_slots = (resolved_contract.get('bindings') or {}).get('media_slots') or {}
    override_keys = collect_raw_param_override_keys(args)
    generic_override_counts = {'image': int(any((k in override_keys for k in {'image', 'images'}))), 'audio': int(any((k in override_keys for k in {'audio', 'audios'}))), 'video': int(any((k in override_keys for k in {'video', 'videos'})))}
    provided_counts = {'image': len(uploaded_urls or []), 'audio': len(uploaded_audios or []), 'video': len(uploaded_videos or [])}
    missing: dict[str, Any] = {}
    for media_type in ['image', 'audio', 'video']:
        slots = list(hidden_slots.get(media_type, []) or [])
        contract_slots = list(contract_media_slots.get(media_type, []) or [])
        exact_override_count = 0
        for node in slots:
            variable_name = str(node.get('variable_name') or '').strip().lower()
            if variable_name and variable_name in override_keys:
                exact_override_count += 1
        total_provided = provided_counts.get(media_type, 0) + exact_override_count + generic_override_counts.get(media_type, 0)
        required_count = max(len(slots), len(contract_slots))
        if required_count > total_provided:
            missing[media_type] = {'required': required_count, 'provided': total_provided, 'missing': required_count - total_provided, 'variables': [str(node.get('variable_name') or '') for node in slots] or contract_slots}
    return missing
