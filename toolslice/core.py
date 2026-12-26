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


def _valid_text(value: str) -> None:
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ContractError("strings and object keys must be valid UTF-8 Unicode") from exc


def _validate_json(value: Any, depth: int = 0) -> None:
    if depth > 100:
        raise ContractError("JSON nesting exceeds 100")
    if type(value) is dict:
        for k, v in value.items():
            if type(k) is not str:
                raise ContractError("object keys must be strings")
            _valid_text(k)
            _validate_json(v, depth + 1)
    elif type(value) is list:
        for v in value:
            _validate_json(v, depth + 1)
    elif type(value) is str:
        _valid_text(value)
    elif value is None or type(value) in (int, bool):
        return
    elif type(value) is float and math.isfinite(value):
        return
    else:
        raise ContractError("input must contain only finite JSON values")


def _path(parent: str, child: str) -> str:
    return parent + "/" + child.replace("~", "~0").replace("/", "~1")


_TYPES = {"string", "integer", "number", "boolean", "null"}


@dataclass(frozen=True, slots=True)
class _Node:
    kind: str
    nullable: bool
    fields: tuple[tuple[str, _Node, bool], ...] = ()
    items: _Node | None = None


def _compile_node(node: Any, path: str = "", depth: int = 0) -> _Node:
    if depth > 100 or type(node) is not dict:
        raise ContractError(f"invalid policy node at {path or '/'}")
    kind = node.get("type")
    if type(kind) is not str:
        raise ContractError(f"missing policy type at {path or '/'}")
    nullable = node.get("nullable", False)
    if type(nullable) is not bool:
        raise ContractError(f"nullable must be boolean at {path or '/'}")
    allowed = {"type", "nullable"}
    compiled_fields = []
    items = None
    if kind == "object":
        allowed |= {"fields", "optional"}
        fields = node.get("fields")
        optional = node.get("optional", [])
        if type(fields) is not dict or not fields:
            raise ContractError(f"object requires nonempty fields at {path or '/'}")
        if (type(optional) is not list or any(type(k) is not str for k in optional)
                or len(set(optional)) != len(optional) or not set(optional) <= fields.keys()):
            raise ContractError(f"invalid optional fields at {path or '/'}")
        optional_names = set(optional)
        for name, spec in fields.items():
            if type(name) is not str:
                raise ContractError("policy field must be a string")
            compiled_fields.append((name, _compile_node(spec, _path(path, name), depth + 1),
                                    name not in optional_names))
    elif kind == "array":
        allowed.add("items")
        items = _compile_node(node.get("items"), _path(path, "*"), depth + 1)
    elif kind not in _TYPES:
        raise ContractError(f"unsupported policy type at {path or '/'}")
    if set(node) - allowed:
        raise ContractError(f"unknown policy keys at {path or '/'}")
    return _Node(kind, nullable, tuple(compiled_fields), items)


@dataclass(frozen=True, slots=True, init=False)
class CompiledPolicy:
    """Validated, immutable snapshot of a trusted developer policy."""

    _root: _Node

    def __init__(self, policy: dict[str, Any]):
        _validate_json(policy)
        object.__setattr__(self, "_root", _compile_node(policy))

    def project(self, source: Any, *, max_bytes: int | None = None,
                encoding: str | None = None, max_tokens: int | None = None) -> SliceResult:
        return project(source, self, max_bytes=max_bytes, encoding=encoding, max_tokens=max_tokens)

    def output_schema(self) -> dict[str, Any]:
        from .schema import output_schema
        return output_schema(self)


def compile_policy(policy: dict[str, Any] | CompiledPolicy) -> CompiledPolicy:
    """Validate once and reuse the same immutable field and type contract."""
    return policy if type(policy) is CompiledPolicy else CompiledPolicy(policy)


def _slice(source: Any, spec: _Node, path: str = "") -> Any:
    kind = spec.kind
    if source is None and (kind == "null" or spec.nullable):
        return None
    if kind == "object" and type(source) is dict:
        result = {}
        for key, child, required in spec.fields:
            if key not in source:
                if not required:
                    continue
                raise ContractError(f"required field missing at {_path(path, key)}")
            result[key] = _slice(source[key], child, _path(path, key))
        return result
    if kind == "array" and type(source) is list:
        return [_slice(value, spec.items, _path(path, str(i)))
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
    encoding: str | None = None
    source_tokens: int | None = None
    output_tokens: int | None = None

    @property
    def saved_bytes(self) -> int:
        return self.source_bytes - self.output_bytes

    @property
    def reduction_pct(self) -> float:
        return round(100 * self.saved_bytes / self.source_bytes, 2)

    def report(self) -> dict[str, Any]:
        report = {"source_bytes": self.source_bytes, "output_bytes": self.output_bytes,
                  "saved_bytes": self.saved_bytes, "reduction_pct": self.reduction_pct}
        if self.encoding is not None:
            report.update(encoding=self.encoding, source_tokens=self.source_tokens,
                          output_tokens=self.output_tokens,
                          saved_tokens=self.source_tokens - self.output_tokens)
        return report


def project(source: Any, policy: dict[str, Any] | CompiledPolicy, *,
            max_bytes: int | None = None, encoding: str | None = None,
            max_tokens: int | None = None) -> SliceResult:
    """Return only developer-selected fields; never coerce, truncate or skip rows.

    Raises ContractError on any missing required value or mismatched type,
    and BudgetExceeded if the complete result is too large. No raw fallback.
    """
    if max_bytes is not None and (type(max_bytes) is not int or max_bytes < 1):
        raise ContractError("max_bytes must be a positive integer")
    if encoding is not None and (type(encoding) is not str or not encoding.strip()):
        raise ContractError("encoding must be a nonempty tiktoken encoding name")
    if max_tokens is not None and (type(max_tokens) is not int or max_tokens < 1):
        raise ContractError("max_tokens must be a positive integer")
    if max_tokens is not None and encoding is None:
        raise ContractError("max_tokens requires an explicit encoding")
    _validate_json(source)
    compiled = compile_policy(policy)
    output = _slice(source, compiled._root)
    try:
        source_json, output_json = encode(source), encode(output)
        before, after = len(source_json), len(output_json)
    except (ValueError, UnicodeError) as exc:
        raise ContractError("input is not valid UTF-8 JSON") from exc
    if max_bytes is not None and after > max_bytes:
        raise BudgetExceeded(f"selected output requires {after} bytes; budget is {max_bytes}")
    if encoding is not None:
        from .tokenizer import count_tokens
        source_tokens, output_tokens = count_tokens(source_json, output_json, encoding)
        if max_tokens is not None and output_tokens > max_tokens:
            raise BudgetExceeded(f"selected output requires {output_tokens} tokens; budget is {max_tokens}")
        return SliceResult(output, before, after, encoding, source_tokens, output_tokens)
    return SliceResult(output, before, after)
