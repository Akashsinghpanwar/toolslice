"""Decode untrusted JSON text before contracting a tool result."""
from __future__ import annotations

import json
from typing import Any

from .core import CompiledPolicy, ContractError, project_payload

DEFAULT_MAX_INPUT_BYTES = 10_000_000


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("duplicate JSON key")
        result[key] = value
    return result


def _nonfinite(_):
    raise ContractError("input must contain only finite JSON values")


def _decode_json(raw: str | bytes, max_input_bytes: int = DEFAULT_MAX_INPUT_BYTES) -> Any:
    if type(max_input_bytes) is not int or max_input_bytes < 1:
        raise ContractError("max_input_bytes must be a positive integer")
    if type(raw) not in (str, bytes):
        raise ContractError("raw JSON must be UTF-8 bytes or text")
    # Every UTF-8 code point occupies at least one byte. Avoid encoding an
    # obviously oversized text value just to measure its exact size.
    if len(raw) > max_input_bytes:
        raise ContractError("raw JSON exceeds max_input_bytes")
    try:
        wire = raw.encode("utf-8") if type(raw) is str else raw
        if len(wire) > max_input_bytes:
            raise ContractError("raw JSON exceeds max_input_bytes")
        return json.loads(wire.decode("utf-8"), object_pairs_hook=_unique,
                          parse_constant=_nonfinite)
    except ContractError:
        raise
    except (ValueError, RecursionError):
        # JSONDecodeError retains the original document. Do not expose its
        # contents in the public message or in the formatted traceback.
        raise ContractError("could not read valid UTF-8 JSON input") from None


def project_json_payload(raw: str | bytes, policy: dict[str, Any] | CompiledPolicy,
                         *, max_input_bytes: int = DEFAULT_MAX_INPUT_BYTES,
                         max_bytes: int | None = None, encoding: str | None = None,
                         max_tokens: int | None = None) -> bytes:
    """Project raw JSON before a permissive parser can erase duplicate keys.

    Limits incoming UTF-8 bytes, rejects duplicate keys at any depth, and
    applies the ordinary complete-source validation and output budgets.
    The source is already materialized; this is not a streaming HTTP limit.
    Returns only the contracted bytes, never original text or a partial result.
    """
    source = _decode_json(raw, max_input_bytes)
    return project_payload(source, policy, max_bytes=max_bytes, encoding=encoding,
                           max_tokens=max_tokens)
