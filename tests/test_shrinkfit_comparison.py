"""Test the fidelity scorer and the pinned real comparator when installed."""
import importlib.util
import unittest
from copy import deepcopy

from examples.compare_shrinkfit import fidelity
from toolslice.demo import load_demo


class FidelityTests(unittest.TestCase):
    def test_row_count_is_not_field_fidelity(self):
        raw, _ = load_demo()
        preview = {"issues": [{"title": r["title"]} for r in raw["issues"]],
                   "has_more": raw["has_more"]}
        result = fidelity(raw, preview)
        self.assertEqual(result["object_rows"], 20)
        self.assertEqual(result["unique_ids"], 0)
        self.assertEqual(result["exact_required_rows"], 0)
        self.assertFalse(result["ordered_complete_ids"])

    def test_wrong_type_and_reordered_ids(self):
        raw, _ = load_demo()
        changed = deepcopy(raw)
        changed["issues"][0]["id"] = True
        self.assertEqual(fidelity(raw, changed)["exact_required_rows"], 19)
        changed = {**raw, "issues": list(reversed(raw["issues"]))}
        self.assertEqual(fidelity(raw, changed)["exact_required_rows"], 20)
        self.assertFalse(fidelity(raw, changed)["ordered_complete_ids"])


@unittest.skipUnless(all(importlib.util.find_spec(name) for name in
                         ("mcp_compressor", "mcp", "tiktoken")),
                     "optional real MCP compressor and tokenizer")
class ActualShrinkfitTests(unittest.TestCase):
    def test_preview_and_recovery(self):
        from examples.compare_shrinkfit import compare
        data = compare((1091, 1200, 2000))
        self.assertEqual(data["toolslice"]["tokens"], 310)
        self.assertEqual(data["toolslice"]["exact_required_rows"], 20)
        self.assertTrue(all(data["toolslice_refusals"].values()))
        self.assertEqual([(r["tokens"], r["exact_required_rows"]) for r in data["shrinkfit"]],
                         [(261, 1), (264, 0), (424, 20)])
        for result in data["shrinkfit"]:
            self.assertTrue(result["recovery_exact"])
            self.assertEqual(result["recovery"]["tokens"], 4949)
            self.assertEqual(result["backend_calls_after_recovery"], 1)
