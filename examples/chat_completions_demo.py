"""Two complete function-tool results through an offline Chat Completions SDK."""
from __future__ import annotations

import argparse
import json
import sys

from toolslice import (BudgetExceeded, ContractError, expected_calls_from_turn,
                       project_chat_completions_payload)
from .batch_demo import fixture, fixture_expected_calls


def origin_fixture():
    # Independently defined, synthetic completed assistant turn. Never infer
    # scope from results or authorize model-suggested calls merely by parsing.
    return {"id": "chatcmpl_fixture", "object": "chat.completion", "created": 0,
            "model": "offline-fixture", "choices": [{"index": 0,
                "finish_reason": "tool_calls", "logprobs": None,
                "message": {"role": "assistant", "content": None, "tool_calls": [
                    {"id": call["call_id"], "type": "function",
                     "function": {"name": call["tool"], "arguments": "{}"}}
                    for call in fixture_expected_calls()
                ]}}]}


def offline_request(calls, policies, *, max_bytes=None, max_tokens=None,
                    encoding=None, max_input_bytes=10_000_000):
    """Use actual SDK serialization, but only an in-memory mock transport."""
    from openai.types.chat import ChatCompletion
    origin = ChatCompletion.model_validate(origin_fixture())
    decoded = origin.model_dump(mode="json", exclude_none=True)
    scope = expected_calls_from_turn(decoded, format="chat-completions")
    payload = project_chat_completions_payload(
        calls, policies, expected_calls=scope, max_bytes=max_bytes,
        encoding=encoding, max_tokens=max_tokens, max_input_bytes=max_input_bytes)
    return offline_send(decoded["choices"][0]["message"], json.loads(payload))


def offline_send(assistant, tools):
    import httpx2
    from openai import OpenAI
    requests = []

    def capture(request):
        if request.url.host != "example.invalid" or request.url.path != "/v1/chat/completions":
            raise AssertionError("unexpected request destination")
        requests.append(json.loads(request.content))
        return httpx2.Response(200, json={"id": "chatcmpl_result", "created": 0,
            "object": "chat.completion", "model": "offline-fixture",
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": "Fixture only."}}]})

    with httpx2.Client(transport=httpx2.MockTransport(capture), trust_env=False) as http:
        with OpenAI(api_key="offline-demo-not-a-real-key", base_url="https://example.invalid/v1",
                    http_client=http, max_retries=0) as client:
            client.chat.completions.create(model="offline-fixture", messages=[
                {"role": "user", "content": "List issues and earthquake events."},
                assistant, *tools], store=False)
    if len(requests) != 1:
        raise AssertionError("expected exactly one mocked SDK request")
    return requests[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-bytes", type=int)
    parser.add_argument("--max-tokens", type=int)
    parser.add_argument("--encoding")
    args = parser.parse_args()
    try:
        body = offline_request(*fixture(), max_bytes=args.max_bytes,
                               max_tokens=args.max_tokens, encoding=args.encoding)
    except BudgetExceeded:
        print("The complete continuation exceeded its budget.", file=sys.stderr)
        return 1
    except ContractError:
        print("The complete continuation failed its contract.", file=sys.stderr)
        return 2
    print(json.dumps(body, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
