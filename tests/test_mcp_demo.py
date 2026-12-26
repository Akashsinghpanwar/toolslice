import asyncio
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import unittest

from toolslice import output_schema, project

ROOT = Path(__file__).resolve().parents[1]


try:
    SDK_SUPPORTED = version("mcp") == "1.29.0"
except PackageNotFoundError:
    SDK_SUPPORTED = False


@unittest.skipUnless(SDK_SUPPORTED, "optional demo requires mcp==1.29.0")
class MCPDemoTests(unittest.TestCase):
    def test_actual_stdio_schema_and_response(self):
        from examples.mcp_client import call_demo
        tools, result = asyncio.run(call_demo(2000))
        policy = json.loads((ROOT / "examples/policy.json").read_text())
        raw = json.loads((ROOT / "examples/issues.json").read_text())
        expected = project(raw, policy).value
        self.assertEqual(len(tools), 1)
        self.assertEqual(tools[0].outputSchema, output_schema(policy))
        self.assertFalse(result.isError)
        self.assertEqual(result.structuredContent, expected)
        self.assertEqual(json.loads(result.content[0].text), expected)
        self.assertEqual(len(result.structuredContent["issues"]), 20)
        self.assertNotIn("description", result.content[0].text)

    def test_stdio_over_budget_no_raw_data(self):
        from examples.mcp_client import call_demo
        _, result = asyncio.run(call_demo(5))
        self.assertTrue(result.isError)
        self.assertIsNone(result.structuredContent)
        self.assertEqual(result.content[0].text, "The tool result did not satisfy its contract.")
