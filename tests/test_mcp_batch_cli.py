"""Offline CLI replays MCP envelopes without allowing incomplete continuations."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from toolslice import project_mcp_batch_payload
from test_mcp_batch import CALLS, EXPECTED, REGISTRY, SOURCES, ADAPTERS

ROOT = Path(__file__).resolve().parents[1]


class MCPBatchCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.policy = self.path / "tools.json"
        self.scope = self.path / "expected.json"
        self.sources = self.path / "sources.json"
        for file, obj in ((self.policy, REGISTRY), (self.scope, EXPECTED), (self.sources, SOURCES)):
            file.write_text(json.dumps(obj))

    def command(self, fmt="generic", extra=()):
        return [sys.executable, "-m", "toolslice", "-", str(self.policy),
                "--batch-format", fmt, "--expected-calls", str(self.scope),
                "--mcp-batch-sources", str(self.sources), *extra]

    def invoke(self, fmt="generic", calls=CALLS, extra=()):
        return subprocess.run(self.command(fmt, extra), input=json.dumps(calls).encode(),
                              cwd=ROOT, capture_output=True)

    def test_all_formats_exact_bytes(self):
        for fmt in ADAPTERS:
            expected = project_mcp_batch_payload(CALLS, REGISTRY, sources=SOURCES,
                                                 expected_calls=EXPECTED, format=fmt)
            result = self.invoke(fmt, extra=["--max-bytes", str(len(expected))])
            self.assertEqual((result.returncode, result.stdout, result.stderr),
                             (0, expected+b"\n", b""))
            self.assertNotIn(b"PRIVATE", result.stdout)
            refused = self.invoke(fmt, extra=["--max-bytes", str(len(expected)-1)])
            self.assertEqual((refused.returncode, refused.stdout), (1, b""))

    def test_report_scoped_mcp_batches(self):
        for fmt in ADAPTERS:
            expected = project_mcp_batch_payload(CALLS, REGISTRY, sources=SOURCES,
                                                 expected_calls=EXPECTED, format=fmt)
            result = self.invoke(fmt, extra=["--report","--max-bytes",str(len(expected))])
            self.assertEqual((result.returncode,result.stdout),(0,expected+b"\n"))
            self.assertEqual(json.loads(result.stderr), {
                "format":fmt,"calls":len(EXPECTED),"output_bytes":len(expected),
                "max_bytes":len(expected),"remaining_bytes":0})
            self.assertNotIn(b"PRIVATE",result.stderr)
            refused = self.invoke(fmt, CALLS[:1], extra=["--report"])
            self.assertEqual((refused.returncode,refused.stdout),(2,b""))
            self.assertNotIn(b'"output_bytes"',refused.stderr)

    def test_all_formats_refuse_incomplete_and_invalid_results(self):
        bad = (CALLS[:1], CALLS+CALLS[:1],
               [CALLS[0], {**CALLS[1], "tool": "search"}],
               [CALLS[0], {**CALLS[1], "call_id": "unexpected"}],
               [CALLS[0], {**CALLS[1], "result": {"resultType": "input_required",
                                                "requestState": "PRIVATE"}}],
               [CALLS[0], {**CALLS[1], "result": {"content": [], "isError": True,
                                                "_meta": {"detail": "PRIVATE"}}}],
               [{**CALLS[0], "result": {"content": [{"type": "text", "text":
                  '{"id":1,"PRIVATE":1,"PRIVATE":2}'}]}}, CALLS[1]])
        for fmt in ADAPTERS:
            for calls in bad:
                r = self.invoke(fmt, calls)
                self.assertEqual((r.returncode, r.stdout),(2,b""))
                self.assertNotIn(b"PRIVATE", r.stderr)

    def test_independent_registry_required_and_options_do_not_disable_checks(self):
        for invalid in (None, {}, {"lookup": "structured"}, {"lookup": "structured","search":"auto"}):
            self.sources.write_text(json.dumps(invalid))
            r = self.invoke()
            self.assertEqual((r.returncode,r.stdout),(2,b""))
        self.sources.write_text(json.dumps(SOURCES))
        self.scope.write_text("null")
        self.assertEqual((self.invoke().returncode,self.invoke().stdout),(2,b""))
        self.scope.write_text(json.dumps(EXPECTED))
        for args in ([sys.executable,"-m","toolslice","-",str(self.policy),"--mcp-batch-sources",str(self.sources)],
                     self.command("anthropic",["--allow-tool-errors"]),
                     self.command("generic",["--mcp-batch-sources","-"])):
            result = subprocess.run(args,input=b"[]",cwd=ROOT,capture_output=True)
            self.assertEqual((result.returncode,result.stdout),(2,b""))
        self.sources.write_text('{"lookup":"structured","search":"text","search":"structured"}')
        self.assertEqual(self.invoke().returncode,2)

    def test_literal_token_budget(self):
        try:
            import tiktoken
        except ImportError:
            self.skipTest("optional tokenizer")
        expected = project_mcp_batch_payload(CALLS,REGISTRY,sources=SOURCES,
                                             expected_calls=EXPECTED,format="responses")
        cap = len(tiktoken.get_encoding("o200k_base").encode_ordinary(expected.decode()))
        good = self.invoke("responses",extra=["--encoding","o200k_base","--max-tokens",str(cap)])
        self.assertEqual((good.returncode,good.stdout),(0,expected+b"\n"))
        bad = self.invoke("responses",extra=["--encoding","o200k_base","--max-tokens",str(cap-1)])
        self.assertEqual((bad.returncode,bad.stdout),(1,b""))
        report = self.invoke("responses", extra=["--report","--encoding","o200k_base",
                                                 "--max-tokens",str(cap)])
        self.assertEqual((report.returncode,report.stdout),(0,expected+b"\n"))
        self.assertEqual(json.loads(report.stderr)["output_tokens"],cap)
        self.assertEqual(json.loads(report.stderr)["remaining_tokens"],0)
        refused = self.invoke("responses", extra=["--report","--encoding","o200k_base",
                                                  "--max-tokens",str(cap-1)])
        self.assertEqual((refused.returncode,refused.stdout),(1,b""))
        self.assertNotIn(b'"output_tokens"',refused.stderr)
