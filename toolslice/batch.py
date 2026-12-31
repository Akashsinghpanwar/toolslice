"""Contract a complete set of already-fetched tool results as one payload."""
from __future__ import annotations

import re
from typing import Any
from .core import (BudgetExceeded, CompiledPolicy, ContractError, compile_policy,
                   encode, _enforce_tokens, _slice, _validate_budget_options,
                   _validate_json, _valid_text)
from .raw import DEFAULT_MAX_INPUT_BYTES, _decode_json

_FAILURE_TEXT = "Tool execution failed."


def _identifier(value):
    if type(value) is not str or not value.strip() or value.strip() != value:
        raise ContractError("tool and call identifiers must be nonempty trimmed strings")
    _valid_text(value)
    return value


def project_batch_payload(calls: list[dict[str, Any]],
                          policies: dict[str, dict[str, Any] | CompiledPolicy],
                          *, expected_calls: list[dict[str, str]] | None = None,
                          max_bytes: int | None = None,
                          encoding: str | None = None,
                          max_tokens: int | None = None,
                          max_calls: int = 100,
                          max_input_bytes: int = DEFAULT_MAX_INPUT_BYTES) -> bytes:
    """Contract all fetched results, preserving call identity and order.

    Calls have exactly call_id, tool and either source (parsed JSON) or
    source_json (raw UTF-8 JSON). Aggregate raw input bytes are capped;
    parsed sources are separately validated but do not count toward that cap.
    The application supplies
    the trusted per-tool registry, and has already authorized each tool
    invocation and its result destination. If supplied, expected_calls must
    be independent originating call IDs and names; require exact coverage
    before reading sources. Omitting it checks only the supplied results.
    This function never calls tools.
    The returned bytes encode [{call_id, tool, output}, ...] as one compact
    JSON document. Budgets apply to that literal document, not the provider's
    message framing or billing. On any failure, no partial payload is returned.
    """
    _validate_budget_options(max_bytes, encoding, max_tokens)
    projected = _project_calls(calls, policies, max_calls=max_calls,
                               max_input_bytes=max_input_bytes,
                               expected=_expected_registry(expected_calls, max_calls)
                               if expected_calls is not None else None)
    return _bounded_payload(projected, max_bytes=max_bytes, encoding=encoding,
                            max_tokens=max_tokens)


def project_responses_payload(calls: list[dict[str, Any]],
                              policies: dict[str, dict[str, Any] | CompiledPolicy],
                              *, expected_calls: list[dict[str, str]] | None = None,
                              max_bytes: int | None = None,
                              encoding: str | None = None,
                              max_tokens: int | None = None,
                              max_calls: int = 100,
                              max_input_bytes: int = DEFAULT_MAX_INPUT_BYTES) -> bytes:
    """Return a complete compact JSON array of Responses function outputs.

    Input calls use the same trusted, already-authorized contract as
    project_batch_payload. Each output is a JSON string linked by call_id;
    the budget counts the entire serialized input array including quoting,
    escaping, type and call_id fields. This is not a provider token or
    billing estimate. Decode the array with json.loads before SDK use.
    Supply expected_calls from the originating assistant response to verify
    exact call ID/name coverage. Without it, only supplied results are
    checked. No network calls; no partial output or fallback on failure.
    """
    _validate_budget_options(max_bytes, encoding, max_tokens)
    projected = _project_calls(calls, policies, max_calls=max_calls,
                               max_input_bytes=max_input_bytes,
                               expected=_expected_registry(expected_calls, max_calls)
                               if expected_calls is not None else None)
    items = [{"type": "function_call_output", "call_id": row["call_id"],
              "output": encode(row["output"]).decode("utf-8")} for row in projected]
    return _bounded_payload(items, max_bytes=max_bytes, encoding=encoding,
                            max_tokens=max_tokens)



def project_chat_completions_payload(calls: list[dict[str, Any]],
                                     policies: dict[str, dict[str, Any] | CompiledPolicy],
                                     *, expected_calls: list[dict[str, str]],
                                     max_bytes: int | None = None,
                                     encoding: str | None = None,
                                     max_tokens: int | None = None,
                                     max_calls: int = 100,
                                     max_input_bytes: int = DEFAULT_MAX_INPUT_BYTES) -> bytes:
    """Return a complete array of Chat Completions tool-role messages.

    Each result contains the original tool_call_id and a JSON string in
    content. Independent originating call scope is required. No partial
    continuation, tool execution, automatic error conversion or raw fallback.
    Append the decoded array after the corresponding assistant message;
    caller authorization and argument validation remain separate.
    Budgets cover this compact literal array, not the whole request or billing.
    """
    _validate_budget_options(max_bytes, encoding, max_tokens)
    expected = _expected_registry(expected_calls, max_calls)
    projected = _project_calls(calls, policies, max_calls=max_calls,
                               max_input_bytes=max_input_bytes, expected=expected)
    messages = [{"role": "tool", "tool_call_id": row["call_id"],
                 "content": encode(row["output"]).decode("utf-8")} for row in projected]
    return _bounded_payload(messages, max_bytes=max_bytes, encoding=encoding,
                            max_tokens=max_tokens)


