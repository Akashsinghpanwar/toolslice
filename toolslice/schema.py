"""Generate a JSON Schema describing a projected tool result, not its raw input."""
from __future__ import annotations

from typing import Any
from .core import CompiledPolicy, _Node, compile_policy


def _schema(node: _Node) -> dict[str, Any]:
    kind = node.kind
    result: dict[str, Any] = {"type": [kind, "null"] if node.nullable and kind != "null" else kind}
    if node.enum is not None:
        result["enum"] = [*node.enum, None] if node.nullable else list(node.enum)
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
    if type(schema) is not dict:
        raise ContractError("expected root schema object")
    definitions = schema.get("$defs", {})
    if type(definitions) is not dict:
        raise ContractError("$defs must be an object")
    # Restrict to simple names and direct document-local references; no
    # remote resolution, anchors, nested resources, or recursive schemas.
    import re
    if any(not re.fullmatch(r"[A-Za-z0-9_.-]+", name) for name in definitions):
        raise ContractError("unsupported local definition name")
    used = set()
    visits = 0

    def convert(node, path="", *, root=False, active=(), depth=0):
        nonlocal visits
        visits += 1
        if visits > 4096 or depth > 40:
            raise ContractError("schema expansion exceeds supported limits")
        if type(node) is not dict:
            raise ContractError(f"expected schema object at {path or '/'}")
        allowed = {"type", "title", "description"}
        if root:
            allowed.update({"$schema", "$defs"})
            if "$schema" in node and node["$schema"] != "https://json-schema.org/draft/2020-12/schema":
                raise ContractError("only Draft 2020-12 output schemas are supported")
        for annotation in ("title", "description"):
            if annotation in node and type(node[annotation]) is not str:
                raise ContractError(f"invalid schema annotation at {path or '/'}")
        if "$ref" in node:
            if set(node) - (allowed | {"$ref"}) or "type" in node:
                raise ContractError(f"unsupported reference siblings at {path or '/'}")
            ref = node["$ref"]
            prefix = "#/$defs/"
            if type(ref) is not str or not ref.startswith(prefix) or ref[len(prefix):] not in definitions:
                raise ContractError(f"unsupported or unresolved local reference at {path or '/'}")
            name = ref[len(prefix):]
            if name in active:
                raise ContractError(f"recursive schema reference at {path or '/'}")
            used.add(name)
            return convert(definitions[name], path, active=(*active, name), depth=depth + 1)
        if "anyOf" in node:
            # Pydantic emits a two-branch union for required nullable fields.
            # Only an exact null branch plus a supported non-null branch
            # can be represented by our existing nullable flag.
            if "type" in node or set(node) - (allowed | {"anyOf"}):
                raise ContractError(f"unsupported anyOf siblings at {path or '/'}")
            branches = node["anyOf"]
            if type(branches) is not list or len(branches) != 2:
                raise ContractError(f"only two-branch nullable anyOf is supported at {path or '/'}")
            null_branches = [branch for branch in branches if branch == {"type": "null"}]
            if len(null_branches) != 1:
                raise ContractError(f"anyOf requires exactly one plain null branch at {path or '/'}")
            child = next(branch for branch in branches if branch != {"type": "null"})
            policy = convert(child, path, active=active, depth=depth + 1)
            if policy["type"] == "null" or policy.get("nullable"):
                raise ContractError(f"anyOf non-null branch must be one non-null type at {path or '/'}")
            return {**policy, "nullable": True}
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
        if kind == "string" and ("enum" in node or "const" in node):
            allowed |= {"enum", "const"}
            if "enum" in node and "const" in node:
                raise ContractError(f"cannot combine enum and const at {path or '/'}")
            values = node["enum"] if "enum" in node else [node["const"]]
            if (type(values) is not list or not values
                    or any(v is not None and type(v) is not str for v in values)
                    or len(set(values)) != len(values)
                    or (None in values) != nullable):
                raise ContractError(f"unsupported string enum/null constraint at {path or '/'}")
            strings = [v for v in values if v is not None]
            if not strings:
                raise ContractError(f"string enum needs at least one string at {path or '/'}")
            policy["enum"] = strings
        if kind == "object":
            allowed |= {"properties", "required", "additionalProperties"}
            properties = node.get("properties")
            required = node.get("required", [])
            if type(properties) is not dict or not properties or node.get("additionalProperties") is not False:
                raise ContractError(f"schema object must have nonempty properties and additionalProperties:false at {path or '/'}")
            if (type(required) is not list or any(type(k) is not str for k in required)
                    or len(set(required)) != len(required) or not set(required) <= properties.keys()):
                raise ContractError(f"invalid required fields at {path or '/'}")
            policy["fields"] = {name: convert(child, _path(path, name), active=active, depth=depth + 1)
                                for name, child in properties.items()}
            required_names = set(required)
            optional = [name for name in properties if name not in required_names]
            if optional:
                policy["optional"] = optional
        elif kind == "array":
            allowed.add("items")
            policy["items"] = convert(node.get("items"), _path(path, "*"), active=active, depth=depth + 1)
        if set(node) - allowed:
            raise ContractError(f"unsupported schema keywords at {path or '/'}")
        return policy

    result = convert(schema, root=True)
    if used != definitions.keys():
        raise ContractError("unused local definitions are not supported")
    compile_policy(result)
    return result
