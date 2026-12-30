# Compact a complete paginated result instead of truncating rows

ToolSlice preserves every row **in the input it receives**. It cannot prove
that an upstream API returned every page or detect an upstream omission from
JSON shape alone. This offline example adds application-level pagination
checks before the final model-facing projection.

For a controlled snapshot whose trusted metadata says 20 issue rows, the
authorized client records its actual request cursor independently from each
response. Four five-row pages carry a snapshot ID and next cursor. The
example refuses missing/reordered pages, repeated cursors or row IDs, a
changed snapshot, a missing terminal page, a count mismatch, wrong types,
and a page/row cap. Only after the entire sequence passes does ToolSlice
project the assembled result within a single byte budget.

```sh
python -m pip install .
python -m examples.pagination_demo --max-bytes 1091 > selected.json
python -m examples.pagination_demo --max-bytes 1090 > refused.json
# Exit 1; no partial JSON output.
python -m examples.pagination_demo --mode missing > missing.json
# Exit 2; no partial JSON output.
python -m examples.pagination_demo --mode unfinished > unfinished.json
# Exit 2; no partial JSON output.
python -m unittest discover -s tests -p test_pagination_demo.py -v
```

The complete selected payload is byte-for-byte equal to the direct 1,091-byte
projection of all 20 original fixture rows. This synthetic example makes no
model or API call. For real systems, obtain the expected count and snapshot
identity from the application's trusted snapshot-bound metadata; do not
construct them from the pages received. The cursor chain and unique count
alone do not prove exact record identity, truth or authorization; verify
expected IDs where available. Apply transport, timeout and input-size bounds
before storing pages. If there is no consistent snapshot or reliable
completeness contract, report the result as partial rather than asserting
a complete answer. Do not use this as a workaround for a harness that has
already truncated its upstream response. Reports such as [Codex issue #14206](https://github.com/openai/codex/issues/14206)
describe that distinct harness-level truncation problem; projection only
works before that boundary.

The example's contract is application-specific, not a general pagination
library or API client. Use provider-specific cursor/snapshot semantics.
