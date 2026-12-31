"""Extract client call identities from a completed provider assistant turn.

No provider SDK dependency; callers pass a decoded response/message (not
completed results). This is not authorization or tool-argument validation.
"""
from __future__ import annotations

import re
from typing import Any

from .batch import _expected_registry
from .core import ContractError


def expected_calls_from_turn(turn: dict[str, Any], *, format: str,
                             max_calls: int = 100) -> list[dict[str, str]]:
    """Return an independent ordered scope for a supported assistant turn.

    `chat-completions`: decoded single-choice nonstreaming ChatCompletion.
    `responses`: decoded OpenAI Responses response with `output` items.
    `anthropic`: decoded Claude Messages assistant message with `content`.
    `bedrock`: decoded Converse response with `output.message`.
    Non-call text/reasoning blocks are ignored; unrecognized or server-side
    tool blocks refuse the whole turn rather than silently omitting calls.
    Completion/stop status must be consistent with a complete
    client-tool turn. Only call identity is extracted; the application must
    establish turn completion, authorization, arguments and dispatch itself.
    """
    if type(turn) is not dict or type(format) is not str:
        raise ContractError("expected a provider assistant turn object")
    if type(max_calls) is not int or max_calls < 1:
        raise ContractError("max_calls must be a positive integer")
    if format == "chat-completions":
        # Do not combine distinct choices or infer that a stream is finished.
        choices = turn.get("choices")
        if (turn.get("object") != "chat.completion" or type(choices) is not list
                or len(choices) != 1 or type(choices[0]) is not dict
                or type(choices[0].get("index")) is not int
                or choices[0]["index"] != 0 or choices[0].get("finish_reason") != "tool_calls"):
            raise ContractError("Chat Completions requires one finished tool-call choice")
        message = choices[0].get("message")
        if (type(message) is not dict or message.get("role") != "assistant"
                or message.get("function_call") is not None or message.get("refusal") is not None):
            raise ContractError("unsupported Chat Completions assistant message")
        blocks = message.get("tool_calls")
    elif format == "responses":
        if turn.get("status") != "completed":
            raise ContractError("Responses turn is not complete")
        blocks = turn.get("output")
    elif format == "anthropic":
        if turn.get("role") != "assistant" or turn.get("stop_reason") != "tool_use":
            raise ContractError("Claude message did not stop for client tool use")
        blocks = turn.get("content")
    elif format == "bedrock":
        output = turn.get("output")
        message = output.get("message") if type(output) is dict else None
        if (turn.get("stopReason") != "tool_use" or type(message) is not dict
                or message.get("role") != "assistant"):
            raise ContractError("Converse response did not stop for client tool use")
        blocks = message.get("content")
    else:
        raise ContractError("unsupported assistant turn format")
    if type(blocks) is not list or not blocks:
        raise ContractError("assistant turn must contain a nonempty output or content list")
    scope = []
    for block in blocks:
        if type(block) is not dict:
            raise ContractError("invalid assistant turn block")
        if format == "chat-completions":
            function = block.get("function")
            if (block.get("type") != "function" or set(block) != {"id", "type", "function"}
                    or type(function) is not dict or set(function) != {"name", "arguments"}
                    or type(function["arguments"]) is not str):
                raise ContractError("unsupported or invalid Chat Completions function call")
            identity, name = block.get("id"), function["name"]
        elif format == "responses":
            kind = block.get("type")
            if kind in ("message", "reasoning"):
                continue
            if kind != "function_call":
                raise ContractError("unsupported Responses output block")
            if ("status" in block and block["status"] != "completed") or type(block.get("arguments")) is not str:
                raise ContractError("incomplete or invalid Responses function call")
            identity, name = block.get("call_id"), block.get("name")
        elif format == "anthropic":
            kind = block.get("type")
            if kind in ("text", "thinking", "redacted_thinking"):
                continue
            if kind != "tool_use":
                raise ContractError("unsupported Claude content block")
            if type(block.get("input")) is not dict:
                raise ContractError("invalid Claude client tool call")
            caller = block.get("caller")
            if caller is not None and (type(caller) is not dict or caller.get("type") != "direct"):
                raise ContractError("unsupported Claude tool caller")
            identity, name = block.get("id"), block.get("name")
        else:
            # Converse blocks are a tagged union; refuse ambiguous unions.
            if len(block) == 1 and any(k in block for k in ("text", "reasoningContent")):
                continue
            if set(block) != {"toolUse"} or type(block["toolUse"]) is not dict:
                raise ContractError("unsupported Bedrock content block")
            tool = block["toolUse"]
            if tool.get("type") is not None or type(tool.get("input")) is not dict:
                raise ContractError("unsupported or invalid Bedrock client tool call")
            identity, name = tool.get("toolUseId"), tool.get("name")
            if type(identity) is not str or not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,64}", identity):
                raise ContractError("invalid Bedrock tool-use ID")
        scope.append({"call_id": identity, "tool": name})
        if len(scope) > max_calls:
            raise ContractError("assistant turn exceeds max_calls")
    # Reuse the projection preflight: exact names/IDs, nonempty, unique, trimmed.
    _expected_registry(scope, max_calls)
    return scope
