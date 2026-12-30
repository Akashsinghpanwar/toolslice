"""Actual SDK request serialization via mocked transport."""
import importlib.util
import json
import unittest
from unittest.mock import patch

from examples.anthropic_messages_demo import run_demo
from examples.batch_demo import fixture
from toolslice import BudgetExceeded, ContractError, project
from toolslice.tokenizer import count_output_tokens


@unittest.skipUnless(all(importlib.util.find_spec(p) for p in ("anthropic","httpx2","tiktoken")),
                     "optional Anthropic SDK and tokenizer")
class AnthropicDemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        count_output_tokens(b"warm","o200k_base")

    def test_actual_sdk_tool_use_scope_dump(self):
        from anthropic.types import ToolUseBlock
        from toolslice import expected_calls_from_turn
        call=ToolUseBlock(type="tool_use",id="toolu_origin",name="list_issues",input={})
        origin={"role":"assistant","stop_reason":"tool_use","content":[call.model_dump(mode="json",exclude_none=True)]}
        self.assertEqual(expected_calls_from_turn(origin,format="anthropic"),
                         [{"call_id":"toolu_origin","tool":"list_issues"}])

    def test_actual_sdk_all_calls_and_exact_rows(self):
        calls,policies=fixture()
        with patch("socket.socket.connect",side_effect=AssertionError("network disabled")):
            result=run_demo(calls,policies,max_bytes=8288,max_tokens=2450)
        self.assertEqual((result["source_bytes"],result["output_bytes"]),(52982,8288))
        self.assertEqual((result["source_tokens"],result["output_tokens"]),(11144,2450))
        messages=result["after"]["messages"]
        self.assertEqual(messages[-2],result["before"]["messages"][-2])
        self.assertEqual(messages[-1]["role"],"user")
        self.assertEqual(len(messages[-1]["content"]),2)
        for c,origin,block in zip(calls,messages[-2]["content"],messages[-1]["content"]):
            self.assertEqual(block["tool_use_id"],origin["id"])
            self.assertEqual(block["type"],"tool_result")
            self.assertEqual(json.loads(block["content"]),project(c["source"],policies[c["tool"]]).value)

    def test_no_sdk_call_on_any_refusal(self):
        calls,policies=fixture()
        with patch("examples.anthropic_messages_demo.offline_send") as send:
            with self.assertRaises(BudgetExceeded):
                run_demo(calls,policies,max_bytes=8287)
            with self.assertRaises(BudgetExceeded):
                run_demo(calls,policies,max_tokens=2449)
            with self.assertRaises(ContractError):
                run_demo(calls[:1],policies)
            with self.assertRaises(ContractError):
                run_demo([calls[0],dict(calls[1],source={})],policies)
            send.assert_not_called()
