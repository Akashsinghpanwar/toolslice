import importlib.util
import json
from pathlib import Path
import re
import unittest

from toolslice import BudgetExceeded, project


ROOT = Path(__file__).resolve().parents[1]


class PlaygroundTests(unittest.TestCase):
    def test_embedded_fixture_projections_and_byte_thresholds(self):
        html = (ROOT / "docs/index.html").read_text(encoding="utf-8")
        payload = json.loads(re.search(
            r'<script id="playground-data" type="application/json">(.*?)</script>',
            html, re.S).group(1))
        for d in payload["datasets"]:
            with self.subTest(dataset=d["key"]):
                result = project(d["raw"], d["policy"])
                self.assertEqual(result.value, d["output"])
                self.assertEqual(result.source_bytes, d["metrics"]["source_bytes"])
                self.assertEqual(result.output_bytes, d["metrics"]["output_bytes"])
                self.assertEqual(d["source_rows"], d["output_rows"])
                self.assertEqual(project(d["raw"], d["policy"],
                                         max_bytes=result.output_bytes).value, d["output"])
                with self.assertRaises(BudgetExceeded):
                    project(d["raw"], d["policy"], max_bytes=result.output_bytes - 1)

    @unittest.skipUnless(importlib.util.find_spec("tiktoken"), "optional tokenizer")
    def test_generated_page_matches_actual_tokenizer_and_refusal(self):
        from examples.build_playground import build, datasets
        self.assertEqual(build(), (ROOT / "docs/index.html").read_text(encoding="utf-8"))
        for d in datasets()["datasets"]:
            count = d["metrics"]["output_tokens"]
            self.assertEqual(project(d["raw"], d["policy"], encoding="o200k_base",
                                     max_tokens=count).value, d["output"])
            with self.assertRaises(BudgetExceeded):
                project(d["raw"], d["policy"], encoding="o200k_base", max_tokens=count-1)
