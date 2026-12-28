"""Strict import of existing closed output schemas; no silent weakening."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from toolslice import ContractError, compare_policies, output_schema, policy_from_schema, project
from toolslice.demo import load_demo

ROOT = Path(__file__).resolve().parents[1]


class SchemaImportTests(unittest.TestCase):
    def test_bundled_round_trip_exact_projection_and_contract(self):
        raw, original = load_demo()
        policy = policy_from_schema(output_schema(original))
        self.assertEqual(output_schema(policy), output_schema(original))
        comparison = compare_policies(original, policy)
        self.assertTrue(comparison["old_accepts_new_outputs"])
        self.assertTrue(comparison["new_accepts_old_outputs"])
        self.assertEqual(project(raw, policy).value, project(raw, original).value)
        self.assertEqual(project(raw, policy).output_bytes,1091)

    def test_nested_nullable_optional_annotations_and_closed_objects(self):
        schema = {"$schema":"https://json-schema.org/draft/2020-12/schema",
                  "title":"Consumer output", "type":"object","additionalProperties":False,
                  "properties":{"items":{"type":["null","array"],"items":{
                      "type":["object","null"],"additionalProperties":False,
                      "properties":{"id":{"type":"integer","description":"Exact identifier"},
                                    "label":{"type":["string","null"]},
                                    "empty":{"type":"null"}},"required":["id"]}},
                      "flag":{"type":"boolean"}},"required":["items"]}
        policy = policy_from_schema(schema)
        self.assertEqual(project({"items":[{"id":4,"label":None,"extra":True},None],
                                  "unused":1},policy).value,
                         {"items":[{"id":4,"label":None},None]})
        self.assertEqual(project({"items":None},policy).value,{"items":None})
        self.assertEqual(output_schema(policy)["required"],["items"])
        self.assertNotIn("description",json.dumps(output_schema(policy)))
        with self.assertRaises(ContractError):
            project({"items":[{"id":4.0}]},policy)
        with self.assertRaises(ContractError):
            project({"items":[{}]},policy)

    def test_optional_omitted_required_and_scalar_types(self):
        p = policy_from_schema({"type":"object","properties":{"x":{"type":"number"}},
                                "additionalProperties":False})
        self.assertEqual(project({"other":1},p).value,{})
        self.assertEqual(project({"x":2.5},p).value,{"x":2.5})
        for schema,value in [({"type":"string"},"a"),({"type":"null"},None),({"type":"boolean"},False)]:
            self.assertEqual(project(value,policy_from_schema(schema)).value,value)

    def test_reject_unrepresentable_constraints(self):
        good = {"type":"object","properties":{"x":{"type":"string"}},
                "required":["x"],"additionalProperties":False}
        invalid = [
            {**good,"additionalProperties":True}, {"type":"object","properties":good["properties"]},
            {**good,"additionalProperties":0}, {**good,"properties":{}},
            {**good,"required":["other"]}, {**good,"required":["x","x"]},
            {**good,"$schema":"http://json-schema.org/draft-07/schema#"},
            {**good,"$defs":{}},{**good,"patternProperties":{}},{**good,"unevaluatedProperties":False},
            {"type":"string","enum":["x"]},{"type":"string","pattern":"^a"},
            {"type":"number","minimum":0},{"type":"array","items":{"type":"integer"},"minItems":1},
            {"type":"array","prefixItems":[{"type":"integer"}]},{"type":"array","items":True},
            {"type":"string","format":"email"},{"$ref":"#/x"},{"anyOf":[{"type":"string"}]},
            {"type":["string","integer"]},{"type":["null","null"]},{"type":["string"]},
            {"type":"string","title":4},True,
            {"type":"object","additionalProperties":False,"properties":{"x":{"type":"string","maxLength":3}}},
        ]
        for schema in invalid:
            with self.subTest(schema=schema),self.assertRaises(ContractError):
                policy_from_schema(schema)

    def test_cli_conversion_and_duplicate_key_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"schema.json"
            original=json.loads((ROOT/"examples/policy.json").read_text())
            path.write_text(json.dumps(output_schema(original)))
            cmd=[sys.executable,"-m","toolslice","--policy-from-schema",str(path)]
            result=subprocess.run(cmd,cwd=ROOT,capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(output_schema(json.loads(result.stdout)),output_schema(original))
            for extra in [["--report"],["--max-bytes","10"],["examples/policy.json"]]:
                invalid=subprocess.run(cmd+extra,cwd=ROOT,capture_output=True)
                self.assertEqual(invalid.returncode,2)
                self.assertFalse(invalid.stdout)
            path.write_text('{"type":"string","type":"integer"}')
            failed=subprocess.run(cmd,cwd=ROOT,capture_output=True)
            self.assertEqual(failed.returncode,2)
            self.assertFalse(failed.stdout)
