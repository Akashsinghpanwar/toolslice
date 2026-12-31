"""Complete existing MCP results into one bounded continuation."""
import asyncio
from importlib.metadata import version, PackageNotFoundError
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from toolslice import (BudgetExceeded, ContractError, encode, project_mcp_batch_payload,
                       project_batch_payload, project_responses_payload,
                       project_anthropic_payload, project_bedrock_payload, project_chat_completions_payload, project)

POLICY = {"type": "object", "fields": {"id": {"type": "integer"}}}
REGISTRY = {"lookup": POLICY, "search": POLICY}
SOURCES = {"lookup": "structured", "search": "text"}
EXPECTED = [{"call_id": "a", "tool": "lookup"}, {"call_id": "b", "tool": "search"}]
WIRE = '{"id":8,"private":"PRIVATE"}'
CALLS = [
    {"call_id": "b", "tool": "search", "result": {"content": [{"type": "text", "text": WIRE}]}},
    {"call_id": "a", "tool": "lookup", "result": {
        "structuredContent": {"id": 7, "private": "PRIVATE"},
        "content": [{"type": "text", "text": "PRIVATE"}], "_meta": {"secret": "PRIVATE"}}},
]
ADAPTERS = {"generic": project_batch_payload, "responses": project_responses_payload,
            "anthropic": project_anthropic_payload, "bedrock": project_bedrock_payload, "chat-completions": project_chat_completions_payload}


class MCPBatchTests(unittest.TestCase):
    def run_batch(self, calls=CALLS, **kwargs):
        options = {"sources": SOURCES, "expected_calls": EXPECTED, **kwargs}
        return project_mcp_batch_payload(calls, REGISTRY, **options)

    def test_exact_provider_payloads_and_full_budget(self):
        normalized = [{"call_id": "b", "tool": "search", "source": {"id": 8}},
                      {"call_id": "a", "tool": "lookup", "source": {"id": 7}}]
        for format, adapter in ADAPTERS.items():
            expected = adapter(normalized, REGISTRY, expected_calls=EXPECTED)
            actual = self.run_batch(format=format, max_bytes=len(expected))
            self.assertEqual(actual, expected)
            self.assertNotIn(b"PRIVATE", actual)
            with self.assertRaises(BudgetExceeded):
                self.run_batch(format=format, max_bytes=len(expected)-1)

    def test_bad_coverage_refuses_before_reading_any_mcp_result(self):
        for bad in [CALLS[:1], CALLS + CALLS[:1], [CALLS[0], {**CALLS[1], "tool": "search"}],
                    [CALLS[0], {**CALLS[1], "call_id": "other"}]]:
            with patch("toolslice.mcp._mcp_source") as read:
                with self.assertRaises(ContractError):
                    self.run_batch(bad)
                read.assert_not_called()

    def test_errors_tasks_and_raw_duplicate_keys_refuse_whole_batch(self):
        for result in [
            {"content": [{"type": "text", "text": WIRE}], "isError": True},
            {"content": [{"type": "text", "text": WIRE}], "resultType": "task"},
            {"content": [{"type": "text", "text": '{"id":8,"id":9,"private":"PRIVATE"}'}]},
            {"content": [{"type": "text", "text": WIRE}], "structuredContent": {"id": 8}},
        ]:
            for format in ADAPTERS:
                with self.assertRaises(ContractError) as err:
                    self.run_batch([{**CALLS[0], "result": result}, CALLS[1]], format=format)
                self.assertNotIn("PRIVATE", str(err.exception))
        for sources in ({"lookup": "structured"}, {"lookup": "structured", "search": "auto"}):
            with self.assertRaises(ContractError):
                self.run_batch(sources=sources)

    def test_aggregate_utf8_text_cap(self):
        raw = '{"id":7,"private":"é"}'
        calls = [{"call_id": cid, "tool": tool, "result": {"content": [{"type": "text", "text": raw}]}}
                 for cid, tool in (("a", "lookup"), ("b", "search"))]
        sources = dict.fromkeys(REGISTRY, "text")
        exact = len(raw.encode()) * 2
        self.run_batch(calls, sources=sources, max_input_bytes=exact)
        with self.assertRaises(ContractError):
            self.run_batch(calls, sources=sources, max_input_bytes=exact-1)


try:
    MCP_SUPPORTED = version("mcp") == "1.29.0"
except PackageNotFoundError:
    MCP_SUPPORTED = False


@unittest.skipUnless(MCP_SUPPORTED, "optional MCP stdio SDK 1.29.0")
class RealMCPBatchTests(unittest.TestCase):
    def test_actual_mcp_to_all_provider_continuations(self):
        from examples.mcp_client_projection_demo import fetch
        root = Path(__file__).resolve().parents[1]
        raw, policy = [json.loads((root / "examples" / name).read_text())
                       for name in ("issues.json", "policy.json")]
        expected_value = project(raw, policy).value
        registry = {"list_issues": policy}
        expected = [{"call_id": cid, "tool": "list_issues"} for cid in ("call-a", "call-b")]
        for mode in ("structured", "text"):
            # Separate actual tool responses, mapped by the authorized fixture dispatcher.
            calls = [{**c, "result": asyncio.run(fetch(mode))} for c in reversed(expected)]
            normal = [{**c, "source": raw} for c in reversed(expected)]
            for format, adapter in ADAPTERS.items():
                output = project_mcp_batch_payload(calls, registry, sources={"list_issues": mode},
                                                   expected_calls=expected, format=format)
                self.assertEqual(output, adapter(normal, registry, expected_calls=expected))
                self.assertEqual(len(expected_value["issues"]), 20)
                self.assertEqual(len(output), {"generic": 2287, "responses": 2717,
                                               "anthropic": 2735, "bedrock": 2329, "chat-completions": 2697}[format])
                with self.assertRaises(BudgetExceeded):
                    project_mcp_batch_payload(calls, registry, sources={"list_issues": mode},
                                              expected_calls=expected, format=format, max_bytes=len(output)-1)
