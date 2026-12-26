import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from toolslice import ContractError, compare_policies, compile_policy, project

ROOT = Path(__file__).resolve().parents[1]
INT = {"type":"integer"}
NUM = {"type":"number"}
STR = {"type":"string"}


def obj(fields, optional=()):
    return {"type":"object","fields":fields,"optional":list(optional)}


class CompatibilityTests(unittest.TestCase):
    def test_identical_and_field_order(self):
        a=obj({"x":INT,"y":STR},["y"])
        b=obj({"y":STR,"x":INT},["y"])
        self.assertEqual(compare_policies(compile_policy(a),b),{
            "old_accepts_new_outputs":True,"new_accepts_old_outputs":True,
            "old_consumer_issues":[],"new_consumer_issues":[]})

    def test_added_optional_field_breaks_closed_consumer(self):
        r=compare_policies(obj({"x":INT}),obj({"x":INT,"y":STR},["y"]))
        self.assertFalse(r["old_accepts_new_outputs"])
        self.assertTrue(r["new_accepts_old_outputs"])
        self.assertEqual(r["old_consumer_issues"],[{"path":"/y","code":"UNEXPECTED_FIELD"}])

    def test_removed_optional_field(self):
        r=compare_policies(obj({"x":INT,"y":STR},["y"]),obj({"x":INT}))
        self.assertTrue(r["old_accepts_new_outputs"])
        self.assertFalse(r["new_accepts_old_outputs"])

    def test_removed_required_breaks_both(self):
        r=compare_policies(obj({"x":INT,"y":STR}),obj({"x":INT}))
        self.assertFalse(r["old_accepts_new_outputs"])
        self.assertFalse(r["new_accepts_old_outputs"])
        self.assertEqual(r["old_consumer_issues"],[{"path":"/y","code":"REQUIRED_FIELD_NOT_GUARANTEED"}])

    def test_required_to_optional(self):
        r=compare_policies(obj({"x":INT}),obj({"x":INT},["x"]))
        self.assertFalse(r["old_accepts_new_outputs"])
        self.assertTrue(r["new_accepts_old_outputs"])

    def test_optional_to_required(self):
        r=compare_policies(obj({"x":INT},["x"]),obj({"x":INT}))
        self.assertTrue(r["old_accepts_new_outputs"])
        self.assertFalse(r["new_accepts_old_outputs"])

    def test_type_widen_and_narrow_strict(self):
        r=compare_policies(INT,NUM)
        self.assertFalse(r["old_accepts_new_outputs"])
        self.assertTrue(r["new_accepts_old_outputs"])
        self.assertEqual(r["old_consumer_issues"],[{"path":"","code":"TYPE_NOT_ACCEPTED","types":["float"]}])
        self.assertTrue(compare_policies(NUM,INT)["old_accepts_new_outputs"])
        self.assertFalse(compare_policies(NUM,{"type":"boolean"})["old_accepts_new_outputs"])

    def test_nullable_null_and_array(self):
        self.assertTrue(compare_policies({**STR,"nullable":True},{"type":"null"})["old_accepts_new_outputs"])
        self.assertFalse(compare_policies(STR,{**STR,"nullable":True})["old_accepts_new_outputs"])
        self.assertTrue(compare_policies({"type":"null","nullable":True},{"type":"null"})["new_accepts_old_outputs"])
        self.assertFalse(compare_policies({"type":"array","items":INT},{"type":"array","items":NUM})["old_accepts_new_outputs"])

    def test_nested_escaped_path(self):
        old=obj({"a/b":{"type":"array","items":obj({"a~b":INT})}})
        new=obj({"a/b":{"type":"array","items":obj({"a~b":NUM})}})
        self.assertEqual(compare_policies(old,new)["old_consumer_issues"],
                         [{"path":"/a~1b/*/a~0b","code":"TYPE_NOT_ACCEPTED","types":["float"]}])

    def test_invalid_policy_rejected(self):
        with self.assertRaises(ContractError):
            compare_policies(INT,{"type":"bogus"})

    def test_finite_independent_consumer_shape_oracle(self):
        from itertools import product
        policies=[obj({"x":INT}),obj({"x":NUM}),obj({"x":INT,"y":STR}),
                  obj({"x":INT,"y":STR},["y"]),obj({"x":INT},["x"]),
                  obj({"x":{**INT,"nullable":True}})]
        missing=object()
        payloads=[{k:v for k,v in zip(("x","y"),vals) if v is not missing}
                  for vals in product((missing,1,1.0,1.5,None,"x",True),repeat=2)]
        def accepts(value,policy):
            allowed=policy["fields"]
            required=set(allowed)-set(policy["optional"])
            if not required <= value.keys() <= allowed.keys():
                return False
            for key,field in value.items():
                child=allowed[key]
                if field is None and child.get("nullable"):
                    continue
                if type(field) not in {"integer":(int,),"number":(int,float),"string":(str,)}[child["type"]]:
                    return False
            return True
        for old,new in product(policies,repeat=2):
            possible=[]
            for source in payloads:
                try:
                    possible.append(project(source,new).value)
                except ContractError:
                    pass
            self.assertTrue(possible)
            oracle=all(accepts(v,old) for v in possible)
            self.assertEqual(compare_policies(old,new)["old_accepts_new_outputs"],oracle,(old,new))

    def test_cli_breaking_compatible_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/"a.json",Path(tmp)/"b.json"
            a.write_text(json.dumps(INT))
            for new,code in [(INT,0),(NUM,1),({"type":"bad"},2)]:
                with self.subTest(new=new):
                    b.write_text(json.dumps(new))
                    r=subprocess.run([sys.executable,"-m","toolslice","--compare",str(a),str(b)],
                                     cwd=ROOT,capture_output=True)
                    self.assertEqual(r.returncode,code,r.stderr)
                    if code!=2:
                        self.assertEqual(json.loads(r.stdout)["old_accepts_new_outputs"],code==0)
                    else:
                        self.assertEqual(r.stdout,b"")

    def test_cli_conflicting_flags(self):
        for flags in [("--schema",),("--report",),("--max-tokens","10"),("--max-bytes","10")]:
            r=subprocess.run([sys.executable,"-m","toolslice","--compare","examples/policy.json","examples/policy.json",*flags],
                             cwd=ROOT,capture_output=True)
            self.assertEqual(r.returncode,2)
            self.assertEqual(r.stdout,b"")
