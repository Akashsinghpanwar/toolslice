"""Reproduce the skill's documented workflow with strict local CLI checks."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class AgentSkillTests(unittest.TestCase):
    def test_single_and_complete_provider_turn(self):
        skill = (ROOT/"skills/toolslice/SKILL.md").read_text(encoding="utf-8")
        policy, sample = [json.loads(x) for x in re.findall(r"```json\s*(.*?)```", skill, re.S)]
        commands = [line.strip() for line in skill.splitlines() if line.strip().startswith("toolslice ")]

        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            env = {**os.environ, "PYTHONPATH": str(ROOT)}

            def write(name, value):
                (d/name).write_text(json.dumps(value), encoding="utf-8")

            def run(prefix, code=0, cap=None):
                command = next(c for c in commands if c.startswith(prefix))
                args = command.split(" >")[0].split()[1:]
                if cap is not None:
                    args[args.index("--max-bytes")+1] = str(cap)
                r = subprocess.run([sys.executable,"-m","toolslice",*args], cwd=d,
                                   env=env, capture_output=True)
                self.assertEqual(r.returncode,code,r.stderr)
                if code:
                    self.assertEqual(r.stdout,b"")
                return r

            write("source.json",sample)
            write("policy.json",policy)
            expected = b'{"issues":[{"id":42,"status":"open"},{"id":17,"status":"closed"}]}'
            good = run("toolslice source.json")
            self.assertEqual(good.stdout,expected+b"\n")
            report = json.loads(good.stderr)
            self.assertEqual(report["output_bytes"],len(expected))
            self.assertGreater(report["source_bytes"],report["output_bytes"])
            self.assertNotIn(b"not needed",good.stdout+good.stderr)
            run("toolslice source.json",1,cap=len(expected)-1)
            sample["issues"][-1].pop("status")
            write("source.json",sample)
            run("toolslice source.json",2)
            (d/"source.json").write_text('{"issues":[],"debug":1,"debug":2}')
            run("toolslice source.json",2)

            write("old-policy.json",policy)
            compare = run("toolslice --compare")
            self.assertTrue(json.loads(compare.stdout)["old_accepts_new_outputs"])
            schema = json.loads(run("toolslice --schema").stdout)
            self.assertFalse(schema["additionalProperties"])

            scope = [{"call_id":"a","tool":"lookup"},{"call_id":"b","tool":"lookup"}]
            write("original-turn.json",{
                "status":"completed","output":[
                    {"type":"function_call","call_id":c["call_id"],"name":c["tool"],"arguments":"{}"}
                    for c in scope]})
            extracted = json.loads(run("toolslice original-turn.json").stdout)
            self.assertEqual(extracted,scope)
            write("scope.json",extracted)
            write("registry.json",{"lookup":{"type":"object","fields":{"id":{"type":"integer"}}}})
            calls = [{**scope[1],"source":{"id":8,"debug":"PRIVATE-fixture"}},
                     {**scope[0],"source":{"id":7,"debug":"PRIVATE-fixture"}}]
            write("calls.json",calls)
            r = run("toolslice calls.json")
            expected_wire = [{"type":"function_call_output","call_id":cid,"output":f'{{"id":{v}}}'}
                             for cid,v in (("b",8),("a",7))]
            wire = json.dumps(expected_wire,separators=(",",":")).encode()
            self.assertEqual(r.stdout,wire+b"\n")
            self.assertEqual(json.loads(r.stderr),{
                "format":"responses","calls":2,"output_bytes":len(wire),
                "max_bytes":2000,"remaining_bytes":2000-len(wire)})
            self.assertNotIn(b"PRIVATE-fixture",r.stdout+r.stderr)
            run("toolslice calls.json",1,cap=len(wire)-1)
            write("calls.json",calls[:1])
            run("toolslice calls.json",2)
