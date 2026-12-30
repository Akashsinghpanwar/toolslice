import copy
from importlib.metadata import PackageNotFoundError, version
import json
import unittest
from unittest.mock import patch

from toolslice import BudgetExceeded, ContractError, compile_policy, project

try:
    SDK_SUPPORTED = version("openai") == "3.76.1" and version("tiktoken") == "0.14.0"
except PackageNotFoundError:
    SDK_SUPPORTED = False


@unittest.skipUnless(SDK_SUPPORTED, "optional demo requires openai==3.76.1 and tiktoken==0.14.0")
class OpenAIResponsesDemoTests(unittest.TestCase):
    def test_actual_sdk_function_call_scope_dump(self):
        from openai.types.responses import ResponseFunctionToolCall
        from toolslice import expected_calls_from_turn
        call = ResponseFunctionToolCall(type="function_call", id="fc_item", call_id="call_origin",
                                        name="list_issues", arguments="{}", status="completed")
        origin = {"status": "completed", "output": [call.model_dump(mode="json", exclude_none=True)]}
        self.assertEqual(expected_calls_from_turn(origin, format="responses"),
                         [{"call_id":"call_origin", "tool":"list_issues"}])

    def test_real_sdk_serializes_only_projection(self):
        from examples.openai_responses_demo import load_fixture, offline_request
        raw, policy = load_fixture()
        before = copy.deepcopy(raw)
        expected = project(raw, policy, encoding="o200k_base")
        body = offline_request(raw, policy)
        self.assertEqual(body["previous_response_id"], "resp_origin_fixture")
        self.assertFalse(body["store"])
        self.assertEqual(len(body["input"]), 1)
        item = body["input"][0]
        self.assertEqual(set(item), {"type", "call_id", "output"})
        self.assertEqual(item["type"], "function_call_output")
        self.assertEqual(item["call_id"], "call_fixture")
        self.assertEqual(json.loads(item["output"]), expected.value)
        self.assertEqual(len(json.loads(item["output"])["issues"]), 20)
        self.assertNotIn("description", item["output"])
        self.assertNotIn("description", json.dumps(body))
        self.assertEqual(expected.output_tokens, 310)
        self.assertEqual(raw, before)

    def test_one_below_budget_refuses_before_transport(self):
        from examples.openai_responses_demo import load_fixture, offline_request
        with patch("examples.openai_responses_demo.OpenAI") as client:
            with self.assertRaises(BudgetExceeded):
                offline_request(*load_fixture(), max_tokens=309)
            client.assert_not_called()

    def test_missing_required_field_refuses_before_transport(self):
        from examples.openai_responses_demo import load_fixture, offline_request
        raw, policy = load_fixture()
        del raw["issues"][0]["id"]
        with patch("examples.openai_responses_demo.OpenAI") as client:
            with self.assertRaises(ContractError):
                offline_request(raw, policy)
            client.assert_not_called()

    def test_rejects_unexpected_tool_call_or_arguments(self):
        from examples.openai_responses_demo import function_output, load_fixture
        from openai.types.responses import ResponseFunctionToolCall
        raw, policy = load_fixture()
        contract = compile_policy(policy)
        for name, arguments in (("wrong_tool", "{}"), ("list_issues", '{"extra":true}'),
                                ("list_issues", "malformed"), ("list_issues", "[]")):
            with self.subTest(name=name, arguments=arguments):
                call = ResponseFunctionToolCall(type="function_call", id="fc_fixture",
                                                call_id="call_fixture", name=name,
                                                arguments=arguments, status="completed")
                with self.assertRaises(ContractError):
                    function_output(call, raw, contract)

    def test_rejects_incomplete_call(self):
        from examples.openai_responses_demo import function_output, load_fixture
        from openai.types.responses import ResponseFunctionToolCall
        raw, policy = load_fixture()
        call = ResponseFunctionToolCall(type="function_call", name="list_issues",
                                        call_id="call_fixture", arguments="{}",
                                        status="incomplete")
        with self.assertRaises(ContractError):
            function_output(call, raw, compile_policy(policy))

    def test_raw_tool_result_same_sdk_body_and_duplicate_refuses(self):
        from examples.openai_responses_demo import load_fixture, offline_request
        raw, policy = load_fixture()
        wire = json.dumps(raw, ensure_ascii=False).encode("utf-8")
        self.assertEqual(offline_request(wire, policy), offline_request(raw, policy))
        duplicate = wire[:-1] + b', "issues":[]}'
        with patch("examples.openai_responses_demo.OpenAI") as client:
            with self.assertRaisesRegex(ContractError, "duplicate JSON key"):
                offline_request(duplicate, policy)
            client.assert_not_called()

    def test_real_multi_call_sdk_body_and_exact_array_budget(self):
        from examples.openai_batch_demo import offline_batch_request
        from examples.batch_demo import fixture
        from toolslice import project_responses_payload, encode
        import tiktoken
        calls, policies = fixture()
        codec = tiktoken.get_encoding("o200k_base")
        payload = project_responses_payload(calls, policies)
        total = len(codec.encode_ordinary(payload.decode()))
        self.assertEqual((len(payload),total),(8270,2444))
        unprojected = encode([{"type":"function_call_output","call_id":c["call_id"],
                              "output":encode(c["source"]).decode()} for c in calls])
        self.assertEqual((len(unprojected),len(codec.encode_ordinary(unprojected.decode()))),
                         (52964,11138))
        body = offline_batch_request(calls, policies, max_tokens=total, max_bytes=len(payload))
        self.assertEqual(encode(body["input"]), payload)
        self.assertEqual(body["previous_response_id"], "resp_origin_fixture")
        self.assertEqual([r["call_id"] for r in body["input"]], ["issues-1","events-1"])
        self.assertEqual(len(json.loads(body["input"][0]["output"])["issues"]),20)
        self.assertEqual(len(json.loads(body["input"][1]["output"])["features"]),23)
        for budget in ({"max_tokens":total-1},{"max_bytes":len(payload)-1},{"max_tokens":2000}):
            with patch("examples.openai_responses_demo.OpenAI") as client:
                with self.assertRaises(BudgetExceeded):
                    offline_batch_request(calls,policies,**budget)
                client.assert_not_called()

    def test_multi_call_invalid_second_result_no_sdk(self):
        from examples.openai_batch_demo import offline_batch_request
        from examples.batch_demo import fixture
        calls,policies = fixture()
        calls[1]["source"]={}
        with patch("examples.openai_responses_demo.OpenAI") as client:
            with self.assertRaises(ContractError):
                offline_batch_request(calls,policies)
            client.assert_not_called()

    def test_multi_call_raw_parity_and_invalid_batch_before_sdk(self):
        from examples.openai_batch_demo import offline_batch_request
        from examples.batch_demo import fixture
        calls,policies=fixture()
        raw=[{"call_id":c["call_id"],"tool":c["tool"],
              "source_json":json.dumps(c["source"],ensure_ascii=False).encode()} for c in calls]
        cap=sum(len(c["source_json"]) for c in raw)
        self.assertEqual(offline_batch_request(raw,policies,max_input_bytes=cap,max_tokens=2444),
                         offline_batch_request(calls,policies,max_tokens=2444))
        with patch("examples.openai_responses_demo.OpenAI") as client:
            with self.assertRaisesRegex(ContractError,"raw batch exceeds"):
                offline_batch_request(raw,policies,max_input_bytes=cap-1)
            bad=[raw[0],dict(raw[1],source_json=b'{"a":1,"a":2}')]
            with self.assertRaisesRegex(ContractError,"duplicate JSON key"):
                offline_batch_request(bad,policies)
            client.assert_not_called()

    def test_incomplete_or_mismatched_origin_never_constructs_sdk(self):
        from examples.openai_batch_demo import offline_batch_request
        from examples.batch_demo import fixture
        calls, policies = fixture()
        with patch("examples.openai_responses_demo.OpenAI") as client:
            for invalid in (calls[:1], [calls[0], dict(calls[1], call_id="unexpected")],
                            [calls[0], dict(calls[1], tool=calls[0]["tool"])]):
                with self.assertRaises(ContractError):
                    offline_batch_request(invalid, policies)
            client.assert_not_called()
