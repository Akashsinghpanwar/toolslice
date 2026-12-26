# Historical USGS earthquake catalog response (USGS-only subset)

This example is a **real public API-derived fixture**, not a synthetic verbose
payload. It demonstrates a read-only catalog-summary tool that needs event ID,
time, place, magnitude/type, status, last update, point coordinates, and query
provenance, but not the full catalog diagnostics.

Source: [U.S. Geological Survey Earthquake Catalog API](https://earthquake.usgs.gov/fdsnws/event/1/).
The returned catalog query covers Jan 1–4, 2024, minimum magnitude 4.5,
US catalog/US contributor, first 25 events by ascending time. Accessed
December 26, 2026. See [provenance.json](provenance.json) for the exact
URL, response hash, and frozen fixture hash.

The actual response returned 25 events. Two listed non-USGS contributors in
their source lists; we excluded them before measurement. The fixture contains
the 23 records whose preferred network was `us` and source list was exclusively
`,us,`. The original bounding box was omitted because it described the
larger result; other metadata describes the original requested query and limit,
not the curated subset. No individual retained event records were altered.
USGS-produced data are U.S. public domain under the
[USGS copyright policy](https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits).
Credit: U.S. Geological Survey. No endorsement implied.

This is a frozen historical, curated subset, **not** a complete catalog,
real-time feed, current hazard assessment, or live emergency tool. The source may
change after retrieval.

## Reproduce the measurement locally

From the repo root:

```sh
python -m toolslice examples/usgs/source.json examples/usgs/policy.json --report
python -m toolslice examples/usgs/source.json examples/usgs/policy.json --encoding o200k_base --report
```

The second command uses optional tiktoken (tested 0.14.0). All counts refer
to the compact serialized JSON of the included subset, not the original
HTTP response or the full model request.

| Measurement | Before | After | Reduction |
|---|---:|---:|---:|
| Compact UTF-8 bytes | 16,471 | 5,998 | 63.58% |
| Literal JSON tokens, o200k_base | 5,940 | 1,989 | 66.52% |
| Literal JSON tokens, cl100k_base | 5,924 | 1,967 | 66.80% |
| Curated rows | 23 | 23 | 0 omitted by ToolSlice |

The contract preserves all 23 input events, exact IDs, values, location
coordinates and array order. Tests independently compare the selected fields
with the frozen input. Fields such as seismic quality metrics or detailed
event products are omitted because the indicated **catalog-summary** use case
does not consume them. Those fields may be essential in scientific analysis,
risk assessment, or other tasks; do not use this policy for those purposes.
No semantic accuracy, latency, full-context cost or billing savings were
measured. Developer-defined contracts, not the model, choose what to keep.
