"""Compare closed projected-output contracts, not upstream input acceptance."""
from __future__ import annotations

from typing import Any

from .core import CompiledPolicy, _Node, _path, compile_policy


def _types(node: _Node) -> set[str]:
    # Python integer and float are intentionally distinct even at equal numbers.
    result = {"integer", "float"} if node.kind == "number" else {node.kind}
    return result | {"null"} if node.nullable else result


def _problems(candidate: _Node, consumer: _Node, path: str = "") -> list[dict[str, Any]]:
    issues = []
    unsupported = _types(candidate) - _types(consumer)
    if unsupported:
        issues.append({"path": path, "code": "TYPE_NOT_ACCEPTED", "types": sorted(unsupported)})
    if candidate.kind == consumer.kind == "string" and consumer.enum is not None:
        if candidate.enum is None or not set(candidate.enum) <= set(consumer.enum):
            issues.append({"path": path, "code": "ENUM_NOT_ACCEPTED"})
    if candidate.kind == consumer.kind == "object":
        produced = {name: (node, required) for name, node, required in candidate.fields}
        accepted = {name: (node, required) for name, node, required in consumer.fields}
        for name in sorted(produced.keys() - accepted.keys()):
            # Even an optional extra field could appear, and old objects are closed.
            issues.append({"path": _path(path, name), "code": "UNEXPECTED_FIELD"})
        for name, (_, required) in sorted(accepted.items()):
            if required and (name not in produced or not produced[name][1]):
                issues.append({"path": _path(path, name), "code": "REQUIRED_FIELD_NOT_GUARANTEED"})
        for name in sorted(produced.keys() & accepted.keys()):
            issues.extend(_problems(produced[name][0], accepted[name][0], _path(path, name)))
    elif candidate.kind == consumer.kind == "array":
        issues.extend(_problems(candidate.items, consumer.items, _path(path, "*")))
    return sorted(issues, key=lambda issue: (issue["path"], issue["code"]))


def compare_policies(old: dict[str, Any] | CompiledPolicy,
                     new: dict[str, Any] | CompiledPolicy) -> dict[str, Any]:
    """Check both directions of closed, strict projected-output shape and string-domain inclusion.

    old_accepts_new_outputs means every shape that the new policy can emit is
    accepted by the old closed consumer contract. The reverse checks whether
    old outputs are valid for a new consumer. Neither direction promises
    upstream input compatibility, semantic equivalence, or budget stability.
    """
    previous, proposed = compile_policy(old)._root, compile_policy(new)._root
    forward = _problems(proposed, previous)
    reverse = _problems(previous, proposed)
    return {"old_accepts_new_outputs": not forward, "new_accepts_old_outputs": not reverse,
            "old_consumer_issues": forward, "new_consumer_issues": reverse}
