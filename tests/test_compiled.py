import copy
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError
from pathlib import Path
import unittest

from toolslice import BudgetExceeded, CompiledPolicy, ContractError, compile_policy, output_schema, project

ROOT = Path(__file__).resolve().parents[1]


class CompiledTests(unittest.TestCase):
    def setUp(self):
        self.policy = {"type": "object", "fields": {
            "rows": {"type": "array", "items": {"type": "object", "fields": {
                "id": {"type": "integer"},
                "label": {"type": "string", "nullable": True}},
                "optional": ["label"]}},
            "has_more": {"type": "boolean"}}}
        self.raw = {"rows": [{"id": 1, "label": None, "secret": "omitted"}, {"id": 2}],
                    "has_more": True, "debug": 123}

    def test_dict_and_compiled_equivalence(self):
        compiled = compile_policy(self.policy)
        self.assertIsInstance(compiled, CompiledPolicy)
        self.assertIs(compile_policy(compiled), compiled)
        self.assertEqual(compiled.project(self.raw), project(self.raw, self.policy))
        self.assertEqual(project(self.raw, compiled), project(self.raw, self.policy))
        self.assertEqual(compiled.output_schema(), output_schema(self.policy))
        self.assertEqual(output_schema(compiled), output_schema(self.policy))

    def test_mutated_source_policy_cannot_change_snapshot(self):
        compiled = compile_policy(self.policy)
        before = compiled.output_schema()
        self.policy["fields"]["rows"]["items"]["fields"]["secret"] = {"type": "string"}
        self.policy["fields"]["rows"]["items"]["optional"].clear()
        self.policy["fields"]["has_more"]["type"] = "integer"
        self.assertEqual(compiled.output_schema(), before)
        self.assertEqual(compiled.project(self.raw).value,
                         {"rows": [{"id": 1, "label": None}, {"id": 2}], "has_more": True})
        with self.assertRaises(ContractError):
            project(self.raw, self.policy)

    def test_exported_schema_mutation_isolated(self):
        compiled = compile_policy(self.policy)
        schema = compiled.output_schema()
        schema["properties"]["rows"]["items"]["properties"]["id"]["type"] = "string"
        self.assertEqual(compiled.output_schema()["properties"]["rows"]["items"]["properties"]["id"]["type"], "integer")

    def test_frozen(self):
        compiled = compile_policy(self.policy)
        self.assertFalse(hasattr(compiled, "__dict__"))
        with self.assertRaises(FrozenInstanceError):
            compiled._root = None
        with self.assertRaises(FrozenInstanceError):
            compiled._root.kind = "array"

    def test_invalid_policy_rejected_at_compile_time(self):
        for policy in [None, {"type":"array","items":{"type":"unknown"}},
                       {"type":"integer","nullable":1},
                       {"type":"object","fields":{"\ud800":{"type":"string"}}}]:
            with self.subTest(policy=policy), self.assertRaises(ContractError):
                compile_policy(policy)

    def test_utf8_invalid_even_unselected(self):
        compiled = compile_policy(self.policy)
        for raw in [{**self.raw, "unused":"\ud800"}, {**self.raw, "\udfff":12}]:
            with self.assertRaises(ContractError):
                compiled.project(raw)

    def test_fail_closed(self):
        compiled = compile_policy(self.policy)
        with self.assertRaisesRegex(ContractError, "/rows/1/id"):
            compiled.project({"rows": [{"id":1}, {"label":"missing"}], "has_more":False})
        with self.assertRaises(BudgetExceeded):
            compiled.project(self.raw, max_bytes=1)
        for max_bytes in [True, 0, -1, 1.5]:
            with self.assertRaises(ContractError):
                compiled.project(self.raw, max_bytes=max_bytes)

    def test_parallel_projection_no_shared_result(self):
        compiled = compile_policy(self.policy)
        payloads = [{"rows":[{"id":i}], "has_more":False} for i in range(128)]
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(compiled.project, payloads))
        self.assertEqual([r.value["rows"][0]["id"] for r in results], list(range(128)))
        results[0].value["rows"][0]["id"] = 999
        self.assertEqual(compiled.project(payloads[0]).value["rows"][0]["id"], 0)

    def test_demo_exact(self):
        policy = json.loads((ROOT / "examples/policy.json").read_text())
        raw = json.loads((ROOT / "examples/issues.json").read_text())
        before = copy.deepcopy(raw)
        result = compile_policy(policy).project(raw)
        self.assertEqual(result.report(), {"source_bytes":33522, "output_bytes":1091,
                                           "saved_bytes":32431, "reduction_pct":96.75})
        self.assertEqual(raw, before)
