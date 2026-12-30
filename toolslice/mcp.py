"""Explicit model-facing projection at an existing MCP client boundary."""
from __future__ import annotations

from typing import Any
from .core import CompiledPolicy, ContractError, project_payload
from .raw import DEFAULT_MAX_INPUT_BYTES, project_json_payload


def project_mcp_payload(result: dict[str, Any], policy: dict[str, Any] | CompiledPolicy, *,
                        source: str, max_bytes: int | None = None,
                        encoding: str | None = None, max_tokens: int | None = None,
                        max_input_bytes: int = DEFAULT_MAX_INPUT_BYTES) -> bytes:
    """Return selected JSON bytes from a decoded, completed MCP tool result.

    Pass the protocol-named dictionary (e.g. SDK model_dump(by_alias=True,
    exclude_none=True)). The trusted caller chooses one representation:
    structuredContent, or exactly one JSON text block without structured
    content. Never switch representations automatically or pass through
    execution errors, task handles, ancillary text, metadata or resources.
    Structured mode discards all other blocks; text mode rejects multiple
    blocks rather than silently selecting one. This is only a model-facing
    JSON projection, not a replacement MCP response or authorization check.
    The raw text limit applies to text JSON, not already-decoded structured
    objects. Output byte/token budgets apply to returned literal JSON.
    """
    if type(source) is not str or source not in ("structured", "text"):
        raise ContractError("MCP source must be explicitly structured or text")
    if type(max_input_bytes) is not int or max_input_bytes < 1:
        raise ContractError("max_input_bytes must be a positive integer")
    if type(result) is not dict or set(result) - {"content", "structuredContent", "isError", "_meta", "resultType"}:
        raise ContractError("expected a supported MCP tool result object")
    if result.get("resultType", "complete") != "complete":
        raise ContractError("MCP result is not a completed tool result")
    if result.get("isError", False) is not False:
        raise ContractError("MCP result reports an error or invalid error flag")
    content = result.get("content")
    if type(content) is not list:
        raise ContractError("MCP result must contain a content list")
    options = {"max_bytes": max_bytes, "encoding": encoding, "max_tokens": max_tokens}
    if source == "structured":
        if "structuredContent" not in result:
            raise ContractError("MCP structuredContent is required")
        return project_payload(result["structuredContent"], policy, **options)
    if "structuredContent" in result:
        raise ContractError("MCP text mode requires no structuredContent")
    if len(content) != 1:
        raise ContractError("MCP text mode requires exactly one content block")
    block = content[0]
    if (type(block) is not dict or block.get("type") != "text"
            or set(block) - {"type", "text", "annotations", "_meta"} or type(block.get("text")) is not str):
        raise ContractError("MCP text mode requires a JSON text block")
    return project_json_payload(block["text"], policy, max_input_bytes=max_input_bytes, **options)
