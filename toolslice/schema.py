"""Generate a JSON Schema describing a projected tool result, not its raw input."""
from __future__ import annotations

from typing import Any
from .core import _policy, _validate_json


def _schema(node: dict[str, Any]) -> dict[str, Any]:
    kind = node["type"]
    result: dict[str, Any] = {"type": [kind, "null"] if node.get("nullable") and kind != "null" else kind}
    if kind == "object":
        optional = set(node.get("optional", []))
        result.update({
            "properties": {name: _schema(spec) for name, spec in node["fields"].items()},
            "required": [name for name in node["fields"] if name not in optional],
            "additionalProperties": False,
        })
    elif kind == "array":
        result["items"] = _schema(node["items"])
    return result


def output_schema(policy: dict[str, Any]) -> dict[str, Any]:
    """Describe emitted JSON values using Draft 2020-12 JSON Schema.

    All object nodes are closed; intentionally optional properties are not
    marked required. JSON Schema's mathematical integer semantics are broader
    than ToolSlice's Python int check. Provider-specific schema subsets may
    require further adaptation. Never install an arbitrary generated schema
    as a replacement for an existing incompatible tool contract.
    """
    _validate_json(policy)
    _policy(policy)
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", **_schema(policy)}
