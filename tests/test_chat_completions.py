"""Chat Completions coverage, exact output, refusals, and actual SDK replay."""
from copy import deepcopy
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from examples.batch_demo import fixture, fixture_expected_calls
from examples.chat_completions_demo import origin_fixture
from toolslice import (BudgetExceeded, ContractError, encode, expected_calls_from_turn,
                       project_chat_completions_payload, project_payload)

ROOT = Path(__file__).resolve().parents[1]


class ChatCompletionsTests(unittest.TestCase):
    def test_exact_payload_with_independent_origin(self):
        calls, policies = fixture()
        origin = origin_fixture()
        snapshot = deepcopy(origin)
        scope = expected_calls_from_turn(origin, format="chat-completions")
        self.assertEqual(scope, fixture_expected_calls())
        self.assertEqual(origin, snapshot)
        calls = calls[::-1]  # Call IDs preserve identity independently of result order.
        expected = [{"role": "tool", "tool_call_id": c["call_id"],
                     "content": project_payload(c["source"], policies[c["tool"]]).decode()}
                    for c in calls]
        wire = project_chat_completions_payload(calls, policies, expected_calls=scope)
        self.assertEqual(wire, encode(expected))
        self.assertEqual([len(json.loads(r["content"])[k]) for r,k in
                          zip(expected, ("features", "issues"))], [23,20])
        self.assertEqual(project_chat_completions_payload(calls, policies,
            expected_calls=scope, max_bytes=len(wire)), wire)
        with self.assertRaises(BudgetExceeded):
            project_chat_completions_payload(calls, policies,
                expected_calls=scope, max_bytes=len(wire)-1)

    def test_scope_requires_complete_single_assistant_function_choice(self):
        for field, value in [("object", "chat.completion.chunk"), ("choices", []),
            ("choices", [origin_fixture()["choices"][0]] * 2)]:
            with self.subTest(field=field, value=value), self.assertRaises(ContractError):
                expected_calls_from_turn({**origin_fixture(), field: value}, format="chat-completions")
        for key, value in [("finish_reason", "length"), ("finish_reason", None), ("index", True), ("index", 1)]:
            origin = origin_fixture(); origin["choices"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ContractError):
                expected_calls_from_turn(origin, format="chat-completions")
        for key, value in [("role", "user"), ("tool_calls", []), ("tool_calls", None),
                           ("function_call", {"name":"legacy"}), ("refusal", "refused")]:
            origin = origin_fixture(); origin["choices"][0]["message"][key] = value
            with self.subTest(key=key), self.assertRaises(ContractError):
                expected_calls_from_turn(origin, format="chat-completions")
        for bad in [
            {"type": "custom", "id": "other", "custom": {"name": "x", "input": ""}},
            {"type": "function", "id": "issues-1", "function": {"name": "same", "arguments": "{}"}},
            {"type": "function", "id": "other", "function": {"name": "x", "arguments": {}}},
            {"type": "function", "id": "other", "function": {"name": "", "arguments": "{}"}},
            {"type": "function", "id": "other", "function": {"name": "x", "arguments": "{}"}, "custom": {}},
        ]:
            origin = origin_fixture(); origin["choices"][0]["message"]["tool_calls"].append(bad)
            with self.subTest(bad=bad), self.assertRaises(ContractError):
                expected_calls_from_turn(origin, format="chat-completions")
        with self.assertRaises(ContractError):
            expected_calls_from_turn(origin_fixture(), format="chat-completions", max_calls=1)

    def test_refuses_before_serialization_when_coverage_or_source_bad(self):
        calls, policies = fixture()
        scope = fixture_expected_calls()
        for bad in (calls[:1], calls+calls[:1], [calls[0], {**calls[1], "tool": "list_issues"}],
                    [calls[0], {**calls[1], "source": {}}]):
            with self.subTest(bad=len(bad)), patch("toolslice.batch.encode") as serializer:
                with self.assertRaises(ContractError):
                    project_chat_completions_payload(bad, policies, expected_calls=scope)
                serializer.assert_not_called()
        for scope in ([], None, {}):
            with self.subTest(scope=scope), self.assertRaises(ContractError):
                project_chat_completions_payload(calls, policies, expected_calls=scope)

    def test_cli_scope_and_invalid_output(self):
        def invoke(value):
            return subprocess.run([sys.executable, "-m", "toolslice", "-", "--scope-from",
                                   "chat-completions"], input=encode(value), cwd=ROOT, capture_output=True)
        result = invoke(origin_fixture())
        self.assertEqual((result.returncode, result.stderr), (0,b""))
        self.assertEqual(json.loads(result.stdout), fixture_expected_calls())
        bad = origin_fixture(); bad["choices"][0]["finish_reason"] = "stop"
        refused = invoke(bad)
        self.assertEqual((refused.returncode, refused.stdout), (2,b""))


try:
    SDK_SUPPORTED = version("openai") == "3.76.1" and version("httpx2") == "2.18.2"
except PackageNotFoundError:
    SDK_SUPPORTED = False


@unittest.skipUnless(SDK_SUPPORTED, "optional mock SDK demo requires the pinned OpenAI SDK")
class ChatCompletionsSdkTests(unittest.TestCase):
    def test_actual_sdk_continuation_and_original_assistant_call_ids(self):
        from examples.chat_completions_demo import offline_request
        calls, policies = fixture()
        body = offline_request(calls, policies)
        self.assertFalse(body["store"])
        self.assertEqual(len(body["messages"]), 4)
        self.assertEqual(body["messages"][1]["tool_calls"],
                         origin_fixture()["choices"][0]["message"]["tool_calls"])
        expected = project_chat_completions_payload(calls, policies, expected_calls=fixture_expected_calls())
        self.assertEqual(encode(body["messages"][2:]), expected)
        self.assertEqual([len(json.loads(r["content"])[k]) for r,k in
                         zip(body["messages"][2:], ("issues","features"))], [20,23])
        self.assertNotIn("description", body["messages"][2]["content"])

    def test_no_sdk_request_on_refusal(self):
        from examples.chat_completions_demo import offline_request
        calls, policies=fixture()
        payload=project_chat_completions_payload(calls, policies, expected_calls=fixture_expected_calls())
        with patch("examples.chat_completions_demo.offline_send") as send:
            with self.assertRaises(BudgetExceeded):
                offline_request(calls, policies, max_bytes=len(payload)-1)
            with self.assertRaises(ContractError):
                offline_request(calls[:1], policies)
            send.assert_not_called()
