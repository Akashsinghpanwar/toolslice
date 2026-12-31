"""The copied CI starter exercises compatible and breaking policies."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / "examples/ci_starter"


class CIStarterTests(unittest.TestCase):
    def test_exact_projection_and_compatibility(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tool-contract"
            shutil.copytree(START, path)
            env = {**os.environ, "PYTHONPATH": str(ROOT)}
            for policy, expected in [("candidate-policy.json",0),("bad-policy.json",1)]:
                proc = subprocess.run([sys.executable,"-m","toolslice","--compare",
                                       "old-policy.json",policy],
                                      cwd=path, env=env, capture_output=True)
                self.assertEqual(proc.returncode,expected,proc.stderr)
                self.assertEqual(json.loads(proc.stdout)["old_accepts_new_outputs"],expected == 0)
            proc = subprocess.run([sys.executable,"verify_projection.py"], cwd=path, env=env,
                                  capture_output=True, check=True)
            self.assertIn(b"3 rows, 111 compact UTF-8 bytes", proc.stdout)
            self.assertIn(b"refused missing required field", proc.stdout)
            self.assertIn(b"refused duplicate omitted key", proc.stdout)

    def test_parallel_tool_starter(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tool-contract"
            shutil.copytree(START, path)
            env = {**os.environ, "PYTHONPATH": str(ROOT)}
            proc = subprocess.run([sys.executable, "verify_batch.py"], cwd=path,
                                  env=env, capture_output=True, check=True)
            for label, size in [("generic", 237), ("responses", 280),
                                ("bedrock", 276), ("anthropic", 298)]:
                self.assertIn(f"PASS {label}: 2 call IDs, 3 issue rows, {size} compact bytes".encode(), proc.stdout)
                for reason in ("missing result", "extra result", "duplicate result",
                               "wrong tool", "duplicate omitted key", "aggregate cap"):
                    self.assertIn(f"PASS {label}: refused {reason}".encode(), proc.stdout)
            # A value can remain type-correct yet violate the independent fixture.
            payload = json.loads((path / "payload.json").read_text())
            payload["items"][-1]["status"] = "changed"
            (path / "payload.json").write_text(json.dumps(payload))
            proc = subprocess.run([sys.executable, "verify_batch.py"], cwd=path,
                                  env=env, capture_output=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn(b"wire contents changed", proc.stderr)

    def test_mcp_parallel_starter(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tool-contract"
            shutil.copytree(START, path)
            env = {**os.environ, "PYTHONPATH": str(ROOT)}
            result = subprocess.run([sys.executable, "verify_mcp_batch.py"], cwd=path,
                                    env=env, capture_output=True, check=True)
            for label, size in [("generic", 237), ("responses", 280),
                                ("bedrock", 276), ("anthropic", 298)]:
                self.assertIn(f"PASS {label}: 2 complete MCP calls, {size} compact bytes".encode(),
                              result.stdout)
                for reason in ("missing call", "duplicate call", "execution error",
                               "unexpected representation", "duplicate omitted key"):
                    self.assertIn(f"PASS {label}: refused {reason}".encode(), result.stdout)

    def test_workflow_pins_release(self):
        workflow = (START / "workflow.yml").read_text()
        self.assertIn("toolslice-0.4.0-py3-none-any.whl#sha256=23e94f1a89a48b5a8215bc1e709acb2e0df82cbb0562b25e012527b407c86227", workflow)
        self.assertIn("toolslice --compare tool-contract/old-policy.json tool-contract/candidate-policy.json",workflow)
        self.assertIn("python tool-contract/verify_projection.py",workflow)
        self.assertIn("python tool-contract/verify_batch.py",workflow)
        self.assertIn("python tool-contract/verify_mcp_batch.py",workflow)
        self.assertIn("toolslice-0.4.0-py3-none-any.whl#sha256=23e94f1a89a48b5a8215bc1e709acb2e0df82cbb0562b25e012527b407c86227", (START/"README.md").read_text())
