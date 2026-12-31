"""CLI batch envelopes are exact, independently scoped, and fail closed."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from toolslice import (project_batch_payload, project_responses_payload,
                       project_bedrock_payload, project_anthropic_payload, project_chat_completions_payload)

ROOT = Path(__file__).resolve().parents[1]
ADAPTERS = {"generic": project_batch_payload, "responses": project_responses_payload,
            "bedrock": project_bedrock_payload, "anthropic": project_anthropic_payload, "chat-completions": project_chat_completions_payload}
EXPECTED = [{"call_id": "call-1", "tool": "lookup"}, {"call_id": "call-2", "tool": "lookup"}]
CALLS = [{**EXPECTED[1], "source_json": '{"id":8,"debug":"discard"}'},
         {**EXPECTED[0], "source": {"id": 7, "debug": "discard"}}]
POLICIES = {"lookup": {"type": "object", "fields": {"id": {"type": "integer"}}}}


class BatchCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.policy = self.path / "policy.json"
        self.policy.write_text(json.dumps(POLICIES))
        self.scope = self.path / "expected.json"
        self.scope.write_text(json.dumps(EXPECTED))

    def invoke(self, fmt="generic", calls=CALLS, extra=(), scope=None):
        return subprocess.run([sys.executable, "-m", "toolslice", "-", str(self.policy),
                               "--batch-format", fmt, "--expected-calls",
                               str(self.scope if scope is None else scope), *extra],
                              input=json.dumps(calls).encode(), cwd=ROOT, capture_output=True)

    def test_all_adapters_and_exact_byte_budgets(self):
        for fmt, adapter in ADAPTERS.items():
            with self.subTest(fmt=fmt):
                expected = adapter(CALLS, POLICIES, expected_calls=EXPECTED)
                good = self.invoke(fmt, extra=["--max-bytes", str(len(expected))])
                self.assertEqual(good.returncode, 0, good.stderr)
                self.assertEqual(good.stdout, expected + b"\n")
                self.assertEqual(good.stderr, b"")
                refused = self.invoke(fmt, extra=["--max-bytes", str(len(expected)-1)])
                self.assertEqual((refused.returncode, refused.stdout), (1,b""))

    def test_report_all_formats_no_raw_data_and_same_payload(self):
        for fmt, adapter in ADAPTERS.items():
            with self.subTest(format=fmt):
                expected = adapter(CALLS, POLICIES, expected_calls=EXPECTED)
                cap = len(expected) + 10
                good = self.invoke(fmt, extra=["--report", "--max-bytes", str(cap)])
                self.assertEqual((good.returncode, good.stdout), (0, expected+b"\n"))
                self.assertEqual(json.loads(good.stderr), {
                    "format": fmt, "calls": 2, "output_bytes": len(expected),
                    "max_bytes": cap, "remaining_bytes": 10})
                self.assertNotIn(b"discard", good.stderr)
                no_cap = self.invoke(fmt, extra=["--report"])
                self.assertEqual(json.loads(no_cap.stderr), {
                    "format": fmt, "calls": 2, "output_bytes": len(expected)})
                for calls, extra, rc in ((CALLS, ["--max-bytes", str(len(expected)-1)], 1),
                    (CALLS[:1], [], 2), (CALLS, ["--max-tokens", "10"], 2)):
                    refused = self.invoke(fmt, calls, extra=["--report", *extra])
                    self.assertEqual((refused.returncode, refused.stdout), (rc, b""))
                    self.assertNotIn(b'"output_bytes"', refused.stderr)

    def test_all_adapters_refuse_incomplete_duplicate_extra_wrong_and_ambiguous(self):
        cases = [CALLS[:1], CALLS + CALLS[:1],
                 [CALLS[0], {**CALLS[1], "call_id": "unexpected"}],
                 [CALLS[0], {**CALLS[1], "tool": "wrong"}],
                 [CALLS[0], {**EXPECTED[0], "source_json": '{"id":7,"PRIVATE":1,"PRIVATE":2}'}]]
        for fmt in ADAPTERS:
            for calls in cases:
                with self.subTest(fmt=fmt,calls=calls):
                    r=self.invoke(fmt,calls)
                    self.assertEqual((r.returncode,r.stdout),(2,b""))
                    self.assertNotIn(b"PRIVATE",r.stderr)

    def test_expected_scope_cannot_be_disabled(self):
        for fmt in ADAPTERS:
            for scope in (None, [], {}, "not-a-list"):
                self.scope.write_text(json.dumps(scope))
                r=self.invoke(fmt)
                self.assertEqual((r.returncode,r.stdout),(2,b""))

    def test_invalid_option_combinations(self):
        for args in (
            ["-",str(self.policy),"--batch-format","generic"],
            ["-",str(self.policy),"--expected-calls",str(self.scope)],
            ["-",str(self.policy),"--batch-format","generic","--expected-calls","-"],
            ["--demo","--expected-calls",str(self.scope)],
        ):
            r=subprocess.run([sys.executable,"-m","toolslice",*args],input=b"{}",cwd=ROOT,capture_output=True)
            self.assertEqual((r.returncode,r.stdout),(2,b""))

    def test_outer_duplicate_refused_before_projection(self):
        raw=b'[{"call_id":"call-1","tool":"lookup","source":{"id":7,"PRIVATE":1,"PRIVATE":2}}]'
        r=subprocess.run([sys.executable,"-m","toolslice","-",str(self.policy),"--batch-format","generic",
                          "--expected-calls",str(self.scope)],input=raw,cwd=ROOT,capture_output=True)
        self.assertEqual((r.returncode,r.stdout),(2,b""))
        self.assertNotIn(b"PRIVATE",r.stderr)

    def test_literal_token_budget(self):
        try:
            import tiktoken
        except ImportError:
            self.skipTest("optional tokenizer")
        encoding = tiktoken.get_encoding("o200k_base")
        for fmt, adapter in ADAPTERS.items():
            expected = adapter(CALLS, POLICIES, expected_calls=EXPECTED)
            cap = len(encoding.encode_ordinary(expected.decode()))
            good = self.invoke(fmt, extra=["--encoding","o200k_base","--max-tokens",str(cap)])
            self.assertEqual((good.returncode,good.stdout),(0,expected+b"\n"),good.stderr)
            bad = self.invoke(fmt, extra=["--encoding","o200k_base","--max-tokens",str(cap-1)])
            self.assertEqual((bad.returncode,bad.stdout),(1,b""))
            report = self.invoke(fmt, extra=["--report", "--encoding", "o200k_base",
                                             "--max-tokens", str(cap)])
            self.assertEqual((report.returncode,report.stdout),(0,expected+b"\n"))
            self.assertEqual(json.loads(report.stderr), {
                "format":fmt,"calls":2,"output_bytes":len(expected),
                "encoding":"o200k_base","output_tokens":cap,
                "max_tokens":cap,"remaining_tokens":0})
            refused = self.invoke(fmt, extra=["--report","--encoding","o200k_base",
                                              "--max-tokens",str(cap-1)])
            self.assertEqual((refused.returncode,refused.stdout),(1,b""))
            self.assertNotIn(b'"output_tokens"',refused.stderr)
            invalid = self.invoke(fmt, extra=["--report","--encoding","not-real"])
            self.assertEqual((invalid.returncode,invalid.stdout),(2,b""))
