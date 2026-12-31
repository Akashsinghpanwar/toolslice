"""Local synthetic regression for projecting a GitHub API release page."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from toolslice import BudgetExceeded, ContractError, encode, project_json_payload


HERE = Path(__file__).resolve().parents[1] / "examples/github_releases"


class GitHubReleasePageTests(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads((HERE / "fixture.json").read_bytes())
        self.policy = json.loads((HERE / "policy.json").read_bytes())

    def test_exact_values_order_and_empty_arrays(self):
        result = json.loads(project_json_payload(encode(self.raw), self.policy))
        want = [{k: row[k] for k in ("id", "tag_name", "draft", "prerelease", "published_at")}
                | {"assets": [{k: asset[k] for k in ("id", "name", "size", "digest", "browser_download_url")}
                              for asset in row["assets"]]} for row in self.raw]
        self.assertEqual(result, want)
        self.assertEqual([a["id"] for a in result[0]["assets"]], [301, 300])
        self.assertIsNone(result[0]["assets"][0]["digest"])
        self.assertEqual(result[1]["assets"], [])
        self.assertNotIn("body", result[0])

    def test_missing_or_malformed_late_asset_fails_without_truncation(self):
        for key, value in (("size", None), ("size", True), ("digest", 123)):
            broken = copy.deepcopy(self.raw)
            broken[0]["assets"][-1][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ContractError):
                project_json_payload(encode(broken), self.policy)
        broken = copy.deepcopy(self.raw)
        del broken[0]["assets"][-1]["name"]
        with self.assertRaises(ContractError):
            project_json_payload(encode(broken), self.policy)

    def test_duplicate_key_even_in_removed_metadata_fails(self):
        raw = encode(self.raw).replace(b'"login":"example"', b'"login":"example","login":"other"', 1)
        with self.assertRaises(ContractError):
            project_json_payload(raw, self.policy)

    def test_exact_budget_and_cli_refusal(self):
        expected = project_json_payload(encode(self.raw), self.policy)
        self.assertEqual(project_json_payload(encode(self.raw), self.policy, max_bytes=len(expected)), expected)
        with self.assertRaises(BudgetExceeded):
            project_json_payload(encode(self.raw), self.policy, max_bytes=len(expected)-1)
        args = [sys.executable, "-m", "toolslice", str(HERE / "fixture.json"), str(HERE / "policy.json"), "--max-bytes"]
        good = subprocess.run(args + [str(len(expected))], capture_output=True)
        self.assertEqual(good.returncode, 0)
        self.assertEqual(good.stdout.rstrip(b"\r\n"), expected)
        bad = subprocess.run(args + [str(len(expected)-1)], capture_output=True)
        self.assertNotEqual(bad.returncode, 0)
        self.assertEqual(bad.stdout, b"")
