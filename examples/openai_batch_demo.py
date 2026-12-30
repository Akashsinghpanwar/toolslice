"""Offline multi-function Responses continuation with one serialized input budget."""
from __future__ import annotations

import argparse
import json
import sys

from toolslice import expected_calls_from_turn, BudgetExceeded, ContractError, project_responses_payload
from .batch_demo import fixture, fixture_expected_calls
from .openai_responses_demo import offline_send


def offline_batch_request(calls, policies, *, max_bytes=None, max_tokens=None,
                          encoding="o200k_base", max_input_bytes=10_000_000):
    """Calls must have already been authorized and linked to one response.

    The fixture contains two independent, known original assistant calls,
    not live model calls. The results must cover that fixed scope.
    Refuse the whole continuation before client construction if any
    result or the shared input-array budget fails.
    """
    origin = {"status": "completed", "output": [
        {"type": "function_call", "call_id": c["call_id"], "name": c["tool"],
         "arguments": "{}", "status": "completed"} for c in fixture_expected_calls()]}
    expected = expected_calls_from_turn(origin, format="responses")
    payload = project_responses_payload(calls, policies, expected_calls=expected,
                                        max_bytes=max_bytes,
                                        encoding=encoding, max_tokens=max_tokens,
                                        max_input_bytes=max_input_bytes)
    return offline_send(json.loads(payload))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-tokens", type=int)
    parser.add_argument("--max-bytes", type=int)
    args = parser.parse_args()
    try:
        body = offline_batch_request(*fixture(), max_bytes=args.max_bytes,
                                     max_tokens=args.max_tokens)
    except BudgetExceeded:
        print("The complete continuation exceeded its budget.", file=sys.stderr)
        return 1
    except ContractError:
        print("The complete continuation did not satisfy its contract.", file=sys.stderr)
        return 2
    print(json.dumps(body, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
