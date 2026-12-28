"""Bundled walkthrough works without an example checkout or API key."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

from toolslice import project
from toolslice.demo import demo, load_demo

ROOT=Path(__file__).resolve().parents[1]


class InstalledDemoTests(unittest.TestCase):
    def test_bundled_input_matches_frozen_fixture(self):
        raw,policy=load_demo()
        self.assertEqual(raw,json.loads((ROOT/"examples/issues.json").read_text()))
        self.assertEqual(policy,json.loads((ROOT/"examples/policy.json").read_text()))
        result=project(raw,policy)
        self.assertEqual((result.source_bytes,result.output_bytes),(33522,1091))
        self.assertEqual(len(result.value["issues"]),20)

    def test_cli_default_and_exact_budget(self):
        cmd=[sys.executable,"-m","toolslice","--demo"]
        good=subprocess.run(cmd+["--max-bytes","1091"],cwd=ROOT,capture_output=True,check=True)
        self.assertEqual(good.stdout.decode().strip(),demo())
        self.assertIn(b"20/20",good.stdout)
        self.assertIn(b"33,522 bytes",good.stdout)
        self.assertEqual(good.stderr,b"")
        refused=subprocess.run(cmd+["--max-bytes","1090"],cwd=ROOT,capture_output=True)
        self.assertEqual(refused.returncode,1)
        self.assertEqual(refused.stdout,b"")
        for bad in (["examples/issues.json"],["--schema"],["--report"]):
            failed=subprocess.run(cmd+bad,cwd=ROOT,capture_output=True)
            self.assertEqual(failed.returncode,2)
            self.assertEqual(failed.stdout,b"")

    def test_missing_source_still_errors(self):
        failed=subprocess.run([sys.executable,"-m","toolslice"],cwd=ROOT,capture_output=True)
        self.assertEqual(failed.returncode,2)
        self.assertEqual(failed.stdout,b"")

    def test_optional_real_tokenizer(self):
        try:
            import tiktoken
        except ImportError:
            self.skipTest("optional tokenizer")
        good=demo(encoding="o200k_base",max_tokens=310)
        self.assertIn("4,949 -> 310",good)
        cmd=[sys.executable,"-m","toolslice","--demo","--encoding","o200k_base","--max-tokens","309"]
        refused=subprocess.run(cmd,cwd=ROOT,capture_output=True)
        self.assertEqual(refused.returncode,1)
        self.assertEqual(refused.stdout,b"")
