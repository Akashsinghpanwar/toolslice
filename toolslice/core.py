"""Explicit, fail-closed JSON field projection for AI tool payloads."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import Any


class ContractError(ValueError):
    """The policy is invalid, or the source does not meet its contract."""


class BudgetExceeded(ContractError):
    """The complete selected output does not fit; nothing was truncated."""


def encode(value: Any) -> bytes:
    """Compact UTF-8 JSON; byte counts are not token or billing estimates."""
    return json.dumps(value, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def _validate_json(value: Any, depth: int = 0) -> None:
    if depth > 100:
        raise ContractError("JSON nesting exceeds 100")
    if type(value) is dict:
        for k, v in value.items():
            if type(k) is not str:
                raise ContractError("object keys must be strings")
            _validate_json(v, depth + 1)
    elif type(value) is list:
        for v in value:
            _validate_json(v, depth + 1)
    elif value is None or type(value) in (str, int, bool):
        return
    elif type(value) is float and math.isfinite(value):
        return
    else:
        raise ContractError("input must contain only finite JSON values")


def _path(parent: str, child: str) -> str:
    return parent + "/" + child.replace("~", "~0").replace("/", "~1")


_TYPES = {"string", "integer", "number", "boolean", "null"}


def _policy(node: Any, path: str = "", depth: int = 0) -> None:
    if depth > 100 or type(node) is not dict:
        raise ContractError(f"invalid policy node at {path or '/'}")
    kind = node.get("type")
    if type(kind) is not str:
        raise ContractError(f"missing policy type at {path or '/'}")
    nullable = node.get("nullable", False)
    if type(nullable) is not bool:
        raise ContractError(f"nullable must be boolean at {path or '/'}")
    allowed = {"type", "nullable"}
    if kind == "object":
        allowed |= {"fields", "optional"}
        fields = node.get("fields")
        optional = node.get("optional", [])
        if type(fields) is not dict or not fields:
            raise ContractError(f"object requires nonempty fields at {path or '/'}")
        if (type(optional) is not list or any(type(k) is not str for k in optional)
                or len(set(optional)) != len(optional) or not set(optional) <= fields.keys()):
            raise ContractError(f"invalid optional fields at {path or '/'}")
        for name, spec in fields.items():
            if type(name) is not str:
                raise ContractError("policy field must be a string")
            _policy(spec, _path(path, name), depth + 1)
    elif kind == "array":
        allowed.add("items")
        _policy(node.get("items"), _path(path, "*"), depth + 1)
    elif kind not in _TYPES:
        raise ContractError(f"unsupported policy type at {path or '/'}")
    if set(node) - allowed:
        raise ContractError(f"unknown policy keys at {path or '/'}")


def _slice(source: Any, spec: dict[str, Any], path: str = "") -> Any:
    kind = spec["type"]
    if source is None and (kind == "null" or spec.get("nullable", False)):
        return None
    if kind == "object" and type(source) is dict:
        result = {}
        optional = set(spec.get("optional", []))
        for key, child in spec["fields"].items():
            if key not in source:
                if key in optional:
                    continue
                raise ContractError(f"required field missing at {_path(path, key)}")
            result[key] = _slice(source[key], child, _path(path, key))
        return result
    if kind == "array" and type(source) is list:
        return [_slice(value, spec["items"], _path(path, str(i)))
                for i, value in enumerate(source)]
    if (kind == "string" and type(source) is str
            or kind == "integer" and type(source) is int
            or kind == "number" and type(source) in (int, float)
            or kind == "boolean" and type(source) is bool):
        return source
    raise ContractError(f"expected {kind} at {path or '/'}")


@dataclass(frozen=True)
class SliceResult:
    value: Any
    source_bytes: int
    output_bytes: int

    @property
    def saved_bytes(self) -> int:
        return self.source_bytes - self.output_bytes

    @property
    def reduction_pct(self) -> float:
        return round(100 * self.saved_bytes / self.source_bytes, 2)

    def report(self) -> dict[str, Any]:
        return {"source_bytes": self.source_bytes, "output_bytes": self.output_bytes,
                "saved_bytes": self.saved_bytes, "reduction_pct": self.reduction_pct}


def project(source: Any, policy: dict[str, Any], *, max_bytes: int | None = None) -> SliceResult:
    """Return only developer-selected fields; never coerce, truncate or skip rows.

    Raises ContractError on any missing required value or mismatched type,
    and BudgetExceeded if the complete result is too large. No raw fallback.
    """
    if max_bytes is not None and (type(max_bytes) is not int or max_bytes < 1):
        raise ContractError("max_bytes must be a positive integer")
    _validate_json(source)
    _validate_json(policy)
    _policy(policy)
    output = _slice(source, policy)
    try:
        before, after = len(encode(source)), len(encode(output))
    except (ValueError, UnicodeError) as exc:
        raise ContractError("input is not valid UTF-8 JSON") from exc
    if max_bytes is not None and after > max_bytes:
        raise BudgetExceeded(f"selected output requires {after} bytes; budget is {max_bytes}")
    return SliceResult(output, before, after)
