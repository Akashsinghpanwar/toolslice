"""Strict raw wire results compose with aggregate projection boundaries."""
import json
import unittest
from unittest.mock import patch

from examples.batch_demo import fixture
from toolslice import ContractError, project_batch_payload, project_responses_payload


class RawBatchTests(unittest.TestCase):
    def test_fixture_parity_and_aggregate_input_budget(self):
        calls, policies = fixture()
        wires = [json.dumps(c["source"], ensure_ascii=False).encode() for c in calls]
        raw = [{"call_id": c["call_id"], "tool": c["tool"], "source_json":w}
               for c,w in zip(calls,wires)]
        cap = sum(map(len,wires))
        for project in (project_batch_payload, project_responses_payload):
            self.assertEqual(project(raw,policies,max_input_bytes=cap), project(calls,policies))
            self.assertEqual(project([calls[0],raw[1]],policies,max_input_bytes=len(wires[1])),
                             project(calls,policies))
            # Individually each source fits; the batch fails before decoding.
            with patch("toolslice.batch._decode_json") as decoder:
                with self.assertRaisesRegex(ContractError,"raw batch exceeds"):
                    project(raw,policies,max_input_bytes=cap-1)
                decoder.assert_not_called()

    def test_raw_text_distinct_from_parsed_string_and_exact_utf8(self):
        policies={"t":{"type":"string"}}
        parsed=[{"call_id":"a","tool":"t","source":"é"}]
        raw=[{"call_id":"a","tool":"t","source_json":'"é"'}]
        self.assertEqual(project_batch_payload(raw,policies,max_input_bytes=4),
                         project_batch_payload(parsed,policies))
        with self.assertRaises(ContractError):
            project_batch_payload(raw,policies,max_input_bytes=3)
        self.assertNotEqual(project_batch_payload([dict(parsed[0],source='"é"')],policies),
                            project_batch_payload(raw,policies))

    def test_invalid_second_raw_refuses_without_serialization(self):
        policies={"t":{"type":"object","fields":{"id":{"type":"integer"}}}}
        good={"call_id":"a","tool":"t","source_json":b'{"id":1}'}
        for raw in (b'{"id":2,"omitted":{"key":1,"key":2}}',b'{"id":2,"x":NaN}',
                    b'{"id":2,"x":"\xff"}',b'{"id":', "\ud800", [], None):
            for project in (project_batch_payload,project_responses_payload):
                with self.subTest(raw=raw,project=project),patch("toolslice.batch.encode") as serializer:
                    with self.assertRaises(ContractError):
                        project([good,{"call_id":"b","tool":"t","source_json":raw}],policies)
                    serializer.assert_not_called()

    def test_both_sources_and_invalid_limit_refused(self):
        policies={"t":{"type":"integer"}}
        call={"call_id":"a","tool":"t","source":1}
        for bad in [dict(call,source_json=b'1'),{"call_id":"a","tool":"t"}]:
            with self.assertRaises(ContractError):
                project_batch_payload([bad],policies)
        for invalid in (0,True,-1,1.0):
            with self.assertRaises(ContractError):
                project_batch_payload([call],policies,max_input_bytes=invalid)
