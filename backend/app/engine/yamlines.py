"""Load YAML/JSON while remembering the source line of every mapping key.

The line map lets findings point at the exact line of an OpenAPI or event-schema
property (for example ``components.schemas.User.properties.user_id`` -> line 45).
"""
from __future__ import annotations

import json
from typing import Any

import yaml

Path = tuple[str | int, ...]


def _convert(node: yaml.Node, path: Path, lines: dict[Path, int]) -> Any:
    if isinstance(node, yaml.MappingNode):
        out: dict[Any, Any] = {}
        for key_node, value_node in node.value:
            key = key_node.value
            sub = path + (key,)
            lines[sub] = key_node.start_mark.line + 1
            out[key] = _convert(value_node, sub, lines)
        return out
    if isinstance(node, yaml.SequenceNode):
        items = []
        for i, child in enumerate(node.value):
            sub = path + (i,)
            lines[sub] = child.start_mark.line + 1
            items.append(_convert(child, sub, lines))
        return items
    # Scalars: let PyYAML resolve the type (int, bool, null, ...).
    return yaml.safe_load(yaml.serialize(node)) if node.tag != "tag:yaml.org,2002:str" else node.value


def load_with_lines(text: str) -> tuple[Any, dict[Path, int]]:
    """Parse YAML (JSON is valid YAML) and return ``(data, line_map)``.

    Never executes tags: only the safe loader's node graph is used.
    """
    lines: dict[Path, int] = {}
    try:
        node = yaml.compose(text, Loader=yaml.SafeLoader)
    except yaml.YAMLError:
        # Fall back to strict JSON for odd-but-valid JSON documents.
        return json.loads(text), lines
    if node is None:
        return None, lines
    return _convert(node, (), lines), lines
