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

    def test_workflow_pins_release(self):
        workflow = (START / "workflow.yml").read_text()
        self.assertIn("toolslice-0.3.0-py3-none-any.whl#sha256=870f465f47e907097a715fd54aae01c19b27c6e8f98d7b42f6735eda48821339", workflow)
        self.assertIn("toolslice --compare tool-contract/old-policy.json tool-contract/candidate-policy.json",workflow)
        self.assertIn("python tool-contract/verify_projection.py",workflow)
