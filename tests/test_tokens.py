import json
from pathlib import Path
import subprocess
import sys
import unittest
import traceback
from types import SimpleNamespace
from unittest.mock import patch

from toolslice import (BudgetExceeded, ContractError, compile_policy, encode, project, project_payload,
                       project_batch_payload, project_responses_payload,
                       project_anthropic_payload, project_bedrock_payload)

ROOT = Path(__file__).resolve().parents[1]
POLICY = {"type":"object","fields":{"text":{"type":"string"}}}


class TokenContractTests(unittest.TestCase):
    def test_invalid_options(self):
        for kwargs in [{"max_tokens":10}, {"max_tokens":0,"encoding":"o200k_base"},
                       {"max_tokens":True,"encoding":"o200k_base"}, {"encoding":""},
                       {"encoding":123}]:
            with self.subTest(kwargs=kwargs),self.assertRaises(ContractError):
                project({"text":"hello"}, POLICY, **kwargs)

    def test_missing_optional_dependency(self):
        with patch.dict(sys.modules, {"tiktoken":None}):
            with self.assertRaisesRegex(ContractError, "optional tiktoken"):
                project({"text":"hello"}, POLICY, encoding="o200k_base")

    def test_tokenizer_error_traceback_does_not_repeat_source_or_projected_text(self):
        # A third-party tokenizer can include its input in an exception.
        # Exercise both reporting (sees original source) and payload-only
        # paths (sees selected text), without requiring the real dependency.
        class BrokenCodec:
            def encode_ordinary(self, text):
                raise ValueError("tokenizer failure: " + text)
        fake = SimpleNamespace(get_encoding=lambda _: BrokenCodec())
        data = {"text":"SELECTED_MARKER","unused":"DISCARDED_MARKER"}
        calls = [{"call_id":"test-call","tool":"lookup","source":data}]
        scope = [{"call_id":"test-call","tool":"lookup"}]
        registry = {"lookup":POLICY}
        def batch(fn):
            return lambda: fn(calls, registry, expected_calls=scope, encoding="o200k_base")
        invocations = [("project", lambda: project(data, POLICY, encoding="o200k_base")),
                       ("payload", lambda: project_payload(data, POLICY, encoding="o200k_base"))]
        invocations.extend((fn.__name__, batch(fn)) for fn in
                           (project_batch_payload, project_responses_payload,
                            project_anthropic_payload, project_bedrock_payload))
        for name, invoke in invocations:
            with self.subTest(fn=name), patch.dict(sys.modules, {"tiktoken":fake}):
                try:
                    invoke()
                except ContractError as exc:
                    trace = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
                    self.assertFalse("SELECTED_" + "MARKER" in trace)
                    self.assertFalse("DISCARDED_" + "MARKER" in trace)
                    self.assertTrue(exc.__suppress_context__)
                    self.assertEqual(str(exc), "could not initialize or use the requested tokenizer")
                else:
                    self.fail("expected refusal")

    def test_byte_budget_first(self):
        with patch.dict(sys.modules, {"tiktoken":None}):
            with self.assertRaisesRegex(BudgetExceeded, "bytes"):
                project({"text":"hello"}, POLICY, max_bytes=1, encoding="o200k_base")

    def test_cli_no_encoding_budget_fails(self):
        r=subprocess.run([sys.executable,"-m","toolslice","examples/issues.json","examples/policy.json",
                          "--max-tokens","100"],cwd=ROOT,capture_output=True)
        self.assertEqual(r.returncode,2)
        self.assertEqual(r.stdout,b"")


class RealTokenizerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import tiktoken
        except ImportError:
            raise unittest.SkipTest("optional tiktoken dependency not installed")
        cls.codec = tiktoken.get_encoding("o200k_base")

    def test_real_token_counts_and_exact_budget(self):
        source={"text":"£😀 hello <|endoftext|>","unused":"extra "*40}
        compiled=compile_policy(POLICY)
        result=compiled.project(source, encoding="o200k_base")
        self.assertEqual(result.source_tokens,len(self.codec.encode_ordinary(encode(source).decode())))
        self.assertEqual(result.output_tokens,len(self.codec.encode_ordinary(encode(result.value).decode())))
        self.assertEqual(result.report()["saved_tokens"],result.source_tokens-result.output_tokens)
        self.assertEqual(compiled.project(source,encoding="o200k_base",max_tokens=result.output_tokens),result)
        with self.assertRaisesRegex(BudgetExceeded, "tokens"):
            compiled.project(source,encoding="o200k_base",max_tokens=result.output_tokens-1)

    def test_invalid_encoding_fails(self):
        with self.assertRaisesRegex(ContractError, "requested tokenizer"):
            project({"text":"hello"},POLICY,encoding="unknown-encoding")

    def test_synthetic_example_real_counts(self):
        p=json.loads((ROOT/"examples/policy.json").read_text())
        source=json.loads((ROOT/"examples/issues.json").read_text())
        result=project(source,p,encoding="o200k_base")
        self.assertEqual(result.source_tokens,4949)
        self.assertEqual(result.output_tokens,310)
        self.assertEqual(result.report()["saved_tokens"],4639)

    def test_public_scientific_fixture_tokens(self):
        source=json.loads((ROOT/"examples/usgs/source.json").read_text())
        policy=json.loads((ROOT/"examples/usgs/policy.json").read_text())
        for encoding,before,after in [("o200k_base",5940,1989),("cl100k_base",5924,1967)]:
            with self.subTest(encoding=encoding):
                result=project(source,policy,encoding=encoding)
                self.assertEqual((result.source_tokens,result.output_tokens),(before,after))
                self.assertEqual(len(result.value["features"]),23)

    def test_cli_budget_no_output(self):
        r=subprocess.run([sys.executable,"-m","toolslice","examples/issues.json","examples/policy.json",
                          "--encoding","o200k_base","--max-tokens","309"],cwd=ROOT,capture_output=True)
        self.assertEqual(r.returncode,1,r.stderr)
        self.assertEqual(r.stdout,b"")

    def test_cli_valid_report(self):
        r=subprocess.run([sys.executable,"-m","toolslice","examples/issues.json","examples/policy.json",
                          "--encoding","o200k_base","--max-tokens","310","--report"],cwd=ROOT,capture_output=True)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(len(json.loads(r.stdout)["issues"]),20)
        self.assertEqual(json.loads(r.stderr)["output_tokens"],310)

    def test_payload_only_tokenizes_projected_json(self):
        from unittest.mock import Mock
        raw = {"text":"£😀 hello <|endoftext|>", "unused":"noise " * 1000}
        expected = encode(project(raw, POLICY).value)
        budget = len(self.codec.encode_ordinary(expected.decode()))
        codec = Mock(wraps=self.codec)
        with patch("tiktoken.get_encoding", return_value=codec):
            self.assertEqual(project_payload(raw,POLICY,encoding="o200k_base",
                                             max_tokens=budget),expected)
        codec.encode_ordinary.assert_called_once_with(expected.decode())
        with self.assertRaises(BudgetExceeded):
            project_payload(raw,POLICY,encoding="o200k_base",max_tokens=budget-1)
        with self.assertRaises(ContractError):
            project_payload(raw,POLICY,encoding="unknown-encoding")
