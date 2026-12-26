import hashlib
import json
from pathlib import Path
import unittest

from toolslice import BudgetExceeded, ContractError, compile_policy, project

ROOT = Path(__file__).resolve().parents[1] / "examples" / "usgs"


class USGSFixtureTests(unittest.TestCase):
    def setUp(self):
        self.source = json.loads((ROOT/"source.json").read_text())
        self.policy = json.loads((ROOT/"policy.json").read_text())

    def test_provenance_and_usgs_only(self):
        p=json.loads((ROOT/"provenance.json").read_text())
        self.assertEqual(hashlib.sha256((ROOT/"source.json").read_bytes()).hexdigest(),p["fixture_sha256"])
        self.assertEqual(len(self.source["features"]),p["fixture_row_count"])
        self.assertEqual(p["query_row_count"],25)
        self.assertEqual(self.source["metadata"]["url"],p["query"])
        self.assertTrue(all(r["properties"]["sources"]==",us," and r["properties"]["net"]=="us" for r in self.source["features"]))

    def test_independent_projection_oracle(self):
        result=compile_policy(self.policy).project(self.source)
        expected={"type":self.source["type"],
                  "metadata":{k:self.source["metadata"][k] for k in ("generated","url","limit","offset")},
                  "features":[{"type":r["type"],"id":r["id"],"geometry":r["geometry"],
                               "properties":{k:r["properties"][k] for k in ("mag","magType","place","time","updated","status")}}
                              for r in self.source["features"]]}
        self.assertEqual(result.value,expected)
        self.assertEqual([r["id"] for r in result.value["features"]],[r["id"] for r in self.source["features"]])
        self.assertEqual(len(result.value["features"]),23)
        self.assertEqual(result.report(),{"source_bytes":16471,"output_bytes":5998,"saved_bytes":10473,"reduction_pct":63.58})

    def test_required_missing_and_budget_fail_closed(self):
        with self.assertRaises(BudgetExceeded):
            project(self.source,self.policy,max_bytes=5997)
        self.source["features"][3]["properties"].pop("mag")
        with self.assertRaisesRegex(ContractError,"/features/3/properties/mag"):
            project(self.source,self.policy)
