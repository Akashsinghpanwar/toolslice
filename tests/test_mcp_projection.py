"""Project explicit authorized MCP JSON representations, never error content."""
import asyncio
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import subprocess
import sys
import unittest

from toolslice import BudgetExceeded, ContractError, project_mcp_payload

ROOT = Path(__file__).resolve().parents[1]
POLICY = {"type":"object","fields":{"id":{"type":"integer"}}}
RAW = {"id":7,"debug":"PRIVATE"}
STRUCTURED = {"isError":False,"structuredContent":RAW,"content":[{"type":"text","text":"PRIVATE alternative"}],
              "_meta":{"debug":"PRIVATE metadata"}}
TEXT = {"content":[{"type":"text","text":json.dumps(RAW)}]}


class MCPProjectionTests(unittest.TestCase):
    def test_explicit_sources_and_budget(self):
        for source,result in (("structured",STRUCTURED),("text",TEXT)):
            self.assertEqual(project_mcp_payload(result,POLICY,source=source,max_bytes=8),b'{"id":7}')
            with self.assertRaises(BudgetExceeded):
                project_mcp_payload(result,POLICY,source=source,max_bytes=7)
        self.assertEqual(project_mcp_payload({**STRUCTURED,"resultType":"complete"},POLICY,
                                             source="structured"),b'{"id":7}')
        self.assertEqual(project_mcp_payload({**STRUCTURED,"content":[{"type":"image","data":"PRIVATE"}]},
                                             POLICY,source="structured"),b'{"id":7}')

    def test_errors_tasks_and_representation_mismatch_fail_closed(self):
        for result,source in [(TEXT,"structured"),(STRUCTURED,"text"),
                              ({**STRUCTURED,"isError":True},"structured"),
                              ({**TEXT,"isError":1},"text"),({**TEXT,"isError":None},"text"),
                              ({**STRUCTURED,"resultType":"task"},"structured"),
                              ({**STRUCTURED,"task":{"id":"private"}},"structured"),
                              ({"structuredContent":RAW},"structured"),
                              ({**TEXT,"content":TEXT["content"]*2},"text"),
                              ({"content":[{"type":"image","text":json.dumps(RAW)}]},"text"),
                              ({"content":[{"type":"text","text":'{"id":7,"debug":{"x":1,"x":2}}'}]},"text"),
                              ({"content":[{"type":"text","text":"PRIVATE not JSON"}]},"text"),
                              ({**STRUCTURED,"structuredContent":{"id":"7"}},"structured")]:
            with self.subTest(source=source,result=result),self.assertRaises(ContractError) as err:
                project_mcp_payload(result,POLICY,source=source)
            self.assertNotIn("PRIVATE",str(err.exception))
        with self.assertRaises(ContractError):
            project_mcp_payload(TEXT,POLICY,source="text",max_input_bytes=5)
        with self.assertRaises(ContractError):
            project_mcp_payload(STRUCTURED,POLICY,source="auto")

    def test_cli_formats_and_refusal(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            policy=Path(tmp)/"policy.json"
            policy.write_text(json.dumps(POLICY))
            for source,result in (("structured",STRUCTURED),("text",TEXT)):
                args=[sys.executable,"-m","toolslice","-",str(policy),"--mcp-source",source]
                for value,code in ((result,0),({**result,"isError":True},2)):
                    p=subprocess.run(args,input=json.dumps(value).encode(),cwd=ROOT,capture_output=True)
                    self.assertEqual((p.returncode,p.stdout),(code,b'{"id":7}\n' if code==0 else b""))
                    self.assertNotIn(b"PRIVATE",p.stderr)
                p=subprocess.run(args+["--max-bytes","7"],input=json.dumps(result).encode(),cwd=ROOT,capture_output=True)
                self.assertEqual((p.returncode,p.stdout),(1,b""))


try:
    SDK_SUPPORTED = version("mcp") == "1.29.0"
except PackageNotFoundError:
    SDK_SUPPORTED = False


@unittest.skipUnless(SDK_SUPPORTED,"optional MCP stdio SDK 1.29.0")
class MCPClientIntegrationTests(unittest.TestCase):
    def test_actual_verbose_stdio_result_projected_at_client(self):
        from examples.mcp_client_projection_demo import fetch
        from toolslice import encode, project
        raw=json.loads((ROOT/"examples/issues.json").read_text())
        policy=json.loads((ROOT/"examples/policy.json").read_text())
        expected=project(raw,policy).value
        for mode in ("structured","text"):
            result=asyncio.run(fetch(mode))
            self.assertEqual(len(encode(json.loads(result["content"][0]["text"]))),33522)
            self.assertEqual(project_mcp_payload(result,policy,source=mode,max_bytes=1091),encode(expected))
            self.assertEqual(len(expected["issues"]),20)
            with self.assertRaises(BudgetExceeded):
                project_mcp_payload(result,policy,source=mode,max_bytes=1090)
        result=asyncio.run(fetch("error"))
        self.assertTrue(result["isError"])
        for mode in ("structured","text"):
            with self.assertRaises(ContractError):
                project_mcp_payload(result,policy,source=mode)
