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


def policy_from_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Import the supported closed output-schema subset as a trusted policy.

    This is deliberately not a general JSON Schema compiler. Reject unknown
    constraints rather than silently weakening them; only title/description
    annotations may be dropped. The caller must authorize this output
    contract and its data independently. Mathematical JSON Schema integers
    remain broader than ToolSlice's strict Python integers.
    """
    from .core import ContractError, _TYPES, _path, _validate_json
    _validate_json(schema)

    def convert(node, path="", *, root=False):
        if type(node) is not dict:
            raise ContractError(f"expected schema object at {path or '/'}")
        allowed = {"type", "title", "description"}
        if root:
            allowed.add("$schema")
            if "$schema" in node and node["$schema"] != "https://json-schema.org/draft/2020-12/schema":
                raise ContractError("only Draft 2020-12 output schemas are supported")
        for annotation in ("title", "description"):
            if annotation in node and type(node[annotation]) is not str:
                raise ContractError(f"invalid schema annotation at {path or '/'}")
        kind = node.get("type")
        nullable = False
        if type(kind) is list:
            if (len(kind) != 2 or any(type(k) is not str for k in kind)
                    or kind.count("null") != 1):
                raise ContractError(f"only one supported type plus null is allowed at {path or '/'}")
            kind = next(k for k in kind if k != "null")
            nullable = True
        if type(kind) is not str or kind not in _TYPES | {"object", "array"}:
            raise ContractError(f"unsupported schema type at {path or '/'}")
        policy = {"type": kind}
        if nullable:
            policy["nullable"] = True
        if kind == "object":
            allowed |= {"properties", "required", "additionalProperties"}
            properties = node.get("properties")
            required = node.get("required", [])
            if type(properties) is not dict or not properties or node.get("additionalProperties") is not False:
                raise ContractError(f"schema object must have nonempty properties and additionalProperties:false at {path or '/'}")
            if (type(required) is not list or any(type(k) is not str for k in required)
                    or len(set(required)) != len(required) or not set(required) <= properties.keys()):
                raise ContractError(f"invalid required fields at {path or '/'}")
            policy["fields"] = {name: convert(child, _path(path, name))
                                for name, child in properties.items()}
            required_names = set(required)
            optional = [name for name in properties if name not in required_names]
            if optional:
                policy["optional"] = optional
        elif kind == "array":
            allowed.add("items")
            policy["items"] = convert(node.get("items"), _path(path, "*"))
        if set(node) - allowed:
            raise ContractError(f"unsupported schema keywords at {path or '/'}")
        return policy

    result = convert(schema, root=True)
    compile_policy(result)
    return result