def project_bedrock_payload(calls: list[dict[str, Any]],
                            policies: dict[str, dict[str, Any] | CompiledPolicy],
                            *, expected_calls: list[dict[str, str]] | None = None,
                            max_bytes: int | None = None,
                            encoding: str | None = None,
                            max_tokens: int | None = None,
                            max_calls: int = 100,
                            max_input_bytes: int = DEFAULT_MAX_INPUT_BYTES,
                            allow_tool_errors: bool = False) -> bytes:
    """Return one Bedrock Converse user message with all JSON tool results.

    The caller supplies already-authorized results linked to the same
    assistant turn. Every tool-use ID is preserved and must meet the
    Converse ID syntax. Only object/array roots are supported here; use
    a named object for scalar values. Budgets cover the complete compact
    message, not SDK HTTP serialization, model token usage or billing.
    Supply expected_calls from the originating assistant turn for exact
    coverage; without it, only supplied results are checked.
    Decode with json.loads and append to the conversation. No network
    calls, tool execution, partial output or error/raw fallback.
    Explicit application-marked failed=True records may be enabled with
    allow_tool_errors=True and complete independent expected_calls. Only
    use the resulting error status with models that support it (Amazon Nova
    and Claude 3/4); no exception text or raw output is accepted.
    """
    _validate_budget_options(max_bytes, encoding, max_tokens)
    _validate_error_mode(allow_tool_errors, expected_calls)
    projected = _project_calls(calls, policies, max_calls=max_calls,
                               max_input_bytes=max_input_bytes,
                               expected=_expected_registry(expected_calls, max_calls)
                               if expected_calls is not None else None,
                               allow_tool_errors=allow_tool_errors)
    blocks = []
    for row in projected:
        if not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,64}", row["call_id"]):
            raise ContractError("invalid Bedrock tool-use ID")
        if row.get("failed") is True:
            blocks.append({"toolResult": {"toolUseId": row["call_id"],
                                          "status": "error",
                                          "content": [{"text": _FAILURE_TEXT}]}})
            continue
        if type(row["output"]) not in (dict, list):
            raise ContractError("Bedrock JSON tool result must be an object or array")
        blocks.append({"toolResult": {"toolUseId": row["call_id"],
                                      "content": [{"json": row["output"]}]}})
    return _bounded_payload({"role": "user", "content": blocks},
                            max_bytes=max_bytes, encoding=encoding,
                            max_tokens=max_tokens)


def project_anthropic_payload(calls: list[dict[str, Any]],
                              policies: dict[str, dict[str, Any] | CompiledPolicy],
                              *, expected_calls: list[dict[str, str]],
                              max_bytes: int | None = None,
                              encoding: str | None = None,
                              max_tokens: int | None = None,
                              max_calls: int = 100,
                              max_input_bytes: int = DEFAULT_MAX_INPUT_BYTES,
                              allow_tool_errors: bool = False) -> bytes:
    """Return one Claude Messages user turn with complete client tool results.

    expected_calls must be the original assistant turn's client tool-use
    IDs and names, not reconstructed from results. Each row contains exactly
    call_id and tool. Reject missing, extra, duplicate or mismatched results
    before inspecting source content. This adapter handles synchronous custom
    client tool calls only, not server tools, computer/browser toolsets or
    async continuations. The caller authorizes
    calls/results and handles refusal separately. Budgets apply to the
    literal compact message, including escaped JSON text, not provider
    token usage or HTTP framing. No partial output or raw fallback.
    With explicit allow_tool_errors=True, application-marked failed=True
    records emit a fixed native error block, never an exception or raw data.
    Invalid success records or budget violations still refuse the whole turn.
    """
    _validate_budget_options(max_bytes, encoding, max_tokens)
    _validate_error_mode(allow_tool_errors, expected_calls)
    expected = _expected_registry(expected_calls, max_calls)
    projected = _project_calls(calls, policies, max_calls=max_calls,
                               max_input_bytes=max_input_bytes, expected=expected,
                               allow_tool_errors=allow_tool_errors)
    items = []
    for row in projected:
        item = {"type": "tool_result", "tool_use_id": row["call_id"]}
        if row.get("failed") is True:
            item.update(is_error=True, content=_FAILURE_TEXT)
        else:
            item["content"] = encode(row["output"]).decode("utf-8")
        items.append(item)
    return _bounded_payload({"role": "user", "content": items},
                            max_bytes=max_bytes, encoding=encoding,
                            max_tokens=max_tokens)


