"""Capture original call scope without trusting completed results."""
from copy import deepcopy
import unittest
import json
from pathlib import Path
import subprocess
import sys

from toolslice import (ContractError, expected_calls_from_turn, project_batch_payload,
                       project_responses_payload, project_bedrock_payload, project_anthropic_payload)

EXPECTED = [{"call_id": "call-1", "tool": "lookup"}, {"call_id": "call-2", "tool": "lookup"}]
REGISTRY = {"lookup": {"type": "object", "fields": {"id": {"type": "integer"}}}}
RESULTS = [{**EXPECTED[1], "source": {"id": 8}}, {**EXPECTED[0], "source": {"id": 7}}]


def turns():
    return {
        "responses": {"status": "completed", "output": [
            {"type": "reasoning", "id": "reason-1"},
            {"type": "function_call", "id": "item-1", "call_id": "call-1", "name": "lookup", "arguments": "{}", "status": "completed"},
            {"type": "message", "role": "assistant", "content": []},
            {"type": "function_call", "id": "item-2", "call_id": "call-2", "name": "lookup", "arguments": "{}"}]},
        "anthropic": {"role": "assistant", "stop_reason": "tool_use", "content": [
            {"type": "thinking", "thinking": "not inspected"},
            {"type": "tool_use", "id": "call-1", "name": "lookup", "input": {}},
            {"type": "text", "text": "Processing"},
            {"type": "tool_use", "id": "call-2", "name": "lookup", "input": {}, "caller": {"type": "direct"}}]},
        "bedrock": {"stopReason": "tool_use", "output": {"message": {"role": "assistant", "content": [
            {"reasoningContent": {}}, {"toolUse": {"toolUseId": "call-1", "name": "lookup", "input": {}}},
            {"text": "Processing"}, {"toolUse": {"toolUseId": "call-2", "name": "lookup", "input": {}}}]}}},
    }


def content(turn, fmt):
    if fmt == "bedrock":
        return turn["output"]["message"], "content"
    return turn, "output" if fmt == "responses" else "content"


