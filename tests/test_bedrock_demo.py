"""Actual SDK transport capture; no provider requests."""
import importlib.util
import unittest
from unittest.mock import patch

from examples.batch_demo import fixture
from examples.bedrock_converse_demo import run_demo
from toolslice import BudgetExceeded, ContractError, project, project_bedrock_payload
from toolslice.tokenizer import count_output_tokens


@unittest.skipUnless(all(importlib.util.find_spec(p) for p in ("botocore","tiktoken")),
                     "optional Botocore and tiktoken integration")
class BedrockDemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Warm the tokenizer's public vocabulary before blocking sockets.
        count_output_tokens(b"warm", "o200k_base")

    def test_actual_sdk_preserves_every_result(self):
        calls, policies = fixture()
        with patch("socket.socket.connect", side_effect=AssertionError("network disabled")):
            result = run_demo(calls, policies, max_bytes=7240, max_tokens=2343)
        self.assertEqual((result["source_bytes"], result["output_bytes"]), (50144,7240))
        self.assertEqual((result["source_tokens"], result["output_tokens"]), (10933,2343))
        after = result["after"]["messages"]
        self.assertEqual(after[-1]["role"], "user")
        self.assertEqual(after[-2], result["before"]["messages"][-2])
        for call, original, block in zip(calls, after[-2]["content"], after[-1]["content"]):
            self.assertEqual(block["toolResult"]["toolUseId"], original["toolUse"]["toolUseId"])
            self.assertEqual(block["toolResult"]["content"], [
                {"json": project(call["source"], policies[call["tool"]]).value}])
        self.assertEqual(len(after[-1]["content"]),2)

    def test_never_construct_transport_on_refusal(self):
        calls, policies = fixture()
        with patch("examples.bedrock_converse_demo.capture_request") as send:
            with self.assertRaises(BudgetExceeded):
                run_demo(calls, policies, max_bytes=7239)
            with self.assertRaises(BudgetExceeded):
                run_demo(calls, policies, max_tokens=2342)
            with self.assertRaises(ContractError):
                run_demo([calls[0], dict(calls[1], source={})], policies)
            with self.assertRaises(ContractError):
                run_demo(calls[:1], policies)
            with self.assertRaises(ContractError):
                run_demo([calls[0], dict(calls[1], call_id="unexpected")], policies)
            send.assert_not_called()

    def test_actual_sdk_explicit_failed_call(self):
        import json
        from examples.bedrock_converse_demo import capture_request, fixture_assistant
        from examples.batch_demo import fixture_expected_calls
        from toolslice import project_bedrock_payload
        calls, policies = fixture()
        expected = fixture_expected_calls()
        mixed = [calls[0], {**expected[1], "failed": True}]
        payload = project_bedrock_payload(mixed, policies, expected_calls=expected, allow_tool_errors=True)
        tokens = count_output_tokens(payload, "o200k_base")
        self.assertEqual(project_bedrock_payload(mixed, policies, expected_calls=expected,
                                     allow_tool_errors=True, encoding="o200k_base",
                                     max_tokens=tokens), payload)
        with self.assertRaises(BudgetExceeded):
            project_bedrock_payload(mixed, policies, expected_calls=expected, allow_tool_errors=True,
                                     encoding="o200k_base", max_tokens=tokens-1)
        with patch("socket.socket.connect", side_effect=AssertionError("network disabled")):
            captured = capture_request(fixture_assistant(), json.loads(payload))
        self.assertEqual(captured["messages"][-1], json.loads(payload))
        self.assertEqual(len(captured["messages"][-1]["content"]), 2)