def _expected_registry(expected_calls, max_calls):
    if type(max_calls) is not int or max_calls < 1:
        raise ContractError("max_calls must be a positive integer")
    if type(expected_calls) is not list or not expected_calls or len(expected_calls) > max_calls:
        raise ContractError("expected_calls must be a nonempty list within max_calls")
    expected = {}
    for call in expected_calls:
        if type(call) is not dict or set(call) != {"call_id", "tool"}:
            raise ContractError("expected call must contain exactly call_id and tool")
        call_id, tool = _identifier(call["call_id"]), _identifier(call["tool"])
        if call_id in expected:
            raise ContractError("duplicate expected call ID")
        expected[call_id] = tool
    return expected


def _validate_error_mode(allow_tool_errors, expected_calls):
    if type(allow_tool_errors) is not bool:
        raise ContractError("allow_tool_errors must be boolean")
    if allow_tool_errors and expected_calls is None:
        raise ContractError("explicit tool errors require complete expected_calls")


def _project_calls(calls, policies, *, max_calls, max_input_bytes, expected=None,
                   allow_tool_errors=False):
    if type(max_input_bytes) is not int or max_input_bytes < 1:
        raise ContractError("max_input_bytes must be a positive integer")
    if type(max_calls) is not int or max_calls < 1:
        raise ContractError("max_calls must be a positive integer")
    if type(calls) is not list or not calls or len(calls) > max_calls:
        raise ContractError("calls must be a nonempty list within max_calls")
    if type(policies) is not dict or not policies:
        raise ContractError("policies must be a nonempty trusted tool registry")

    # Preflight entire registry and envelope metadata before inspecting results.
    registry = {_identifier(name): compile_policy(policy) for name, policy in policies.items()}
    seen = set()
    shapes = [{"call_id", "tool", "source"}, {"call_id", "tool", "source_json"}]
    if allow_tool_errors:
        shapes.append({"call_id", "tool", "failed"})
    for call in calls:
        if type(call) is not dict or set(call) not in shapes:
            raise ContractError("invalid tool result envelope" if allow_tool_errors else
                                "call must contain exactly call_id, tool and one of source or source_json")
        if "failed" in call and call["failed"] is not True:
            raise ContractError("failed must be literal true")
        call_id, tool = _identifier(call["call_id"]), _identifier(call["tool"])
        if call_id in seen:
            raise ContractError("duplicate tool call ID")
        seen.add(call_id)
        if tool not in registry:
            raise ContractError("tool has no trusted projection policy")
        if expected is not None and expected.get(call_id) != tool:
            raise ContractError("result does not match an expected tool call")
    if expected is not None and seen != set(expected):
        raise ContractError("results do not cover every expected tool call")

    # Measure all wire inputs before decoding or projecting any one result.
    # Raw strings and parsed JSON scalar strings have distinct fields.
    remaining = max_input_bytes
    wire_sources = {}
    for call in calls:
        if "source_json" not in call:
            continue
        raw = call["source_json"]
        if type(raw) not in (str, bytes):
            raise ContractError("source_json must be UTF-8 bytes or text")
        if len(raw) > remaining:
            raise ContractError("raw batch exceeds max_input_bytes")
        try:
            wire = raw.encode("utf-8") if type(raw) is str else raw
        except UnicodeError:
            raise ContractError("could not read valid UTF-8 JSON input") from None
        if len(wire) > remaining:
            raise ContractError("raw batch exceeds max_input_bytes")
        remaining -= len(wire)
        wire_sources[call["call_id"]] = wire

    projected = []
    for call in calls:
        if "failed" in call:
            projected.append({"call_id": call["call_id"], "tool": call["tool"], "failed": True})
            continue
        source = (call["source"] if "source" in call else
                  _decode_json(wire_sources[call["call_id"]], max_input_bytes))
        _validate_json(source)
        value = _slice(source, registry[call["tool"]]._root)
        projected.append({"call_id": call["call_id"], "tool": call["tool"], "output": value})
    return projected


def _bounded_payload(projected, *, max_bytes, encoding, max_tokens):
    try:
        payload = encode(projected)
    except (ValueError, UnicodeError):
        raise ContractError("invalid projected JSON") from None
    if max_bytes is not None and len(payload) > max_bytes:
        raise BudgetExceeded(f"selected batch requires {len(payload)} bytes; budget is {max_bytes}")
    if encoding is not None:
        from .tokenizer import count_output_tokens
        _enforce_tokens(count_output_tokens(payload, encoding), max_tokens)
    return payload
