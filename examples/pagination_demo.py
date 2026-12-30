"""Bounded snapshot-pagination example; never pass individual pages to a model."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from toolslice import BudgetExceeded, ContractError, compile_policy

HERE = Path(__file__).resolve().parent


def project_pages(pages, policy, *, expected_snapshot, expected_count,
                  max_pages=10, max_rows=100, max_bytes=2000):
    """Example application contract, not a generic pagination API.

    Each request_cursor is recorded by the client at request time, independently
    of the response. The expected count and snapshot come from trusted,
    snapshot-bound metadata, not from the pages being evaluated.
    """
    if (type(expected_snapshot) is not str or not expected_snapshot
            or type(expected_count) is not int or type(max_pages) is not int
            or type(max_rows) is not int or max_pages < 1 or max_rows < 1
            or type(max_bytes) is not int or max_bytes < 0
            or not 0 <= expected_count <= max_rows
            or type(pages) is not list or not 1 <= len(pages) <= max_pages):
        raise ContractError("invalid or oversized pagination scope")
    cursor = None
    seen_cursors = set()
    seen_ids = set()
    rows = []
    for index, page in enumerate(pages):
        if type(page) is not dict or set(page) != {"request_cursor", "response"}:
            raise ContractError("invalid page capture")
        response = page["response"]
        if (page["request_cursor"] != cursor or type(response) is not dict
                or set(response) != {"snapshot", "issues", "has_more", "next_cursor"}
                or response["snapshot"] != expected_snapshot
                or type(response["issues"]) is not list
                or type(response["has_more"]) is not bool):
            raise ContractError("wrong page cursor, snapshot or response shape")
        last = index == len(pages) - 1
        next_cursor = response["next_cursor"]
        if last:
            if response["has_more"] or next_cursor is not None:
                raise ContractError("pagination has not reached terminal page")
        else:
            if (not response["has_more"] or type(next_cursor) is not str or not next_cursor
                    or next_cursor in seen_cursors or not response["issues"]):
                raise ContractError("invalid nonterminal page or repeated cursor")
            seen_cursors.add(next_cursor)
        for row in response["issues"]:
            if len(rows) >= expected_count or len(rows) >= max_rows:
                raise ContractError("unexpected row count")
            if type(row) is not dict or type(row.get("id")) is not int or row["id"] in seen_ids:
                raise ContractError("missing, invalid or duplicate row identity")
            seen_ids.add(row["id"])
            rows.append(row)
        cursor = next_cursor
    if len(rows) != expected_count:
        raise ContractError("incomplete snapshot row count")
    # No intermediate page was emitted. Enforce the whole model-facing budget.
    return compile_policy(policy).payload({"issues": rows, "has_more": False},
                                          max_bytes=max_bytes)


def fixtures():
    raw = json.loads((HERE / "issues.json").read_text(encoding="utf-8"))
    policy = json.loads((HERE / "policy.json").read_text(encoding="utf-8"))
    pages = []
    for i in range(4):
        pages.append({"request_cursor": None if i == 0 else f"page-{i}",
                      "response": {"snapshot": "fixture-v1",
                                   "issues": raw["issues"][i * 5:(i + 1) * 5],
                                   "has_more": i < 3,
                                   "next_cursor": f"page-{i + 1}" if i < 3 else None}})
    return raw, policy, pages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("complete", "missing", "unfinished"), default="complete")
    parser.add_argument("--max-bytes", type=int, default=1091)
    args = parser.parse_args()
    _, policy, pages = fixtures()
    if args.mode == "missing":
        del pages[1]
    elif args.mode == "unfinished":
        pages.pop()
    try:
        result = project_pages(pages, policy, expected_snapshot="fixture-v1",
                               expected_count=20, max_bytes=args.max_bytes)
    except BudgetExceeded:
        print("Complete projection exceeds budget; no output.", file=sys.stderr)
        return 1
    except ContractError:
        print("Page sequence refused; no output.", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(result + b"\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
