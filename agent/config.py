from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from agent.models import CommandDefinition, PromptBlock, PromptsDefinition


def _load_yaml_text(inline_yaml: str | None, fallback_path: str) -> dict[str, Any]:
    if inline_yaml and inline_yaml.strip():
        data = yaml.safe_load(inline_yaml) or {}
    else:
        data = yaml.safe_load(Path(fallback_path).read_text()) or {}
    if not isinstance(data, dict):
        raise ValueError("YAML root must be a mapping.")
    return data


def load_commands(inline_yaml: str | None, fallback_path: str) -> list[CommandDefinition]:
    raw = _load_yaml_text(inline_yaml, fallback_path)
    items = raw.get("commands", [])
    if not isinstance(items, list) or not items:
        raise ValueError("commands.yaml must contain a non-empty 'commands' list.")
    return [CommandDefinition.model_validate(item) for item in items]


def load_prompts(inline_yaml: str | None, fallback_path: str) -> PromptsDefinition:
    raw = _load_yaml_text(inline_yaml, fallback_path)
    prompt_root = raw.get("prompts", raw)
    if not isinstance(prompt_root, dict):
        raise ValueError("prompts.yaml must contain a 'prompts' mapping or root mapping.")
    default_block = PromptBlock.model_validate(prompt_root.get("default", {}))
    by_command_raw = prompt_root.get("by_command", {})
    if not isinstance(by_command_raw, dict):
        raise ValueError("'by_command' must be a mapping of command ids to prompt blocks.")
    by_command = {
        command_id: PromptBlock.model_validate(block)
        for command_id, block in by_command_raw.items()
    }
    return PromptsDefinition(default=default_block, by_command=by_command)
