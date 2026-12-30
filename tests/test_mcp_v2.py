"""Real modern MCP 2.4.1 negotiated transport and incomplete result refusal."""
import asyncio
from importlib.metadata import version, PackageNotFoundError
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from toolslice import (BudgetExceeded, ContractError, encode, project, project_mcp_payload,
                       project_mcp_batch_payload, project_responses_payload,
                       project_anthropic_payload, project_bedrock_payload, project_batch_payload)

ROOT = Path(__file__).resolve().parents[1]
ADAPTERS = {"generic": project_batch_payload, "responses": project_responses_payload,
            "anthropic": project_anthropic_payload, "bedrock": project_bedrock_payload}
SIZES = {"generic": 2287, "responses": 2717, "anthropic": 2735, "bedrock": 2329}

try:
    SUPPORTED = version("mcp") == "2.4.1"
except PackageNotFoundError:
    SUPPORTED = False


@unittest.skipUnless(SUPPORTED, "optional modern MCP 2.4.1")
class ModernMCPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from examples.mcp_v2_client_demo import fetch_modes
        cls.raw, cls.policy = [json.loads((ROOT / "examples" / f).read_text())
                               for f in ("issues.json", "policy.json")]
        cls.results = dict(zip(("structured", "text", "input-required", "error"),
                               asyncio.run(fetch_modes(["structured", "text", "input-required", "error"]))))
        cls.expected = [{"call_id": cid, "tool": "list_issues"} for cid in ("call-a", "call-b")]
        cls.registry = {"list_issues": cls.policy}

    def test_real_complete_payloads_and_exact_provider_shapes(self):
        selected = encode(project(self.raw, self.policy).value)
        self.assertEqual(len(selected), 1091)
        self.assertEqual(len(json.loads(selected)["issues"]), 20)
        for source in ("structured", "text"):
            result = self.results[source]
            self.assertEqual(result["resultType"], "complete")
            self.assertIn("_meta", result)
            self.assertEqual(project_mcp_payload(result, self.policy, source=source, max_bytes=1091), selected)
            with self.assertRaises(BudgetExceeded):
                project_mcp_payload(result, self.policy, source=source, max_bytes=1090)
            calls = [{**c, "result": result} for c in self.expected]
            normal = [{**c, "source": self.raw} for c in self.expected]
            for format, adapter in ADAPTERS.items():
                payload = project_mcp_batch_payload(calls, self.registry, sources={"list_issues": source},
                                                   expected_calls=self.expected, format=format, max_bytes=SIZES[format])
                self.assertEqual(payload, adapter(normal, self.registry, expected_calls=self.expected))
                self.assertEqual(len(payload), SIZES[format])
                with self.assertRaises(BudgetExceeded):
                    project_mcp_batch_payload(calls, self.registry, sources={"list_issues": source},
                                              expected_calls=self.expected, format=format, max_bytes=SIZES[format]-1)

    def test_actual_input_required_and_tool_error_never_become_model_outputs(self):
        wait = self.results["input-required"]
        self.assertEqual(wait["resultType"], "input_required")
        self.assertEqual(wait["requestState"], "synthetic-private-state")
        self.assertTrue(self.results["error"]["isError"])
        for name in ("input-required", "error"):
            value = self.results[name]
            for source in ("structured", "text"):
                with self.assertRaises(ContractError) as err:
                    project_mcp_payload(value, self.policy, source=source)
                self.assertNotIn("synthetic-private-state", str(err.exception))
                self.assertNotIn("Synthetic private error", str(err.exception))
                calls = [{**self.expected[0], "result": self.results[source]},
                         {**self.expected[1], "result": value}]
                for format in ADAPTERS:
                    with self.assertRaises(ContractError) as error:
                        project_mcp_batch_payload(calls, self.registry, sources={"list_issues": source},
                                                  expected_calls=self.expected, format=format)
                    self.assertNotIn("synthetic-private-state", str(error.exception))
                    self.assertNotIn("Synthetic private error", str(error.exception))

    def test_cli_refuses_incomplete_before_any_continuation_output(self):
        args = [sys.executable, "-m", "examples.mcp_v2_client_demo", "--batch-format", "responses"]
        good = subprocess.run(args + ["--max-bytes", "2717"], cwd=ROOT, capture_output=True)
        self.assertEqual(good.returncode, 0, good.stderr)
        self.assertEqual(len(good.stdout.rstrip(b"\n")), 2717)
        for extra in (["--incomplete"], ["--max-bytes", "2716"]):
            rejected = subprocess.run(args + extra, cwd=ROOT, capture_output=True)
            self.assertEqual((rejected.returncode, rejected.stdout), (1, b""))
            self.assertNotIn(b"synthetic-private-state", rejected.stderr)


    def test_archived_actual_sdk_results_through_generic_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            for file, obj in (("policies.json", self.registry), ("scope.json", self.expected),
                              ("sources.json", {"list_issues": "structured"})):
                (path / file).write_text(json.dumps(obj))
            calls = [{**c, "result": self.results["structured"]} for c in self.expected]
            command = [sys.executable, "-m", "toolslice", "-", str(path / "policies.json"),
                       "--expected-calls", str(path / "scope.json"),
                       "--mcp-batch-sources", str(path / "sources.json"), "--batch-format"]
            for format in ADAPTERS:
                expected = project_mcp_batch_payload(calls,self.registry,
                    sources={"list_issues":"structured"},expected_calls=self.expected,format=format)
                good = subprocess.run(command+[format,"--max-bytes",str(SIZES[format])],
                                      input=json.dumps(calls).encode(),cwd=ROOT,capture_output=True)
                self.assertEqual((good.returncode,good.stdout),(0,expected+b"\n"),good.stderr)
                for name in ("input-required","error"):
                    bad = [calls[0], {**calls[1],"result":self.results[name]}]
                    refused = subprocess.run(command+[format],input=json.dumps(bad).encode(),
                                             cwd=ROOT,capture_output=True)
                    self.assertEqual((refused.returncode,refused.stdout),(2,b""))
                    self.assertNotIn(b"synthetic-private-state",refused.stderr)
                    self.assertNotIn(b"Synthetic private error",refused.stderr)
