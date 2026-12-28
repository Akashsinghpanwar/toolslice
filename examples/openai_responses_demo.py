"""ToolSlice at the OpenAI Responses function-output boundary (offline demo)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import httpx2
from openai import OpenAI
from openai.types.responses import ResponseFunctionToolCall

from toolslice import ContractError, compile_policy, project_json_payload

HERE = Path(__file__).resolve().parent
TOOL_NAME = "list_issues"
ERROR_MESSAGE = "The tool result did not satisfy its contract."


def load_fixture():
    return tuple(json.loads((HERE / name).read_text(encoding="utf-8"))
                 for name in ("issues.json", "policy.json"))


def function_output(call: ResponseFunctionToolCall, raw, contract, *, max_tokens=310):
    """Build only the function_call_output item. Never use raw fallback.

    This read-only example accepts one known no-argument tool. Production
    dispatch must also enforce authorization and validate tool arguments.
    """
    if (call.type != "function_call" or call.name != TOOL_NAME or not call.call_id
            or call.status in ("in_progress", "incomplete")):
        raise ContractError("unexpected tool call")
    try:
        arguments = json.loads(call.arguments)
    except (ValueError, TypeError):
        raise ContractError("invalid tool arguments") from None
    if arguments != {}:
        raise ContractError("unexpected tool arguments")
    if type(raw) in (bytes, str):
        payload = project_json_payload(raw, contract, encoding="o200k_base", max_tokens=max_tokens)
    else:
        payload = contract.payload(raw, encoding="o200k_base", max_tokens=max_tokens)
    return {"type": "function_call_output", "call_id": call.call_id,
            "output": payload.decode("utf-8")}


def offline_request(raw, policy, *, max_tokens=310):
    """Exercise the actual SDK serializer; no network or real API key.

    The initial function call is a synthetic fixture, not model output.
    The transport captures the outbound request instead of sending it.
    """
    call = ResponseFunctionToolCall(
        type="function_call", id="fc_fixture", call_id="call_fixture",
        name=TOOL_NAME, arguments="{}", status="completed",
    )
    contract = compile_policy(policy)
    item = function_output(call, raw, contract, max_tokens=max_tokens)
    return offline_send([item])


def offline_send(items):
    """Capture already-validated continuation items using the actual SDK."""
    requests = []

    def capture(request: httpx2.Request) -> httpx2.Response:
        if request.url.host != "example.invalid" or request.url.path != "/v1/responses":
            raise AssertionError("unexpected request destination")
        requests.append(json.loads(request.content))
        # A minimal synthetic completed response; never imply a real model ran.
        return httpx2.Response(200, json={"id": "resp_fixture", "object": "response",
                                       "created_at": 0, "model": "offline-fixture",
                                       "status": "completed", "output": []})

    transport = httpx2.MockTransport(capture)
    with httpx2.Client(transport=transport, trust_env=False) as http_client:
        with OpenAI(api_key="offline-demo-not-a-real-key", base_url="https://example.invalid/v1",
                    http_client=http_client, max_retries=0) as client:
            # The previous response ID is the synthetic origin of the tool call.
            # In a live app, use the actual originating response state.
            client.responses.create(model="offline-fixture", previous_response_id="resp_origin_fixture",
                                    input=items, store=False)
    if len(requests) != 1:
        raise AssertionError("expected exactly one outbound SDK request")
    return requests[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-tokens", type=int, default=310)
    args = parser.parse_args()
    try:
        body = offline_request(*load_fixture(), max_tokens=args.max_tokens)
    except ContractError:
        print(ERROR_MESSAGE, file=sys.stderr)
        return 1
    print(json.dumps(body, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
