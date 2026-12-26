import asyncio
from importlib.metadata import PackageNotFoundError, version
import json
import unittest

from toolslice import encode, project


try:
    AVAILABLE = all(version(name) == expected for name, expected in (
        ("langchain", "1.7.1"), ("langchain-core", "1.9.6"),
        ("fastmcp", "4.2.11"), ("mcp", "2.4.1"), ("tiktoken", "0.14.0")))
except PackageNotFoundError:
    AVAILABLE = False


@unittest.skipUnless(AVAILABLE, "optional LangChain MCP demo dependencies")
class LangChainMCPDemoTests(unittest.TestCase):
    def setUp(self):
        from examples.langchain_mcp_demo import load_fixture, settings
        self.raw, self.policy = load_fixture()
        old_mode = settings.telemetry_mode
        settings.telemetry_mode = "off"
        self.addCleanup(setattr, settings, "telemetry_mode", old_mode)

    def invoke(self, **kwargs):
        from examples.langchain_mcp_demo import invoke
        return asyncio.run(invoke(self.raw, self.policy, **kwargs))

    def test_message_text_projection_and_full_application_artifact(self):
        import tiktoken
        message = self.invoke(max_tokens=1989)
        self.assertEqual(message.status, "success")
        self.assertEqual(message.tool_call_id, "usgs-example")
        self.assertEqual(len(message.content_blocks), 1)
        block = message.content_blocks[0]
        self.assertEqual(block["type"], "text")
        actual_text = block["text"]
        expected = project(self.raw, self.policy).value
        self.assertEqual(actual_text.encode("utf-8"), encode(expected))
        artifact = message.artifact["structured_content"]
        self.assertEqual(artifact, self.raw)
        self.assertEqual([f["id"] for f in json.loads(actual_text)["features"]],
                         [f["id"] for f in artifact["features"]])
        self.assertEqual(len(artifact["features"]), 23)
        tokenizer = tiktoken.get_encoding("o200k_base")
        self.assertEqual(len(tokenizer.encode_ordinary(actual_text)), 1989)
        self.assertEqual(len(tokenizer.encode_ordinary(encode(artifact).decode("utf-8"))), 5940)
        self.assertNotIn('"nst"', actual_text)
        self.assertIn("nst", artifact["features"][0]["properties"])

    def assert_refused(self, message):
        from examples.langchain_mcp_demo import ERROR_TEXT
        self.assertEqual(message.status, "error")
        self.assertIsNone(message.artifact)
        self.assertEqual(len(message.content_blocks), 1)
        self.assertEqual(message.content_blocks[0]["text"], ERROR_TEXT)

    def test_one_below_token_limit_fails_closed(self):
        self.assert_refused(self.invoke(max_tokens=1988))

    def test_missing_required_field_fails_closed(self):
        del self.raw["features"][0]["properties"]["mag"]
        self.assert_refused(self.invoke())

    def test_invalid_artifact_shape_fails_closed(self):
        self.raw["type"] = "not-a-feature-collection"
        self.assert_refused(self.invoke())
