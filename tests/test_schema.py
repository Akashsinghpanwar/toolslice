import json
from pathlib import Path
import subprocess
import sys
import unittest

from toolslice import ContractError, output_schema, project

ROOT = Path(__file__).resolve().parents[1]


class SchemaTests(unittest.TestCase):
    def setUp(self):
        self.policy = {"type":"object", "fields":{
            "id":{"type":"integer"},
            "label":{"type":"string", "nullable":True},
            "children":{"type":"array","items":{"type":"object","fields":{
                "enabled":{"type":"boolean"}, "detail":{"type":"null"}
            },"optional":["detail"]}}
        },"optional":["label"]}

    def test_nested_schema_exact(self):
        self.assertEqual(output_schema(self.policy), {
            "$schema":"https://json-schema.org/draft/2020-12/schema", "type":"object",
            "properties":{"id":{"type":"integer"},"label":{"type":["string","null"]},
                "children":{"type":"array","items":{"type":"object","properties":{
                    "enabled":{"type":"boolean"},"detail":{"type":"null"}},
                    "required":["enabled"],"additionalProperties":False}}},
            "required":["id","children"], "additionalProperties":False
        })

    def test_nullable_object_array_and_null(self):
        self.assertEqual(output_schema({"type":"array","nullable":True,"items":{"type":"null","nullable":True}})["type"],["array","null"])
        self.assertEqual(output_schema({"type":"array","nullable":True,"items":{"type":"null","nullable":True}})["items"],{"type":"null"})
        self.assertEqual(output_schema({"type":"object","nullable":True,"fields":{"x":{"type":"string"}}})["type"],["object","null"])

    def test_all_optional(self):
        self.assertEqual(output_schema({"type":"object","fields":{"x":{"type":"string"}},"optional":["x"]})["required"],[])

    def test_bad_contract_fails(self):
        for bad in [{"type":"object","fields":{}},{"type":"array","items":{"type":"unknown"}},
                    {"type":"object","fields":{"x":{"type":"integer"}},"optional":["typo"]}]:
            with self.subTest(bad=bad),self.assertRaises(ContractError):
                output_schema(bad)

    def test_schema_has_no_payload_values(self):
        raw={"id":123,"children":[{"enabled":True, "secret":"do not leak"}],"private":"do not leak"}
        result=project(raw,self.policy)
        self.assertNotIn("secret",json.dumps(output_schema(self.policy)))
        self.assertEqual(result.value,{"id":123,"children":[{"enabled":True}]})

    def test_cli_schema_matches_api(self):
        r=subprocess.run([sys.executable,"-m","toolslice","--schema","examples/policy.json"],
                         cwd=ROOT,capture_output=True)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(json.loads(r.stdout),output_schema(json.loads((ROOT/"examples/policy.json").read_text())))

    def test_conflicting_flags_fail(self):
        r=subprocess.run([sys.executable,"-m","toolslice","--schema","examples/policy.json","--max-bytes","3"],
                         cwd=ROOT,capture_output=True)
        self.assertEqual(r.returncode,2)
        self.assertEqual(r.stdout,b"")

    def test_projection_requires_policy(self):
        r=subprocess.run([sys.executable,"-m","toolslice","examples/issues.json"],cwd=ROOT,capture_output=True)
        self.assertEqual(r.returncode,2)
        self.assertEqual(r.stdout,b"")

    def test_external_schema_validator_if_installed(self):
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("optional jsonschema validator not installed")
        policy=json.loads((ROOT/"examples/policy.json").read_text())
        schema=output_schema(policy)
        Draft202012Validator.check_schema(schema)
        validator=Draft202012Validator(schema)
        for count in range(101):
            raw={"issues":[{"id":i,"title":f"issue {i}","state":"closed","extra":True}
                           for i in range(count)],"has_more":count%2==0,"other":0}
            with self.subTest(count=count):
                projected=project(raw,policy).value
                self.assertTrue(validator.is_valid(projected))
                self.assertEqual(len(projected["issues"]),count)
                self.assertFalse(validator.is_valid({**projected,"unauthorized_field":True}))
                self.assertFalse(validator.is_valid({"issues":projected["issues"]}))
