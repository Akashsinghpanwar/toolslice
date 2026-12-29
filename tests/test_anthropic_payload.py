"""Complete client tool result message, exact identity and full budget."""
import json
import unittest
from unittest.mock import patch

from examples.batch_demo import fixture
from toolslice import BudgetExceeded, ContractError, encode, project, project_anthropic_payload


class AnthropicPayloadTests(unittest.TestCase):
    def setUp(self):
        self.calls,self.policies=fixture()
        self.expected=[{k:c[k] for k in ("call_id","tool")} for c in self.calls]

    def test_exact_message_and_order(self):
        payload=project_anthropic_payload(self.calls,self.policies,expected_calls=self.expected)
        expected={"role":"user","content":[
            {"type":"tool_result","tool_use_id":c["call_id"],
             "content":encode(project(c["source"],self.policies[c["tool"]]).value).decode()}
            for c in self.calls]}
        self.assertEqual(payload,encode(expected))
        self.assertEqual(project_anthropic_payload(self.calls,self.policies,
                         expected_calls=self.expected,max_bytes=len(payload)),payload)
        with self.assertRaises(BudgetExceeded):
            project_anthropic_payload(self.calls,self.policies,expected_calls=self.expected,
                                      max_bytes=len(payload)-1)
        reverse=json.loads(project_anthropic_payload(self.calls[::-1],self.policies,
                                                    expected_calls=self.expected))
        self.assertEqual(reverse["content"],expected["content"][::-1])

    def test_reject_missing_duplicate_mismatched_and_extra_before_projection(self):
        a,b=self.calls
        for calls,expected in [
            ([a],self.expected),([a,b,b],self.expected),([a,dict(b,call_id="extra")],self.expected),
            ([a,dict(b,tool=a["tool"])],self.expected),(self.calls,self.expected[:1]),
            (self.calls,[self.expected[0],self.expected[0]]),(self.calls,[]),
            (self.calls,None),(self.calls,[{"call_id":a["call_id"],"tool":a["tool"],"source":{}}]),
        ]:
            with self.subTest(expected=expected),patch("toolslice.batch._slice") as project_row:
                with self.assertRaises(ContractError):
                    project_anthropic_payload(calls,self.policies,expected_calls=expected)
                project_row.assert_not_called()

    def test_raw_unicode_and_scalar_output(self):
        calls=[{"call_id":"toolu_fixture","tool":"scalar","source_json":'{"v":"é\\n\\""}'}]
        policies={"scalar":{"type":"object","fields":{"v":{"type":"string"}}}}
        expected=[{"call_id":"toolu_fixture","tool":"scalar"}]
        payload=project_anthropic_payload(calls,policies,expected_calls=expected)
        self.assertEqual(json.loads(json.loads(payload)["content"][0]["content"]),{"v":'é\n"'})
        with self.assertRaises(ContractError):
            project_anthropic_payload([dict(calls[0],source_json='{"v":"a","v":"b"}')],
                                      policies,expected_calls=expected)
        with self.assertRaises(ContractError):
            project_anthropic_payload(calls,policies,expected_calls=expected,max_input_bytes=1)
