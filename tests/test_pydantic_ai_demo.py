"""Check actual Pydantic AI tool-return parts and refusal before continuation."""
import importlib.util
import json
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from toolslice import ContractError, compile_policy
from toolslice.demo import load_demo

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(importlib.util.find_spec("pydantic_ai") and importlib.util.find_spec("tiktoken"),
                     "optional Pydantic AI and tokenizer")
class PydanticAITests(unittest.TestCase):
    def test_actual_tool_returns_preserve_identity_and_rows(self):
        from examples.pydantic_ai_demo import run_demo, CALL_ID
        from pydantic_ai import models
        import tiktoken
        tiktoken.get_encoding("o200k_base")  # public vocabulary warmup
        raw, policy = load_demo()
        with patch.object(models,"ALLOW_MODEL_REQUESTS",False), \
             patch("socket.socket.connect", side_effect=AssertionError("network attempted")):
            result = run_demo(raw, policy)
        self.assertEqual(result["before"]["call_id"],CALL_ID)
        self.assertEqual(result["after"]["call_id"],CALL_ID)
        self.assertEqual(json.loads(result["before"]["text"]),raw)
        self.assertEqual(result["after"]["text"].encode(),compile_policy(policy).payload(raw))
        self.assertEqual([r["id"] for r in json.loads(result["after"]["text"])["issues"]],
                         [r["id"] for r in raw["issues"]])
        self.assertEqual({k:v for k,v in result.items() if k not in ("before","after")},
                         {"source_bytes":33522,"output_bytes":1091,"source_tokens":4949,
                          "output_tokens":310,"source_rows":20,"output_rows":20})

    def test_refusal_never_returns_raw_or_continues(self):
        from examples.pydantic_ai_demo import run_demo, ERROR
        from pydantic_ai.messages import ToolReturnPart
        from pydantic_ai.models.function import FunctionModel
        raw, policy=load_demo()
        missing=deepcopy(raw); missing["issues"][0].pop("id")
        wrong_type=deepcopy(raw); wrong_type["issues"][0]["id"]=True
        for source, options in [(raw,{"max_bytes":1090}), (raw,{"max_tokens":309}),
                                (missing,{}), (wrong_type,{})]:
            with self.subTest(options=options), \
                 patch("examples.pydantic_ai_demo.encode", side_effect=AssertionError("raw comparator called")), \
                 patch.object(ToolReturnPart,"model_response_str",side_effect=AssertionError("model continuation")), \
                 patch.object(FunctionModel,"request",autospec=True,side_effect=FunctionModel.request) as requests:
                with self.assertRaisesRegex(ContractError,ERROR):
                    run_demo(source, policy, **options)
                self.assertEqual(requests.call_count,1)

    def test_standalone_cli(self):
        cmd=[sys.executable,"-m","examples.pydantic_ai_demo"]
        out=subprocess.run(cmd,cwd=ROOT,capture_output=True)
        self.assertEqual(out.returncode,0,out.stderr)
        self.assertEqual(json.loads(out.stdout)["output_tokens"],310)
        for options in [["--max-bytes","1090"],["--max-tokens","309"]]:
            refusal=subprocess.run(cmd+options,cwd=ROOT,capture_output=True)
            self.assertEqual(refusal.returncode,1,refusal.stderr)
            self.assertEqual(refusal.stdout,b"")
            self.assertIn(b"Tool result failed its projection contract.",refusal.stderr)
