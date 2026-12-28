"""Budget the actual compact representation of a multi-call input array."""
import json
import unittest
from unittest.mock import patch

from toolslice import (BudgetExceeded, ContractError, encode, project,
                       project_responses_payload)
from examples.batch_demo import fixture


class ResponsesPayloadTests(unittest.TestCase):
    def test_exact_stringified_array_and_budget(self):
        calls, policies = fixture()
        payload = project_responses_payload(calls, policies)
        expected = [{"type":"function_call_output","call_id":c["call_id"],
                     "output":encode(project(c["source"], policies[c["tool"]]).value).decode()}
                    for c in calls]
        self.assertEqual(payload, encode(expected))
        self.assertEqual([len(json.loads(r["output"])[key]) for r,key in
                          zip(expected, ("issues","features"))], [20,23])
        self.assertEqual(project_responses_payload(calls, policies,max_bytes=len(payload)),payload)
        with self.assertRaises(BudgetExceeded):
            project_responses_payload(calls,policies,max_bytes=len(payload)-1)

    def test_whole_batch_preflight_and_second_failure(self):
        calls, policies = fixture()
        for bad in [[calls[0],calls[0]], [calls[0],dict(calls[1],tool="missing")],
                    [calls[0],dict(calls[1],source={})]]:
            with self.subTest(bad=bad),patch("toolslice.batch.encode") as serializer:
                with self.assertRaises(ContractError):
                    project_responses_payload(bad,policies)
                serializer.assert_not_called()

    def test_escape_and_unicode_are_part_of_budget(self):
        calls=[{"tool":"text","call_id":'id"é',"source":{"text":'a"b\\é\n'}}]
        policies={"text":{"type":"object","fields":{"text":{"type":"string"}}}}
        payload=project_responses_payload(calls,policies)
        self.assertEqual(json.loads(json.loads(payload)[0]["output"]),calls[0]["source"])
        self.assertEqual(json.loads(payload)[0]["call_id"], calls[0]["call_id"])
        self.assertGreater(len(payload),len(encode(calls[0]["source"])))
