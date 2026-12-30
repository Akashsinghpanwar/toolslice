"""Run byte-faithful installed projections outside the checkout on Linux/Windows."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def wire(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def main():
    cli = shutil.which("toolslice")
    if cli is None:
        raise RuntimeError("install the wheel and put its console script on PATH")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "tool data café"
        work.mkdir()
        policy = {"type":"object","fields":{"id":{"type":"integer"},"name":{"type":"string"}}}
        rows = {"items":[{"id":7,"name":"返金 ✅","discard":"PRIVATE"},
                         {"id":8,"name":"café £","discard":"PRIVATE"}]}
        array_policy = {"type":"object","fields":{"items":{"type":"array","items":policy}}}
        expected = {"items":[{"id":7,"name":"返金 ✅"},{"id":8,"name":"café £"}]}
        scope = [{"call_id":"call-1","tool":"lookup"},{"call_id":"call-2","tool":"lookup"}]
        calls = [{**s,"source":r} for s,r in zip(reversed(scope),rows["items"])]
        paths = {}
        for name, data in (("source",rows),("policy",array_policy),("scope",scope),
                           ("registry",{"lookup":policy}),("calls",calls)):
            paths[name] = work / (name + ".json")
            paths[name].write_bytes(wire(data))

        def run(*args, rc=0, encoding="cp1252:strict", input=None):
            env = dict(os.environ,PYTHONIOENCODING=encoding)
            env.pop("PYTHONPATH",None)
            result = subprocess.run([cli,*map(str,args)],cwd=tmp,env=env,
                                    input=input,capture_output=True)
            assert result.returncode == rc, result.stderr
            if rc:
                assert not result.stdout and b"PRIVATE" not in result.stderr
            return result

        payload = wire(expected)
        for encoding in ("cp1252:strict","utf-16:strict"):
            good = run(paths["source"],paths["policy"],"--report","--max-bytes",len(payload),
                       encoding=encoding)
            assert good.stdout == payload+b"\n"
            report = json.loads(good.stderr.decode("utf-8"))
            assert report["output_bytes"] == len(payload)
            assert report["source_bytes"] == len(wire(rows))
            assert b"PRIVATE" not in good.stderr
            stdin = run("-",paths["policy"],input=wire(rows),encoding=encoding)
            assert stdin.stdout == good.stdout and not stdin.stderr
        run(paths["source"],paths["policy"],"--max-bytes",len(payload)-1,rc=1)
        run("-",paths["policy"],input=b'{"items":[],"private":{"x":1,"x":2}}',rc=2)

        projected = [{"call_id":s["call_id"],"tool":"lookup","output":r}
                     for s,r in zip(reversed(scope),expected["items"])]
        expected_wire = {
            "generic": projected,
            "responses": [{"type":"function_call_output","call_id":r["call_id"],
                           "output":wire(r["output"]).decode("utf-8")} for r in projected],
            "bedrock": {"role":"user","content":[{"toolResult":{"toolUseId":r["call_id"],
                         "content":[{"json":r["output"]}]}} for r in projected]},
            "anthropic": {"role":"user","content":[{"type":"tool_result","tool_use_id":r["call_id"],
                            "content":wire(r["output"]).decode("utf-8")} for r in projected]},
        }
        for fmt,spec in expected_wire.items():
            expected_bytes=wire(spec)
            args=(paths["calls"],paths["registry"],"--batch-format",fmt,
                  "--expected-calls",paths["scope"],"--report")
            good=run(*args,"--max-bytes",len(expected_bytes),encoding="utf-16:strict")
            assert good.stdout == expected_bytes+b"\n",fmt
            assert json.loads(good.stderr.decode("utf-8")) == {
                "format":fmt,"calls":2,"output_bytes":len(expected_bytes),
                "max_bytes":len(expected_bytes),"remaining_bytes":0}
            run(*args,"--max-bytes",len(expected_bytes)-1,rc=1)
        paths["calls"].write_bytes(wire(calls[:1]))
        run(paths["calls"],paths["registry"],"--batch-format","responses",
            "--expected-calls",paths["scope"],"--report",rc=2)
        print("Installed CLI: Unicode files/stdin, UTF-8 reports, all four batch envelopes PASS")


if __name__ == "__main__":
    main()
