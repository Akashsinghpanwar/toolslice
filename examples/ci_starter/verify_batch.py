"""Copyable offline regression for a complete turn of parallel tool results."""
from copy import deepcopy
import json

from toolslice import (
    BudgetExceeded, ContractError, project_anthropic_payload,
    project_batch_payload, project_bedrock_payload, project_responses_payload,
)
from verify_projection import HERE, load


def compact(value):
    # Independent expected wire representation, not a ToolSlice projection.
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def main():
    # In your application, record these authorized calls before dispatch.
    expected_calls = [
        {"call_id": "issues-1", "tool": "list_issues"},
        {"call_id": "status-1", "tool": "service_status"},
    ]
    policies = {
        "list_issues": load("candidate-policy.json"),
        "service_status": {"type": "object", "fields": {"ready": {"type": "boolean"}}},
    }
    # Simulate the second tool finishing first. Retain raw JSON where available.
    calls = [
        {"call_id": "status-1", "tool": "service_status",
         "source": {"ready": True, "debug": "not needed"}},
        {"call_id": "issues-1", "tool": "list_issues",
         "source_json": (HERE / "payload.json").read_bytes()},
    ]
    # Expected results come from independent fixtures under developer review.
    ready, issues = {"ready": True}, load("expected.json")
    expected_output = [
        ("status-1", "service_status", ready),
        ("issues-1", "list_issues", issues),
    ]
    adapters = [
        ("generic", project_batch_payload,
         [{"call_id": cid, "tool": tool, "output": value}
          for cid, tool, value in expected_output]),
        ("responses", project_responses_payload,
         [{"type": "function_call_output", "call_id": cid,
           "output": compact(value).decode("utf-8")}
          for cid, _, value in expected_output]),
        ("bedrock", project_bedrock_payload,
         {"role": "user", "content": [
             {"toolResult": {"toolUseId": cid, "content": [{"json": value}]}}
             for cid, _, value in expected_output]}),
        ("anthropic", project_anthropic_payload,
         {"role": "user", "content": [
             {"type": "tool_result", "tool_use_id": cid,
              "content": compact(value).decode("utf-8")}
             for cid, _, value in expected_output]}),
    ]
    # Wrong tool uses a valid policy, so it must be rejected by origin correlation.
    wrong_tool = deepcopy(calls)
    wrong_tool[0]["tool"] = "list_issues"
    wrong_tool[0]["source"] = issues
    extra = {"call_id": "extra-1", "tool": "service_status", "source": ready}
    invalid = deepcopy(calls)
    invalid[1]["source_json"] = b'{"items":[],"has_more":false,"debug":1,"debug":2}'
    for label, project, expected in adapters:
        expected_bytes = compact(expected)
        # This fixed application cap is independent of the candidate projection.
        limit = 512
        assert len(expected_bytes) <= limit
        payload = project(calls, policies, expected_calls=expected_calls, max_bytes=limit)
        assert payload == expected_bytes, f"{label}: wire contents changed"
        # Boundary is inclusive; checks based on independently expected bytes.
        assert project(calls, policies, expected_calls=expected_calls,
                       max_bytes=len(expected_bytes)) == expected_bytes
        for reason, results, size, err in [
            ("missing result", calls[:1], limit, ContractError),
            ("extra result", calls + [extra], limit, ContractError),
            ("duplicate result", calls + [calls[0]], limit, ContractError),
            ("wrong tool", wrong_tool, limit, ContractError),
            ("duplicate omitted key", invalid, limit, ContractError),
            ("aggregate cap", calls, len(expected_bytes) - 1, BudgetExceeded),
        ]:
            try:
                project(results, policies, expected_calls=expected_calls, max_bytes=size)
            except err:
                print(f"PASS {label}: refused {reason}")
            else:
                raise AssertionError(f"{label}: accepted {reason}")
        print(f"PASS {label}: 2 call IDs, 3 issue rows, {len(payload)} compact bytes")


if __name__ == "__main__":
    main()
