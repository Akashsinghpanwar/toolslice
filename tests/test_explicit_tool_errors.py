"""Allow only intentionally reported failures with complete originating scope."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from toolslice import (BudgetExceeded, ContractError, project_anthropic_payload,
                       project_bedrock_payload, project_batch_payload, project_responses_payload)

ROOT = Path(__file__).resolve().parents[1]
SCOPE = [{"call_id":"id-1", "tool":"lookup"}, {"call_id":"id-2", "tool":"lookup"}]
POLICIES = {"lookup":{"type":"object", "fields":{"id":{"type":"integer"}}}}
CALLS = [{**SCOPE[0], "source":{"id":7,"detail":"private-raw"}},
         {**SCOPE[1], "failed":True}]
ADAPTERS = {"anthropic":project_anthropic_payload, "bedrock":project_bedrock_payload}


class ExplicitToolErrorsTests(unittest.TestCase):
    def test_mixed_native_messages_with_exact_budget(self):
        for fmt, adapter in ADAPTERS.items():
            payload = adapter(CALLS, POLICIES, expected_calls=SCOPE, allow_tool_errors=True)
            msg = json.loads(payload)
            self.assertNotIn(b"private-raw", payload)
            if fmt == "anthropic":
                self.assertEqual(msg["content"], [
                    {"type":"tool_result","tool_use_id":"id-1","content":'{"id":7}'},
                    {"type":"tool_result","tool_use_id":"id-2","is_error":True,"content":"Tool execution failed."}])
            else:
                self.assertEqual(msg["content"], [
                    {"toolResult":{"toolUseId":"id-1","content":[{"json":{"id":7}}]}},
                    {"toolResult":{"toolUseId":"id-2","status":"error","content":[{"text":"Tool execution failed."}]}}])
            self.assertEqual(adapter(CALLS, POLICIES, expected_calls=SCOPE,
                                     allow_tool_errors=True, max_bytes=len(payload)), payload)
            with self.assertRaises(BudgetExceeded):
                adapter(CALLS, POLICIES, expected_calls=SCOPE, allow_tool_errors=True, max_bytes=len(payload)-1)
            # All explicitly terminal failures still constitute the entire scope.
            failed = adapter([{**row,"failed":True} for row in SCOPE], POLICIES,
                             expected_calls=SCOPE, allow_tool_errors=True)
            self.assertEqual(len(json.loads(failed)["content"]), 2)

    def test_refuse_missing_scope_errors_and_bad_success_before_output(self):
        for adapter in ADAPTERS.values():
            with self.assertRaises(ContractError):
                adapter(CALLS, POLICIES, expected_calls=SCOPE)
            for value in (False, 1, "true", None, {}, []):
                with self.subTest(value=value), self.assertRaises(ContractError):
                    adapter([CALLS[0], {**SCOPE[1],"failed":value}], POLICIES,
                            expected_calls=SCOPE, allow_tool_errors=True)
            for bad in (CALLS[:1], CALLS[1:], CALLS+[CALLS[1]],
                        [CALLS[0],{**CALLS[1],"call_id":"extra"}],
                        [CALLS[0],{**CALLS[1],"tool":"unknown"}],
                        [CALLS[0],{**CALLS[1],"error":"private-stack"}],
                        [CALLS[0],{**CALLS[1],"source":{}}],
                        [{**SCOPE[0],"source":{}},CALLS[1]]):
                with self.subTest(bad=bad), self.assertRaises(ContractError):
                    adapter(bad, POLICIES, expected_calls=SCOPE, allow_tool_errors=True)
            for value in (1, "true", None):
                with self.assertRaises(ContractError):
                    adapter(CALLS, POLICIES, expected_calls=SCOPE, allow_tool_errors=value)
            with patch("toolslice.batch._slice", side_effect=AssertionError("source inspected before coverage")):
                with self.assertRaises(ContractError):
                    adapter(CALLS[:1], POLICIES, expected_calls=SCOPE, allow_tool_errors=True)
        with self.assertRaises(ContractError):
            project_bedrock_payload(CALLS, POLICIES, allow_tool_errors=True)
        for adapter in (project_batch_payload, project_responses_payload):
            with self.assertRaises(ContractError):
                adapter(CALLS, POLICIES, expected_calls=SCOPE)

    def test_cli_exact_payload_and_no_stdout_on_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp)/n for n in ("calls.json","policy.json","scope.json")]
            for p,v in zip(paths,(CALLS,POLICIES,SCOPE)):
                p.write_text(json.dumps(v))
            for fmt, adapter in ADAPTERS.items():
                args = [sys.executable,"-m","toolslice",str(paths[0]),str(paths[1]),
                        "--expected-calls",str(paths[2]),"--batch-format",fmt]
                result = subprocess.run(args,cwd=ROOT,capture_output=True)
                self.assertEqual((result.returncode,result.stdout),(2,b""))
                result = subprocess.run(args+["--allow-tool-errors"],cwd=ROOT,capture_output=True)
                payload = adapter(CALLS,POLICIES,expected_calls=SCOPE,allow_tool_errors=True)
                self.assertEqual((result.returncode,result.stdout),(0,payload+b"\n"))
                report = subprocess.run(args+["--allow-tool-errors","--report"],cwd=ROOT,capture_output=True)
                self.assertEqual((report.returncode,report.stdout),(0,payload+b"\n"))
                self.assertEqual(json.loads(report.stderr), {
                    "format":fmt,"calls":2,"output_bytes":len(payload)})
                self.assertNotIn(b"private-raw", report.stderr)
                result = subprocess.run(args+["--allow-tool-errors","--max-bytes",str(len(payload)-1)],
                                        cwd=ROOT,capture_output=True)
                self.assertEqual((result.returncode,result.stdout),(1,b""))
            for fmt in ("generic","responses"):
                result = subprocess.run([sys.executable,"-m","toolslice",str(paths[0]),str(paths[1]),
                                         "--expected-calls",str(paths[2]),"--batch-format",fmt,
                                         "--allow-tool-errors"],cwd=ROOT,capture_output=True)
                self.assertEqual((result.returncode,result.stdout),(2,b""))
