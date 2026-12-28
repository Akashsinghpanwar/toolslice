"""Self-contained consumer contract regression with the released ToolSlice API."""
from copy import deepcopy
import json
from pathlib import Path

from toolslice import BudgetExceeded, ContractError, compile_policy, compare_policies, encode, project_json_payload

HERE = Path(__file__).resolve().parent


def load(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def main():
    old, candidate = load("old-policy.json"), load("candidate-policy.json")
    report = compare_policies(old, candidate)
    if not report["old_accepts_new_outputs"]:
        raise AssertionError(f"Existing closed consumer may break: {report['old_consumer_issues']}")
    contract = compile_policy(candidate)
    raw = (HERE / "payload.json").read_bytes()
    expected = load("expected.json")
    # Maintain this contract and fixed hard limit independently of candidate output.
    limit = 120
    result = project_json_payload(raw, contract, max_bytes=limit)
    assert result == encode(expected), "Projection changed required fields, row order or values"
    assert len(result) <= limit
    broken = deepcopy(json.loads(raw))
    del broken["items"][-1]["status"]
    for label, data, size, error in [
        ("missing required field", json.dumps(broken), limit, ContractError),
        ("too-small budget", raw, len(result)-1, BudgetExceeded),
        ("duplicate omitted key", '{"items":[{"id":1,"status":"ready","debug":1,"debug":2}],"has_more":false}',
         limit, ContractError),
    ]:
        try:
            project_json_payload(data, contract, max_bytes=size)
        except error:
            print(f"PASS: refused {label}")
        else:
            raise AssertionError(f"FAIL: accepted {label}")
    print(f"PASS: {len(expected['items'])} rows, {len(result)} compact UTF-8 bytes, limit {limit}")


if __name__ == "__main__":
    main()
