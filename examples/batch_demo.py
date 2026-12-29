"""Two independent results, one actual literal JSON envelope budget."""
import argparse
import json
from pathlib import Path
import sys

from toolslice import ContractError, BudgetExceeded, project_batch_payload

HERE = Path(__file__).resolve().parent


def fixture_expected_calls():
    """Original synthetic assistant calls, independent of completed results."""
    return [{"call_id": "issues-1", "tool": "list_issues"},
            {"call_id": "events-1", "tool": "list_events"}]


def fixture():
    def load(path):
        return json.loads((HERE / path).read_text(encoding="utf-8"))
    return (
        [{"call_id":"issues-1","tool":"list_issues","source":load("issues.json")},
         {"call_id":"events-1","tool":"list_events","source":load("usgs/source.json")}],
        {"list_issues":load("policy.json"),"list_events":load("usgs/policy.json")},
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-bytes",type=int)
    parser.add_argument("--max-tokens",type=int)
    parser.add_argument("--encoding",default=None)
    args = parser.parse_args()
    try:
        payload=project_batch_payload(*fixture(),expected_calls=fixture_expected_calls(),max_bytes=args.max_bytes,
                                      encoding=args.encoding,max_tokens=args.max_tokens)
    except BudgetExceeded as exc:
        print(f"batch refused: {exc}",file=sys.stderr)
        return 1
    except ContractError as exc:
        print(f"invalid batch: {exc}",file=sys.stderr)
        return 2
    sys.stdout.buffer.write(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
