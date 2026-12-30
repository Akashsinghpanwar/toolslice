"""Offline Bedrock Converse continuation through the actual Botocore client."""
from __future__ import annotations

import argparse
import json
import sys
from unittest.mock import patch

from toolslice import expected_calls_from_turn, ContractError, encode, project_bedrock_payload
from toolslice.tokenizer import count_output_tokens
from .batch_demo import fixture, fixture_expected_calls


class _Captured(Exception):
    """Stop at the SDK HTTP boundary without sending anything."""


def fixture_assistant():
    return {"role": "assistant", "content": [
        {"toolUse": {"toolUseId": c["call_id"], "name": c["tool"], "input": {}}}
        for c in fixture_expected_calls()]}


def capture_request(assistant, message):
    """Capture the actual serialized request with a mocked HTTP transport."""
    import botocore.session
    from botocore.config import Config

    # Fake credentials and a non-routable host: never use an AWS account.
    client = botocore.session.get_session().create_client(
        "bedrock-runtime", region_name="us-east-1",
        aws_access_key_id="fixture-only", aws_secret_access_key="fixture-only",
        endpoint_url="https://bedrock.invalid",
        config=Config(retries={"total_max_attempts": 1}, proxies={}),
    )
    tools = {"tools": [{"toolSpec": {
        "name": name, "description": "Read-only fixture",
        "inputSchema": {"json": {"type": "object", "properties": {}}}}}
        for name in dict.fromkeys(c["toolUse"]["name"] for c in assistant["content"])]}

    # The real SDK validates and serializes the request; no HTTP or AWS call.
    with patch.object(client._endpoint.http_session, "send", side_effect=_Captured) as transport:
        try:
            client.converse(
                modelId="fixture-model",
                messages=[{"role": "user", "content": [{"text": "List fixture records."}]},
                          assistant, message],
                toolConfig=tools,
            )
        except _Captured:
            transport.assert_called_once()
            return json.loads(transport.call_args.args[0].body)
        finally:
            client.close()
    raise RuntimeError("expected offline transport capture")


def run_demo(calls, policies, *, max_bytes=None, max_tokens=None):
    # The protected path is evaluated first. Never send even a partial
    # result or construct the raw comparator when a contract fails.
    assistant = fixture_assistant()
    expected = expected_calls_from_turn({"output": {"message": assistant}, "stopReason": "tool_use"},
                                        format="bedrock")
    payload = project_bedrock_payload(calls, policies, expected_calls=expected,
                                     max_bytes=max_bytes,
                                     encoding="o200k_base", max_tokens=max_tokens)
    after = capture_request(assistant, json.loads(payload))
    # Raw comparator is restricted to this public/synthetic fixture.
    before = capture_request(assistant, {"role": "user", "content": [
        {"toolResult": {"toolUseId": c["call_id"], "content": [{"json": c["source"]}]}}
        for c in calls]})
    a, b = encode(after["messages"][-1]), encode(before["messages"][-1])
    if a != payload:
        raise RuntimeError("SDK did not preserve the selected message")
    return {"before": before, "after": after,
            "source_bytes": len(b), "output_bytes": len(a),
            "source_tokens": count_output_tokens(b, "o200k_base"),
            "output_tokens": count_output_tokens(a, "o200k_base")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-bytes", type=int)
    parser.add_argument("--max-tokens", type=int)
    args = parser.parse_args()
    try:
        result = run_demo(*fixture(), max_bytes=args.max_bytes, max_tokens=args.max_tokens)
    except ContractError:
        print("The complete tool-result message was refused.", file=sys.stderr)
        return 1
    print(json.dumps({k:v for k,v in result.items() if k not in ("before", "after")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
