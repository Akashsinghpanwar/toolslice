"""Aggregate envelopes preserve identities and fail as a whole."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from toolslice import (BudgetExceeded, ContractError, encode, project_batch_payload,
                       project_payload, compile_policy)
from examples.batch_demo import fixture

ROOT=Path(__file__).resolve().parents[1]
POLICIES={"tool":{"type":"object","fields":{"id":{"type":"integer"}}}}
CALLS=[{"call_id":"a","tool":"tool","source":{"id":7,"omit":"private"}},
       {"call_id":"b","tool":"tool","source":{"id":8}}]


class BatchTests(unittest.TestCase):
    def test_order_identity_complete_arrays_and_exact_budget(self):
        calls,policies=fixture()
        source_copy=copy.deepcopy(calls)
        payload=project_batch_payload(calls,policies)
        expected=encode([{"call_id":c["call_id"],"tool":c["tool"],
                          "output":json.loads(project_payload(c["source"],policies[c["tool"]]))}
                         for c in calls])
        self.assertEqual(payload,expected)
        self.assertEqual(calls,source_copy)
        rows=json.loads(payload)
        self.assertEqual([r["call_id"] for r in rows],["issues-1","events-1"])
        self.assertEqual(len(rows[0]["output"]["issues"]),20)
        self.assertEqual(len(rows[1]["output"]["features"]),23)
        self.assertEqual(project_batch_payload(calls,policies,max_bytes=len(payload)),payload)
        with self.assertRaises(BudgetExceeded):
            project_batch_payload(calls,policies,max_bytes=len(payload)-1)

    def test_combined_limit_refuses_even_when_each_fits(self):
        budget=max(len(project_payload(c["source"],POLICIES[c["tool"]])) for c in CALLS)
        self.assertTrue(all(project_payload(c["source"],POLICIES[c["tool"]],max_bytes=budget) for c in CALLS))
        with self.assertRaises(BudgetExceeded):
            project_batch_payload(CALLS,POLICIES,max_bytes=budget)

    def test_preflight_unknown_duplicate_invalid_extra(self):
        for callset in [[],[CALLS[0],CALLS[0]],[{**CALLS[0],"tool":"unknown"}],
                        [{**CALLS[0],"call_id":" "}],[{**CALLS[0],"tool":True}],
                        [{**CALLS[0],"extra":1}],[{**CALLS[0],"call_id":"\ud800"}]]:
            with self.subTest(callset=callset),patch("toolslice.batch._slice") as slicer:
                with self.assertRaises(ContractError):
                    project_batch_payload(callset,POLICIES)
                slicer.assert_not_called()
        for options in ({"max_calls":1},{"max_calls":True},{"max_bytes":0},{"max_tokens":1}):
            with self.assertRaises(ContractError):
                project_batch_payload(CALLS,POLICIES,**options)

    def test_compiled_registry_and_byte_budget_before_tokenizer(self):
        registry={"tool":compile_policy(POLICIES["tool"])}
        self.assertEqual(project_batch_payload(CALLS,registry),project_batch_payload(CALLS,POLICIES))
        with patch.dict(sys.modules,{"tiktoken":None}):
            with self.assertRaises(BudgetExceeded):
                project_batch_payload(CALLS,registry,max_bytes=1,encoding="o200k_base")
            with self.assertRaises(ContractError):
                project_batch_payload(CALLS,registry,encoding="o200k_base")

    def test_second_malformed_or_discarded_value_refuses(self):
        for bad in ({"id":True},{"other":1},{"id":8,"omitted":float("nan")}):
            calls=[CALLS[0],{**CALLS[1],"source":bad}]
            with patch("toolslice.batch.encode") as serializer:
                with self.assertRaises(ContractError):
                    project_batch_payload(calls,POLICIES)
                serializer.assert_not_called()

    def test_cli_demo_refuses_no_partial_bytes(self):
        command=[sys.executable,"-m","examples.batch_demo"]
        valid=subprocess.run(command,cwd=ROOT,capture_output=True)
        self.assertEqual(valid.returncode,0,valid.stderr)
        self.assertEqual(valid.stdout,project_batch_payload(*fixture()))
        refused=subprocess.run(command+["--max-bytes",str(len(valid.stdout)-1)],cwd=ROOT,capture_output=True)
        self.assertEqual(refused.returncode,1)
        self.assertEqual(refused.stdout,b"")

    def test_real_aggregate_token_budget(self):
        try:
            import tiktoken
        except ImportError:
            self.skipTest("optional tiktoken")
        codec=tiktoken.get_encoding("o200k_base")
        calls,policies=fixture()
        expected=project_batch_payload(calls,policies)
        total=len(codec.encode_ordinary(expected.decode()))
        per=[len(codec.encode_ordinary(project_payload(c["source"],policies[c["tool"]]).decode())) for c in calls]
        self.assertEqual(per,[310,1989])
        self.assertEqual(total,2331)
        raw=encode([{"call_id":c["call_id"],"tool":c["tool"],"output":c["source"]} for c in calls])
        self.assertEqual((len(raw),len(expected)),(50102,7198))
        self.assertEqual(len(codec.encode_ordinary(raw.decode())),10921)
        self.assertGreater(total,max(per))
        self.assertEqual(project_batch_payload(calls,policies,encoding="o200k_base",max_tokens=total),expected)
        with self.assertRaises(BudgetExceeded):
            project_batch_payload(calls,policies,encoding="o200k_base",max_tokens=total-1)
