"""Explicit model-facing projection at an existing MCP client boundary."""
from __future__ import annotations

from typing import Any
from .core import CompiledPolicy, ContractError, project_payload
from .batch import (_expected_registry, _identifier, project_batch_payload,
                    project_responses_payload, project_anthropic_payload, project_bedrock_payload,
                    project_chat_completions_payload)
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
    if type(max_input_bytes) is not int or max_input_bytes < 1:
        raise ContractError("max_input_bytes must be a positive integer")
    extracted = _mcp_source(result, source)
    options = {"max_bytes": max_bytes, "encoding": encoding, "max_tokens": max_tokens}
    if "source" in extracted:
        return project_payload(extracted["source"], policy, **options)
    return project_json_payload(extracted["source_json"], policy,
                                max_input_bytes=max_input_bytes, **options)


def _mcp_source(result, source):
    # Preserve the raw text until the shared strict decoder sees it.
    if type(source) is not str or source not in ("structured", "text"):
        raise ContractError("MCP source must be explicitly structured or text")
    if type(result) is not dict or set(result) - {"content", "structuredContent", "isError", "_meta", "resultType"}:
        raise ContractError("expected a supported MCP tool result object")
    if result.get("resultType", "complete") != "complete":
        raise ContractError("MCP result is not a completed tool result")
    if result.get("isError", False) is not False:
        raise ContractError("MCP result reports an error or invalid error flag")
    content = result.get("content")
    if type(content) is not list:
        raise ContractError("MCP result must contain a content list")
    if source == "structured":
        if "structuredContent" not in result:
            raise ContractError("MCP structuredContent is required")
        return {"source": result["structuredContent"]}
    if "structuredContent" in result:
        raise ContractError("MCP text mode requires no structuredContent")
    if len(content) != 1:
        raise ContractError("MCP text mode requires exactly one content block")
    block = content[0]
    if (type(block) is not dict or block.get("type") != "text"
            or set(block) - {"type", "text", "annotations", "_meta"} or type(block.get("text")) is not str):
        raise ContractError("MCP text mode requires a JSON text block")
    return {"source_json": block["text"]}


def project_mcp_batch_payload(calls: list[dict[str, Any]],
                              policies: dict[str, dict[str, Any] | CompiledPolicy],
                              *, sources: dict[str, str],
                              expected_calls: list[dict[str, str]],
                              format: str = "generic",
                              max_bytes: int | None = None,
                              encoding: str | None = None,
                              max_tokens: int | None = None,
                              max_calls: int = 100,
                              max_input_bytes: int = DEFAULT_MAX_INPUT_BYTES) -> bytes:
    """Project one complete, independently scoped batch of MCP results.

    Each envelope contains exactly call_id, tool, and result (protocol dict).
    The authorized caller maps each original provider call ID/name to the
    actual MCP response; IDs aren't inferred from outputs. Select one trusted
    representation per registered tool through sources. After complete call
    coverage preflight, reuse the ordinary strict batch projection and its
    aggregate text byte cap, then emit generic, responses, anthropic,
    bedrock or chat-completions JSON. Output budgets include literal provider message framing,
    not actual provider tokens/billing. No model or MCP invocation, raw
    fallback, partial message or automatic conversion of execution errors.
    Already-decoded structured results need upstream transport limits.
    """
    adapters = {"generic": project_batch_payload, "responses": project_responses_payload,
                "anthropic": project_anthropic_payload, "bedrock": project_bedrock_payload,
                "chat-completions": project_chat_completions_payload}
    if type(format) is not str or format not in adapters:
        raise ContractError("unsupported MCP batch output format")
    expected = _expected_registry(expected_calls, max_calls)
    if type(calls) is not list or not calls or len(calls) > max_calls:
        raise ContractError("calls must be a nonempty list within max_calls")
    if type(policies) is not dict or not policies or type(sources) is not dict or set(sources) != set(policies):
        raise ContractError("MCP sources must match the trusted tool registry")
    for name, source in sources.items():
        _identifier(name)
        if type(source) is not str or source not in ("structured", "text"):
            raise ContractError("MCP source must be explicitly structured or text")
    seen = set()
    for call in calls:
        if type(call) is not dict or set(call) != {"call_id", "tool", "result"}:
            raise ContractError("invalid MCP batch call envelope")
        call_id, tool = _identifier(call["call_id"]), _identifier(call["tool"])
        if call_id in seen or expected.get(call_id) != tool or tool not in policies:
            raise ContractError("MCP result does not match a unique expected call")
        seen.add(call_id)
    if seen != set(expected):
        raise ContractError("MCP results do not cover every expected call")

    normalized = [{"call_id": call["call_id"], "tool": call["tool"],
                   **_mcp_source(call["result"], sources[call["tool"]])} for call in calls]
    return adapters[format](normalized, policies, expected_calls=expected_calls,
                            max_bytes=max_bytes, encoding=encoding, max_tokens=max_tokens,
                            max_calls=max_calls, max_input_bytes=max_input_bytes)
