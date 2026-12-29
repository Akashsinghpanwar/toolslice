"""Explicit finite string domains: immutable, exact, schema-compatible."""
from copy import deepcopy
import importlib.util
import unittest

from toolslice import (ContractError, BudgetExceeded, compile_policy, compare_policies,
                       output_schema, policy_from_schema, project, project_json_payload)
from toolslice.demo import load_demo


class StringEnumTests(unittest.TestCase):
    def test_immutable_nested_enum_and_nullable(self):
        spec={"type":"string","enum":["open","closed",""],"nullable":True}
        policy=compile_policy({"type":"array","items":spec})
        spec["enum"].append("invalid")
        self.assertEqual(policy.project(["open",None,"","closed"]).value,["open",None,"","closed"])
        for source in [["invalid"],["OPEN"],[True],[1],[{}]]:
            with self.subTest(source=source),self.assertRaises(ContractError):
                policy.payload(source)
        self.assertEqual(project_json_payload(b'["open",null]',policy),b'["open",null]')
        with self.assertRaises(ContractError):
            project_json_payload(b'["invalid"]',policy)

    def test_invalid_native_enum(self):
        for spec in [
            {"type":"string","enum":[]},{"type":"string","enum":["a","a"]},
            {"type":"string","enum":[None]},{"type":"string","enum":"a"},
            {"type":"string","enum":[True]},{"type":"integer","enum":[1]},
            {"type":"array","items":{"type":"string"},"enum":["a"]},
        ]:
            with self.subTest(spec=spec),self.assertRaises(ContractError):
                compile_policy(spec)

    def test_schema_round_trip_and_const_nullable(self):
        for schema,accepted in [
            ({"type":"string","enum":["x","y"]},["x","y"]),
            ({"type":["string","null"],"enum":["x",None]},["x",None]),
            ({"anyOf":[{"type":"string","const":"x"},{"type":"null"}]},["x",None]),
            ({"type":"string","const":"x"},["x"]),
        ]:
            policy=policy_from_schema(schema)
            roundtrip=policy_from_schema(output_schema(policy))
            self.assertEqual(policy,roundtrip)
            for value in accepted:
                self.assertEqual(project(value,policy).value,value)
            for bad in ["invalid",1,True]:
                with self.assertRaises(ContractError):
                    project(bad,policy)
            if None not in accepted:
                with self.assertRaises(ContractError):
                    project(None,policy)

    def test_schema_never_weakens_unsupported_domains(self):
        for schema in [
            {"type":"string","enum":[]},{"type":"string","enum":["a","a"]},
            {"type":"string","enum":["a",None]},
            {"type":["string","null"],"enum":["a"]},
            {"type":"string","enum":["a",1]},
            {"type":"string","enum":[{}]},
            {"type":"string","const":1},
            {"type":"string","enum":["a"],"const":"a"},
            {"type":"string","enum":["a"],"pattern":"^x"},
            {"type":"integer","const":1},
        ]:
            with self.subTest(schema=schema),self.assertRaises(ContractError):
                policy_from_schema(schema)

    def test_compatibility_exact_domains(self):
        full={"type":"string"}
        closed={"type":"string","enum":["private-a","private-b"]}
        narrowed={"type":"string","enum":["private-a"]}
        broadened={"type":"string","enum":["private-a","private-b","private-c"]}
        for old,new,forward,reverse in [(full,closed,True,False),(closed,narrowed,True,False),
                                        (closed,broadened,False,True),(closed,closed,True,True)]:
            result=compare_policies(old,new)
            self.assertEqual(result["old_accepts_new_outputs"],forward)
            self.assertEqual(result["new_accepts_old_outputs"],reverse)
            self.assertNotIn("private-",str(result))
        nullable={**closed,"nullable":True}
        self.assertFalse(compare_policies(closed,nullable)["old_accepts_new_outputs"])
        self.assertTrue(compare_policies(nullable,closed)["old_accepts_new_outputs"])


@unittest.skipUnless(importlib.util.find_spec("pydantic"),"optional Pydantic consumer")
class PydanticEnumTest(unittest.TestCase):
    def test_real_pydantic_enum_and_literal(self):
        from examples.pydantic_consumer import EnumPage,project_enum_page
        raw,_=load_demo()
        for i,row in enumerate(raw["issues"]):
            row["previous_state"]=None if i%2 else "closed"
            row["record_type"]="issue"
        visible,parsed=project_enum_page(raw)
        self.assertEqual(len(parsed.issues),20)
        self.assertEqual(parsed.model_dump(mode="json"),{"issues":[
            {k:row[k] for k in ("id","state","previous_state","record_type")} for row in raw["issues"]]})
        self.assertEqual(project_enum_page(raw,max_bytes=len(visible))[0],visible)
        with self.assertRaises(BudgetExceeded):
            project_enum_page(raw,max_bytes=len(visible)-1)
        for key,value in [("state","merged"),("previous_state","unknown"),("record_type","comment")]:
            broken=deepcopy(raw)
            broken["issues"][19][key]=value
            with self.assertRaises(ContractError):
                project_enum_page(broken)
