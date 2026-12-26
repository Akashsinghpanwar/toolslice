"""Generate a JSON Schema describing a projected tool result, not its raw input."""
from __future__ import annotations

from typing import Any
from .core import CompiledPolicy, _Node, compile_policy


def _schema(node: _Node) -> dict[str, Any]:
    kind = node.kind
    result: dict[str, Any] = {"type": [kind, "null"] if node.nullable and kind != "null" else kind}
    if kind == "object":
        result.update({
            "properties": {name: _schema(spec) for name, spec, _ in node.fields},
            "required": [name for name, _, required in node.fields if required],
            "additionalProperties": False,
        })
    elif kind == "array":
        result["items"] = _schema(node.items)
    return result


def output_schema(policy: dict[str, Any] | CompiledPolicy) -> dict[str, Any]:
    """Describe emitted JSON values using Draft 2020-12 JSON Schema.

    All object nodes are closed; intentionally optional properties are not
    marked required. JSON Schema's mathematical integer semantics are broader
    than ToolSlice's Python int check. Provider-specific schema subsets may
    require further adaptation. Never install an arbitrary generated schema
    as a replacement for an existing incompatible tool contract.
    """
    compiled = compile_policy(policy)
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", **_schema(compiled._root)}
