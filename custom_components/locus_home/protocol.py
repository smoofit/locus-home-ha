"""Product-independent MQTT envelope and validated command encoding."""

from __future__ import annotations

import json
from dataclasses import dataclass

from .device_mapping import Value


@dataclass(frozen=True, repr=False)
class NodeUpdate:
    node_id: int
    fields: dict[str, object]


def parse_updates(payload: bytes) -> tuple[NodeUpdate, ...]:
    """Decode the envelope; the authorized node's profile interprets its fields."""
    if not isinstance(payload, bytes) or len(payload) > 1024 * 1024:
        return ()
    try:
        groups = json.loads(payload)
    except (ValueError, RecursionError):
        return ()
    if not isinstance(groups, dict):
        return ()
    updates: list[NodeUpdate] = []
    for items in groups.values():
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            node_id = item.get("id")
            if type(node_id) is int and node_id > 0 and len(item) > 1:
                updates.append(NodeUpdate(node_id, item))
    return tuple(updates)


def _topic_level(value: str) -> str:
    if not isinstance(value, str) or not value or any(c in value for c in "/+#\x00"):
        raise ValueError("Invalid MQTT topic component")
    return value


def update_topic(root: str, username: str) -> str:
    return f"{_topic_level(root)}/s2c/{_topic_level(username)}/node"


def node_command(
    root: str, username: str, node_id: int, field: str, value: Value
) -> tuple[str, str]:
    """Serialize a command already validated against the node's product profile."""
    if type(node_id) is not int or node_id <= 0 or not field:
        raise ValueError("Invalid node command")
    return (
        f"{_topic_level(root)}/c2s/{_topic_level(username)}/node/{node_id}/set",
        json.dumps({field: value}, separators=(",", ":"), allow_nan=False),
    )
