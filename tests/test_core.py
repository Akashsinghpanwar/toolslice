import json
from pathlib import Path
import subprocess
import sys
import unittest
from toolslice import BudgetExceeded, ContractError, encode, project

ROOT = Path(__file__).resolve().parents[1]
POLICY = {"type":"object","fields":{"id":{"type":"integer"},"name":{"type":"string"}},
          "optional":["name"]}

class ProjectionTests(unittest.TestCase):
    def test_exact_projection(self):
        original = {"id":7,"name":"test","private":"not selected"}
        result=project(original,POLICY)
        self.assertEqual(result.value,{"id":7,"name":"test"})
        self.assertIn("private",original)
        self.assertGreater(result.saved_bytes,0)

    def test_required_missing(self):
        with self.assertRaisesRegex(ContractError,"/id"):
            project({"name":"test"},POLICY)

    def test_optional_missing(self):
        self.assertEqual(project({"id":7},POLICY).value,{"id":7})

    def test_no_coercion(self):
        for bad in [True, "7", 7.0, None, []]:
            with self.subTest(bad=bad), self.assertRaises(ContractError):
                project({"id":bad},POLICY)

    def test_array_keeps_order_and_count(self):
        data=[{"id":2},{"id":1},{"id":2}]
        self.assertEqual(project(data,{"type":"array","items":POLICY}).value,data)

    def test_missing_in_second_array_item(self):
        with self.assertRaisesRegex(ContractError,"/1/id"):
            project([{"id":1},{}],{"type":"array","items":POLICY})

    def test_empty_array(self):
        self.assertEqual(project([],{"type":"array","items":POLICY}).value,[])

    def test_nested_extra_not_leaked(self):
        self.assertEqual(project({"rows":[{"id":7,"secret":"value"}]}, {"type":"object","fields":
            {"rows":{"type":"array","items":POLICY}}}).value,{"rows":[{"id":7}]})

    def test_null_explicit(self):
        self.assertIsNone(project(None,{"type":"string","nullable":True}).value)
        self.assertIsNone(project(None,{"type":"null"}).value)

    def test_utf8_budget_exact(self):
        result=project({"id":3,"name":"£😀"},POLICY)
        self.assertEqual(result.output_bytes,len(encode(result.value)))
        self.assertEqual(project(result.value,POLICY,max_bytes=result.output_bytes).value,result.value)
        with self.assertRaises(BudgetExceeded):
            project(result.value,POLICY,max_bytes=result.output_bytes-1)

    def test_invalid_budget(self):
        for value in [0,True,-1,1.5]:
            with self.subTest(value=value), self.assertRaises(ContractError):
                project({"id":1},POLICY,max_bytes=value)

    def test_invalid_policy_even_empty_array(self):
        with self.assertRaises(ContractError):
            project([],{"type":"array","items":{"type":"unknown"}})

    def test_invalid_source_nonfinite(self):
        with self.assertRaises(ContractError):
            project({"id":1,"other":float("nan")},POLICY)

    def test_invalid_policy_unknown_key(self):
        with self.assertRaises(ContractError):
            project({"id":1},{**POLICY,"extra":True})

    def test_optional_typo(self):
        with self.assertRaises(ContractError):
            project({"id":1},{**POLICY,"optional":["wrong"]})

    def test_number_distinct_from_boolean(self):
        with self.assertRaises(ContractError):
            project(False,{"type":"number"})

    def test_cli_example(self):
        result=subprocess.run([sys.executable,"-m","toolslice","examples/issues.json","examples/policy.json","--report"],
                              cwd=ROOT,capture_output=True)
        self.assertEqual(result.returncode,0,result.stderr)
        output=json.loads(result.stdout)
        self.assertEqual(len(output["issues"]),20)
        self.assertEqual(set(output["issues"][0]),{"id","title","state"})
        self.assertGreater(json.loads(result.stderr)["reduction_pct"],90)

    def test_cli_budget_no_output(self):
        result=subprocess.run([sys.executable,"-m","toolslice","examples/issues.json","examples/policy.json","--max-bytes","5"],
                              cwd=ROOT,capture_output=True)
        self.assertEqual(result.returncode,1)
        self.assertEqual(result.stdout,b"")

    def test_cli_duplicate_keys_no_output(self):
        result=subprocess.run([sys.executable,"-m","toolslice","-","examples/policy.json"],input=b'{"issues":[],"issues":[]}',
                              cwd=ROOT,capture_output=True)
        self.assertEqual(result.returncode,2)
        self.assertEqual(result.stdout,b"")
