"""Per-document input limit is enforced before projection, including sidecars."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from toolslice import ContractError
from toolslice.cli import _load
from test_mcp_batch import CALLS, EXPECTED, REGISTRY, SOURCES


ROOT = Path(__file__).resolve().parents[1]
POLICY = b'{"type":"object","fields":{"id":{"type":"integer"}}}'
SECRET = "PRIVATE-UNSELECTED-é"
RAW = (json.dumps({"id": 7, "debug": SECRET * 10}, ensure_ascii=False) + " \r\n").encode("utf-8")


class CliInputCapTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.policy = self.write("policy.json", POLICY)
        self.source = self.write("source.json", RAW)

    def write(self, name, data):
        p = self.root / name
        p.write_bytes(data)
        return str(p)

    def run_cli(self, args, limit, stdin=None):
        return subprocess.run([sys.executable, "-m", "toolslice", *args,
                               "--max-input-bytes", str(limit)],
                              input=stdin, cwd=ROOT, capture_output=True, timeout=20)

    def assert_refusal(self, result):
        self.assertEqual((result.returncode, result.stdout), (2, b""))
        self.assertIn(b"max_input_bytes", result.stderr)
        self.assertNotIn(b"PRIVATE", result.stderr)

    def test_file_and_stdin_exact_raw_utf8_size_and_independent_output_cap(self):
        for source, stdin in ((self.source, None), ("-", RAW)):
            with self.subTest(source=source):
                args = [source, self.policy, "--max-bytes", "8"]
                good = self.run_cli(args, len(RAW), stdin)
                self.assertEqual((good.returncode, good.stdout), (0, b'{"id":7}\n'))
                self.assert_refusal(self.run_cli(args, len(RAW)-1, stdin))
                too_small_output = self.run_cli([source, self.policy, "--max-bytes", "7"], len(RAW), stdin)
                self.assertEqual((too_small_output.returncode, too_small_output.stdout), (1, b""))

    def test_policy_and_schema_modes_capped_even_when_source_fits(self):
        small = self.write("tiny.json", b'{"id":7}')
        self.assert_refusal(self.run_cli([small, self.policy], len(POLICY)-1))
        self.assertEqual(self.run_cli([small, self.policy], len(POLICY)).returncode, 0)
        self.assert_refusal(self.run_cli(["--schema", self.policy], len(POLICY)-1))
        self.assertEqual(self.run_cli(["--schema", self.policy], len(POLICY)).returncode, 0)
        self.assert_refusal(self.run_cli(["--compare", self.policy, self.policy], len(POLICY)-1))
        self.assertEqual(self.run_cli(["--compare", self.policy, self.policy], len(POLICY)).returncode, 0)

    def test_batch_sidecars_are_independently_bounded(self):
        cap = 1024
        files = [self.write(name, json.dumps(obj).encode())
                 for name, obj in (("calls.json", CALLS), ("registry.json", REGISTRY),
                                   ("scope.json", EXPECTED), ("sources.json", SOURCES))]
        calls, policy, scope, sources = files
        args = [calls, policy, "--batch-format", "generic", "--expected-calls", scope,
                "--mcp-batch-sources", sources, "--report"]
        good = self.run_cli(args, cap)
        self.assertEqual(good.returncode, 0, good.stderr)
        for sidecar in files:
            with self.subTest(sidecar=sidecar):
                old = Path(sidecar).read_bytes()
                Path(sidecar).write_bytes(old.ljust(cap, b" "))
                exact = self.run_cli(args, cap)
                self.assertEqual((exact.returncode, exact.stdout), (0, good.stdout))
                Path(sidecar).write_bytes(old.ljust(cap+1, b" "))
                self.assert_refusal(self.run_cli(args, cap))
                Path(sidecar).write_bytes(old)

    def test_invalid_limits_rejected_before_read_and_demo_has_no_input(self):
        for limit in (0, -1, 10000001):
            result = self.run_cli(["missing-source", "missing-policy"], limit)
            self.assertEqual((result.returncode, result.stdout), (2, b""))
            self.assertIn(b"must be between", result.stderr)
        result = self.run_cli(["--demo"], 100)
        self.assertEqual((result.returncode, result.stdout), (2, b""))
        self.assertIn(b"--max-input-bytes", result.stderr)

    def test_loader_reads_only_limit_plus_one(self):
        stream = io.BytesIO(b" " * 10000)
        with patch("toolslice.cli.Path.open", return_value=stream), \
             patch.object(stream, "read", wraps=stream.read) as read:
            with self.assertRaisesRegex(ContractError, "max_input_bytes"):
                _load("not-used", 17)
            read.assert_called_once_with(18)
