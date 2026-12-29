"""Converse JSON message structure and all-or-nothing contract."""
import json
import unittest
from unittest.mock import patch

from toolslice import (BudgetExceeded, ContractError, encode, project,
                       project_bedrock_payload)
from examples.batch_demo import fixture


class BedrockPayloadTests(unittest.TestCase):
    def test_exact_message_and_budget(self):
        calls, policies = fixture()
        payload = project_bedrock_payload(calls, policies)
        expected = {"role": "user", "content": [
            {"toolResult": {"toolUseId": c["call_id"],
                            "content": [{"json": project(c["source"], policies[c["tool"]]).value}]}}
            for c in calls]}
        self.assertEqual(payload, encode(expected))
        self.assertEqual([len(b["toolResult"]["content"][0]["json"][k]) for b,k in
                          zip(expected["content"], ("issues", "features"))], [20,23])
        self.assertEqual(project_bedrock_payload(calls, policies,max_bytes=len(payload)),payload)
        with self.assertRaises(BudgetExceeded):
            project_bedrock_payload(calls,policies,max_bytes=len(payload)-1)

    def test_fail_closed_before_serialization(self):
        calls, policies = fixture()
        invalid = ("bad id", "é", "a"*65, "x/y")
        bad_batches = [[calls[0], calls[0]],
                       [calls[0], dict(calls[1], tool="missing")],
                       [calls[0], dict(calls[1], source={})]]
        bad_batches.extend([calls[0], dict(calls[1], call_id=k)] for k in invalid)
        for bad in bad_batches:
            with self.subTest(bad=bad[1]["call_id"]), patch("toolslice.batch.encode") as serializer:
                with self.assertRaises(ContractError):
                    project_bedrock_payload(bad, policies)
                serializer.assert_not_called()

    def test_raw_array_unicode_and_id_boundary(self):
        value = [{"label": 'é"\\\n', "n": 1, "active": True, "ignored": 42}]
        calls = [{"tool": "list", "call_id": "a"*60 + "_.:-", "source_json": encode(value)}]
        policies = {"list": {"type": "array", "items": {"type": "object", "fields": {
            "label": {"type":"string"}, "n": {"type":"integer"}, "active": {"type":"boolean"}}}}}
        msg = json.loads(project_bedrock_payload(calls, policies))
        result = msg["content"][0]["toolResult"]
        self.assertEqual(result["toolUseId"], calls[0]["call_id"])
        self.assertEqual(result["content"][0]["json"], [{k:v for k,v in value[0].items() if k != "ignored"}])
        with self.assertRaises(ContractError):
            project_bedrock_payload([dict(calls[0], source_json=b'[{"label":"x","label":"y"}]')], policies)

    def test_scalar_root_rejected(self):
        for source, kind in ((None, "null"), (True,"boolean"), (1,"integer"), ("x","string")):
            with self.subTest(kind=kind), self.assertRaises(ContractError):
                project_bedrock_payload([{"call_id":"x","tool":"scalar","source":source}], {"scalar":{"type":kind}})
