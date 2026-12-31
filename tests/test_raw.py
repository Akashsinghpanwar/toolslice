"""Raw JSON boundary parity and fail-closed regression tests."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from toolslice import (BudgetExceeded, ContractError, compile_policy, project_json_payload,
                       project_payload)

ROOT = Path(__file__).resolve().parents[1]
POLICY = {"type": "object", "fields": {"id": {"type": "integer"},
                                      "name": {"type": "string"}}}


class RawProjectionTests(unittest.TestCase):
    def test_text_and_bytes_exact_projection(self):
        raw = '{"id":7,"name":"£😀","optional":{"ignored":true}}'
        expected = project_payload(json.loads(raw), POLICY)
        for wire in (raw, raw.encode()):
            with self.subTest(type=type(wire)):
                self.assertEqual(project_json_payload(wire, compile_policy(POLICY),
                                                      max_input_bytes=len(raw.encode()),
                                                      max_bytes=len(expected)), expected)
                with self.assertRaises(BudgetExceeded):
                    project_json_payload(wire, POLICY, max_bytes=len(expected) - 1)
                with self.assertRaisesRegex(ContractError, "max_input_bytes"):
                    project_json_payload(wire, POLICY, max_input_bytes=len(raw.encode()) - 1)

    def test_reject_ambiguity_before_projection(self):
        ambiguous = [
            '{"id":7,"id":8,"name":"x"}',
            '{"id":7,"name":"x","discarded":{"key":1,"key":2}}',
            '{"id":7,"name":"x","discarded":[{"key":1,"key":2}]}',
            r'{"id":7,"\u0069d":8,"name":"x"}',
        ]
        for wire in ambiguous:
            with self.subTest(wire=wire):
                self.assertIsInstance(json.loads(wire), dict)
                with self.assertRaisesRegex(ContractError, "duplicate JSON key"):
                    project_json_payload(wire, POLICY)

    def test_invalid_wire_and_discarded_fields(self):
        invalid = [
            b'\xff', b'{"id":7,"name":"x","private":NaN}',
            b'{"id":7,"name":"x","private":Infinity}',
            b'{"id":7,"name":"x","private":1e999}',
            r'{"id":7,"name":"x","private":"\ud800"}',
            '{"id":7,"name":"x"} true', '{"id":7,"name":}',
            '{"id":7,"name":"x","private":' + '['*102 + '0' + ']'*102 + '}',
            '{"id":7,"name":"\ud800"}', {}, bytearray(b'{}'), None,
        ]
        for wire in invalid:
            with self.subTest(type=type(wire)), self.assertRaises(ContractError):
                project_json_payload(wire, POLICY)

    def test_bad_input_cap_rejects_before_decode(self):
        for cap in (True, 0, -1, 1.5, None):
            with patch("toolslice.raw.json.loads") as decoder:
                with self.assertRaises(ContractError):
                    project_json_payload(b'{}', POLICY, max_input_bytes=cap)
                decoder.assert_not_called()
        with patch("toolslice.raw.json.loads") as decoder:
            with self.assertRaises(ContractError):
                project_json_payload("😀", POLICY, max_input_bytes=3)
            decoder.assert_not_called()

    def test_error_does_not_echo_input(self):
        raw = '{"id":7,"name":"PRIVATE_MARKER",bad}'
        with self.assertRaises(ContractError) as exc:
            project_json_payload(raw, POLICY)
        self.assertNotIn("PRIVATE_MARKER", str(exc.exception))
        self.assertTrue(exc.exception.__suppress_context__)

    def test_raw_invalid_unicode_suppresses_decoder_cause(self):
        # Invalid unselected Unicode still fails before output. Its exception
        # object may hold the full source string, so don't chain it in logs.
        raw = r'{"id":7,"name":"x","private":"PRIVATE_MARKER\ud800"}'
        try:
            project_json_payload(raw, POLICY)
        except ContractError as exc:
            self.assertTrue(exc.__suppress_context__)
            self.assertNotIn("PRIVATE_MARKER", str(exc))
        else:
            self.fail("expected invalid-Unicode refusal")

    def test_cli_preserves_duplicate_refusal_no_output(self):
        raw = b'{"issues":[],"pagination":{"a":1,"a":2}}'
        result = subprocess.run(
            [sys.executable,"-m","toolslice","-","examples/policy.json"],
            input=raw, cwd=ROOT, capture_output=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertIn(b"duplicate JSON key", result.stderr)
        self.assertNotIn(raw, result.stderr)
