"""The payload-only API preserves strict output semantics without source accounting."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from toolslice import BudgetExceeded, ContractError, compile_policy, encode, project, project_payload

ROOT = Path(__file__).resolve().parents[1]
POLICY = {"type":"object", "fields":{"rows":{"type":"array","items":{
    "type":"object","fields":{"id":{"type":"integer"},"name":{"type":"string","nullable":True}},
    "optional":["name"]}}}}
SOURCE = {"rows":[{"id":1,"name":"£😀","secret":"ignored"},{"id":2},{"id":3,"name":None}],
          "large_unused":"noise " * 10000}


class PayloadTests(unittest.TestCase):
    def test_matches_report_exactly_and_retains_all_rows(self):
        raw = copy.deepcopy(SOURCE)
        contract = compile_policy(POLICY)
        expected = encode(project(raw, contract).value)
        self.assertEqual(project_payload(raw,POLICY),expected)
        self.assertEqual(contract.payload(raw,max_bytes=len(expected)),expected)
        self.assertEqual(len(json.loads(expected)["rows"]),3)
        self.assertEqual(raw,SOURCE)
        with self.assertRaises(BudgetExceeded):
            contract.payload(raw,max_bytes=len(expected)-1)

    def test_only_projection_is_serialized(self):
        contract = compile_policy(POLICY)
        with patch("toolslice.core.encode", wraps=encode) as encoder:
            payload = contract.payload(SOURCE)
        self.assertEqual(encoder.call_count,1)
        self.assertEqual(encoder.call_args.args[0],json.loads(payload))
        self.assertNotIn(b"large_unused",payload)

    def test_still_validates_discarded_fields(self):
        for invalid in (float("nan"), object(), "\ud800", {"a": b"invalid"}, {2: "invalid"}):
            with self.subTest(invalid=type(invalid).__name__):
                raw = {**SOURCE,"discarded":invalid}
                for projector in (project,project_payload):
                    with self.assertRaises(ContractError):
                        projector(raw,POLICY)
        if hasattr(sys,"get_int_max_str_digits") and sys.get_int_max_str_digits():
            raw = {**SOURCE,"discarded":10 ** (sys.get_int_max_str_digits()+1)}
            with self.assertRaises(ContractError):
                project_payload(raw,POLICY)

    def test_invalid_contract_and_limits_no_output(self):
        for value in ({"rows":[{"id":1}, {"name":"missing"}]}, {"rows":[{"id":True}]}):
            with self.assertRaises(ContractError):
                project_payload(value,POLICY)
        for options in ({"max_bytes":0},{"max_tokens":1},{"max_bytes":True},{"encoding":""}):
            with self.assertRaises(ContractError):
                project_payload(SOURCE,POLICY,**options)
        with patch.dict(sys.modules,{"tiktoken":None}):
            with self.assertRaises(BudgetExceeded):
                project_payload(SOURCE,POLICY,max_bytes=1,encoding="o200k_base")
            with self.assertRaises(ContractError):
                project_payload(SOURCE,POLICY,encoding="o200k_base")

    def test_cli_stdout_same_with_or_without_report(self):
        cmd=[sys.executable,"-m","toolslice","examples/issues.json","examples/policy.json"]
        quick=subprocess.run(cmd,cwd=ROOT,capture_output=True)
        report=subprocess.run(cmd+["--report"],cwd=ROOT,capture_output=True)
        self.assertEqual(quick.returncode,0,quick.stderr)
        self.assertEqual(report.returncode,0,report.stderr)
        self.assertEqual(quick.stdout,report.stdout)
        self.assertEqual(quick.stderr,b"")
        self.assertEqual(json.loads(report.stderr)["output_bytes"],1091)
