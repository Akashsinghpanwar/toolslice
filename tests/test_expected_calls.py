"""Verify originating-call coverage across provider-neutral and provider adapters."""
import unittest
from unittest.mock import patch

from examples.batch_demo import fixture, fixture_expected_calls
from toolslice import (ContractError, project_batch_payload,
                       project_bedrock_payload, project_responses_payload,
                       project_anthropic_payload)

OPTIONAL = (project_batch_payload, project_bedrock_payload, project_responses_payload)


class ExpectedCallsTests(unittest.TestCase):
    def test_exact_valid_scope_preserves_payload_and_result_order(self):
        calls, policies = fixture()
        expected = fixture_expected_calls()
        for adapter in OPTIONAL:
            for ordered in (calls, calls[::-1]):
                with self.subTest(adapter=adapter.__name__, order=ordered[0]["call_id"]):
                    old = adapter(ordered, policies)
                    self.assertEqual(adapter(ordered, policies, expected_calls=expected), old)
                    self.assertEqual(adapter(ordered, policies, expected_calls=expected,
                                             max_bytes=len(old)), old)

    def test_scope_failure_precedes_source_decoding_or_projection(self):
        calls, policies = fixture()
        expected = fixture_expected_calls()
        a, b = [{"call_id": c["call_id"], "tool": c["tool"],
                 "source_json": b"not JSON"} for c in calls]
        scenarios = (
            ([a], expected, 100),
            ([a, b, b], expected, 100),
            ([a, dict(b, call_id="extra")], expected, 100),
            ([a, dict(b, tool=a["tool"])], expected, 100),
            ([a, b], expected[:1], 100),
            ([a, b], [expected[0], expected[0]], 100),
            ([a, b], [], 100),
            ([a, b], [{"call_id": "issues-1", "tool": "list_issues", "source": {}}], 100),
            ([a, b], expected, 1),
            ([a, b], expected, True),
            ([a, b], "invalid", 100),
        )
        for adapter in (*OPTIONAL, project_anthropic_payload):
            for index, (results, scope, limit) in enumerate(scenarios):
                with self.subTest(adapter=adapter.__name__, scenario=index):
                    with patch("toolslice.batch._decode_json") as decode, \
                         patch("toolslice.batch._slice") as select:
                        with self.assertRaises(ContractError):
                            adapter(results, policies, expected_calls=scope, max_calls=limit)
                        decode.assert_not_called()
                        select.assert_not_called()

    def test_complete_scope_does_not_weaken_raw_validation(self):
        calls, policies = fixture()
        expected = fixture_expected_calls()
        calls[1] = {**expected[1], "source_json": b'{"duplicate":1,"duplicate":2}'}
        for adapter in (*OPTIONAL, project_anthropic_payload):
            with self.subTest(adapter=adapter.__name__):
                with self.assertRaisesRegex(ContractError, "duplicate JSON key"):
                    adapter(calls, policies, expected_calls=expected)
