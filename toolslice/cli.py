"""Read one JSON document and emit only its contracted projection."""
import argparse
import json
from pathlib import Path
import sys
from .core import BudgetExceeded, ContractError, encode, project


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("duplicate JSON key")
        result[key] = value
    return result


def _load(path):
    # Explicit cap, no hidden reads or remote input.
    with (sys.stdin.buffer if path == "-" else Path(path).open("rb")) as stream:
        raw = stream.read(10_000_001)
    if len(raw) > 10_000_000:
        raise ContractError("input exceeds 10 MB")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="toolslice")
    parser.add_argument("source", help="JSON file or - for stdin")
    parser.add_argument("policy", help="JSON field contract")
    parser.add_argument("--max-bytes", type=int)
    parser.add_argument("--report", action="store_true", help="write size report to stderr")
    args = parser.parse_args(argv)
    if args.source == args.policy == "-":
        parser.error("source and policy cannot both use stdin")
    try:
        result = project(_load(args.source), _load(args.policy), max_bytes=args.max_bytes)
        sys.stdout.buffer.write(encode(result.value) + b"\n")
        if args.report:
            print(json.dumps(result.report()), file=sys.stderr)
        return 0
    except BudgetExceeded as exc:
        print(f"toolslice: {exc}", file=sys.stderr)
        return 1
    except (ContractError, ValueError, OSError, RecursionError) as exc:
        # Do not echo raw JSON, file contents, or parse excerpts.
        if isinstance(exc, ContractError):
            print(f"toolslice: {exc}", file=sys.stderr)
        else:
            print("toolslice: could not read valid JSON input", file=sys.stderr)
        return 2