class OriginScopeTests(unittest.TestCase):
    def test_extract_independently_and_validate_all_results(self):
        adapter = {"responses": project_responses_payload, "anthropic": project_anthropic_payload,
                   "bedrock": project_bedrock_payload}
        for fmt, turn in turns().items():
            snapshot = deepcopy(turn)
            scope = expected_calls_from_turn(turn, format=fmt)
            self.assertEqual(scope, EXPECTED)
            self.assertEqual(turn, snapshot)
            self.assertEqual(adapter[fmt](RESULTS, REGISTRY, expected_calls=scope),
                             adapter[fmt](RESULTS, REGISTRY, expected_calls=EXPECTED))
            self.assertEqual(project_batch_payload(RESULTS, REGISTRY, expected_calls=scope),
                             project_batch_payload(RESULTS, REGISTRY, expected_calls=EXPECTED))
            for results in (RESULTS[:1], RESULTS+[RESULTS[0]], [RESULTS[0], {**RESULTS[1], "call_id": "extra"}]):
                with self.subTest(fmt=fmt, results=results), self.assertRaises(ContractError):
                    adapter[fmt](results, REGISTRY, expected_calls=scope)
            # Returned list is a snapshot, not a view into the provider data.
            scope[0]["tool"] = "changed"
            self.assertEqual(turn,snapshot)

    def test_unknown_or_hosted_tool_blocks_reject_whole_turn(self):
        unknown = {"responses": [{"type": "web_search_call"}, {"type": "custom_tool_call"}, {"type": "function_call_output"}],
                   "anthropic": [{"type": "server_tool_use"}, {"type": "mcp_tool_use"}, {"type": "tool_result"}],
                   "bedrock": [{"toolResult": {}}, {"toolUse": {"toolUseId": "server", "name": "lookup", "input": {}, "type": "server_tool_use"}},
                               {"toolUse": {"toolUseId": "call-3", "name": "lookup", "input": {}}, "text": "ambiguous"}]}
        for fmt, blocks in unknown.items():
            for block in blocks:
                turn = turns()[fmt]
                parent, key = content(turn, fmt)
                parent[key].append(block)
                with self.subTest(fmt=fmt, block=block), self.assertRaises(ContractError):
                    expected_calls_from_turn(turn, format=fmt)

    def test_invalid_turns_no_scope_fallback(self):
        for fmt, turn in turns().items():
            parent, key = content(turn, fmt)
            original = parent[key]
            for blocks in ([], [original[0]], None, "invalid", [None], [original[1], original[1]]):
                parent[key] = blocks
                with self.subTest(fmt=fmt, blocks=blocks), self.assertRaises(ContractError):
                    expected_calls_from_turn(turn, format=fmt)
            parent[key] = original
            for cap in (0, True, 1):
                with self.subTest(fmt=fmt, cap=cap), self.assertRaises(ContractError):
                    expected_calls_from_turn(turn, format=fmt, max_calls=cap)
            with self.assertRaises(ContractError):
                expected_calls_from_turn(None, format=fmt)
            with self.assertRaises(ContractError):
                expected_calls_from_turn(turn, format="wrong")
        bad = turns()
        for fmt, field, value in [("responses", "status", "incomplete"), ("anthropic", "stop_reason", "max_tokens"),
                                  ("anthropic", "role", "user"), ("bedrock", "stopReason", "max_tokens")]:
            with self.subTest(fmt=fmt, field=field), self.assertRaises(ContractError):
                expected_calls_from_turn({**bad[fmt], field: value}, format=fmt)

    def test_missing_completion_and_nonassistant_refused(self):
        for fmt, field in [("responses", "status"), ("anthropic", "stop_reason"), ("bedrock", "stopReason")]:
            turn = turns()[fmt]; del turn[field]
            with self.assertRaises(ContractError): expected_calls_from_turn(turn, format=fmt)
        turn = turns()["bedrock"]; turn["output"]["message"]["role"]="user"
        with self.assertRaises(ContractError): expected_calls_from_turn(turn, format="bedrock")

    def test_invalid_identity_or_partial_call_refused(self):
        for fmt in turns():
            for field, value in (("name", ""), ("name", " lookup"), ("identity", None),
                                 ("identity", "call-1"), ("arguments", None)):
                turn = turns()[fmt]
                parent, key = content(turn, fmt)
                block = parent[key][-1]
                if fmt == "bedrock":
                    block = block["toolUse"]
                name = ({"responses": "call_id", "anthropic": "id", "bedrock": "toolUseId"}[fmt]
                        if field == "identity" else ("arguments" if fmt == "responses" else "input")
                        if field == "arguments" else field)
                block[name] = value
                with self.subTest(fmt=fmt, field=field, value=value), self.assertRaises(ContractError):
                    expected_calls_from_turn(turn, format=fmt)
        for identity in ("too long" * 10, "contains space", "invalid/char"):
            t=turns()["bedrock"]; t["output"]["message"]["content"][-1]["toolUse"]["toolUseId"]=identity
            with self.assertRaises(ContractError):
                expected_calls_from_turn(t, format="bedrock")
        t=turns()["responses"];t["output"][-1]["status"]="in_progress"
        with self.assertRaises(ContractError): expected_calls_from_turn(t,format="responses")
        t=turns()["anthropic"];t["content"][-1]["caller"]={"type":"code_execution"}
        with self.assertRaises(ContractError): expected_calls_from_turn(t,format="anthropic")

    def test_cli_scope_extraction_and_refusal_no_stdout(self):
        root = Path(__file__).resolve().parents[1]
        for fmt, turn in turns().items():
            def run(value, *extra):
                return subprocess.run([sys.executable, "-m", "toolslice", "-", "--scope-from", fmt, *extra],
                                      cwd=root, input=json.dumps(value).encode(), capture_output=True)
            r = run(turn)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads(r.stdout), EXPECTED)
            self.assertEqual(r.stderr, b"")
            parent, key = content(turn, fmt)
            parent[key].append({"type":"PRIVATE-unsupported"})
            r = run(turn)
            self.assertEqual((r.returncode, r.stdout), (2,b""))
            self.assertNotIn(b"PRIVATE", r.stderr)
            for args in (("--max-bytes", "100"), ("--expected-calls", "scope.json"), ("--report",), ("policy.json",)):
                with self.subTest(fmt=fmt, args=args):
                    r = run(turn, *args)
                    self.assertEqual((r.returncode,r.stdout),(2,b""))
