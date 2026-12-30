# Shrink tool results from an existing MCP server

You cannot always change the MCP server your agent uses. ToolSlice's
development client adapter contracts authorized JSON at the model-facing
boundary after the server responds. It does not need an MCP server plugin or
an SDK dependency in the ToolSlice package.

For a completed result received using the MCP Python SDK:

```python
from toolslice import project_mcp_payload

# result = await session.call_tool("list_issues", {})
# Use the actual independently trusted per-tool policy from your app.
policy = {
    "type": "object",
    "fields": {"issues": {"type": "array", "items": {
        "type": "object", "fields": {"id": {"type": "integer"},
                                    "state": {"type": "string"}},
    }}},
}
payload = project_mcp_payload(
    result.model_dump(by_alias=True, exclude_none=True),
    policy,
    source="structured",
    max_bytes=2000,
)
# Send only payload.decode("utf-8") as the model's tool output.
# Keep the original provider call ID through your SDK/dispatch layer.
```

Select the source deliberately:

- **structured:** requires a present `structuredContent` key. All legacy
  text, resource and image blocks and metadata are discarded, not forwarded.
  Use only when the application has decided the structured representation
  is the relevant output.
- **text:** requires no `structuredContent` key and exactly one JSON text
  block. It rejects non-JSON, duplicate keys, mixed or additional blocks.
  Never silently switch representations or discard rows from the selected
  source. For intentionally null structured JSON, provide the protocol
  dictionary with the key present rather than a dump that omits nulls.

Execution errors (`isError: true`), task handles, unsupported result shapes,
invalid contracts and oversized output all refuse the projection. Handle
tool failures separately in the application; do not forward raw exceptions.
The adapter does not run tools, authorize data access, authenticate the
server, validate the server's full advertised schema, or construct a new MCP
response. It expects a completed, already-authorized result. It cannot
recover duplicate keys erased by earlier parsing of structured content.
Raw single-text JSON has the existing input-byte cap; already-decoded
structured data needs its own upstream transport/memory limit. No model
accuracy or provider billing claim is made.

For protocol structure see [MCP tools specification](https://modelcontextprotocol.io/specification/2026-07-28/server/tools).

## Reproduce with an actual local MCP server

Use a development checkout and a fresh Python environment with the pinned
SDK version. The fixture server returns the full synthetic issue list over
stdio; the client then applies ToolSlice. No remote MCP server or model call.

```sh
python -m pip install mcp==1.29.0 .
python -m examples.mcp_client_projection_demo --source structured > selected.json
python -m examples.mcp_client_projection_demo --source text > selected-text.json
python -m examples.mcp_client_projection_demo --source structured --max-bytes 1090 > refused.json
# Exit 1, empty stdout.
python -m unittest discover -s tests -p test_mcp_projection.py -v
```

Both complete representations contract the same 33,522-byte compact JSON
document to 1,091 bytes (96.75% reduction), retaining all 20 rows, all
selected field values and their order. These are literal JSON sizes, not
total MCP wire traffic: the full response still reaches the authorized MCP
client.

For archived protocol JSON files (development CLI):

```sh
toolslice mcp-result.json policy.json --mcp-source structured --max-bytes 2000
# For a legacy JSON-text-only tool: --mcp-source text
```

Only the returned model-facing JSON should cross the next boundary.
Tracing, logs, caching and application artifact access must be controlled
separately.

## Multiple MCP calls in one model turn

The development API also supports atomic multi-call continuations. Derive
the expected IDs and names from the **original** completed assistant turn,
before running tools; do not rebuild the list from whichever results arrived.
The authorized application matches MCP responses to those original provider
IDs. These are not MCP transport request IDs. Configure the result representation
per tool in trusted application configuration, not from its response.

```python
import json
from toolslice import expected_calls_from_turn, project_mcp_batch_payload

# origin = original assistant Responses API SDK object
# results = completed authorized MCP SDK results, linked to original calls
# Each tuple is (original provider call ID, registered tool name, MCP result).
expected = expected_calls_from_turn(origin.model_dump(mode="json", exclude_none=True), format="responses")
payload = project_mcp_batch_payload(
    [{"call_id": cid, "tool": name,
      "result": result.model_dump(by_alias=True, exclude_none=True)}
     for cid, name, result in results],
    {"list_issues": policy},
    sources={"list_issues": "structured"},
    expected_calls=expected,
    format="responses",
    max_bytes=2800,
)
# Append only json.loads(payload) to the authorized next request.
```

Choose `format="generic"`, `"responses"`, `"anthropic"` or `"bedrock"`
for the exact existing adapter shapes. All IDs and tool names must match the
independent scope before any MCP result is inspected. Raw JSON text remains
raw until strict duplicate-key checking and the **aggregate** UTF-8 input
limit; structured objects require separate upstream transport limits.
Any missing, duplicate, mismatched, erroneous or incomplete result, invalid
contract, or over-budget continuation refuses the whole payload; there is no
automatic native tool error conversion or partial send. Handle failures
outside this API. The function neither executes tools nor sends model requests.

The real local stdio regression test fetches two copies of the 20-row synthetic
fixture, in each representation, and compares the complete output byte-for-byte
against the respective direct provider adapter. The compact output sizes
(including all call IDs and framing) are 2,287 bytes generic, 2,717 Responses,
2,735 Claude Messages, and 2,329 Bedrock Converse. All 40 selected rows remain;
one byte below the exact limit refuses each output. No model calls, MCP wire
traffic reduction, provider token accounting, or billing claims.

```sh
python -m unittest discover -s tests -p test_mcp_batch.py -v
```

### Replay archived multi-call results in CI without an SDK

With the development CLI, use the same exact envelope as the SDK: a JSON
array of objects containing only `call_id`, `tool`, and `result` (the
protocol-named MCP result object). Save the trusted policy registry and
per-tool source map in separate files, for example
`{"list_issues":"structured"}` in `sources.json`. Independently export the
original completed assistant turn:

```sh
set -e
toolslice originating-turn.json --scope-from responses > expected.json
toolslice mcp-results.json policies.json --batch-format responses \
  --expected-calls expected.json --mcp-batch-sources sources.json \
  --max-bytes 2800 > continuation.json
```

For other providers, select the matching scope extractor and output format.
The generic envelope is also supported. Use the same original scope even
when some calls failed or are missing. Source map keys must exactly match the
trusted policy registry. A byte-budget refusal exits 1; contract, malformed
JSON, missing/duplicate/mismatched calls, invalid scope, or unfinished MCP
results exit 2. Neither emits partial continuation JSON. The CLI disallows
`--allow-tool-errors` for this mode. Each input file is bounded by the
default CLI JSON input limit; the emitted literal byte budget excludes the
CLI's final newline. Protect archived model-facing or raw MCP artifacts in
your own storage; ToolSlice does not redact the original archive.

## MCP Python SDK 2.4.1 and modern protocol results

The separate development fixture uses the actual MCP 2.4.1 server and
client over stdio. It calls `session.discover()`, verifies negotiation of
protocol version `2026-07-28`, and checks the fixture server identity/version.
Unlike the legacy initialization example above, this exercises the modern
`resultType: "complete"` and `resultType: "input_required"` result shapes
as returned by the SDK. It does not resolve interactive input requests or
retry a result automatically.

Use a separate fresh environment for this SDK version:

```sh
python -m pip install mcp==2.4.1 .
python -m examples.mcp_v2_client_demo --source structured --max-bytes 1091
python -m examples.mcp_v2_client_demo --source text --max-bytes 1091
python -m examples.mcp_v2_client_demo --batch-format responses --max-bytes 2717
python -m examples.mcp_v2_client_demo --batch-format responses --incomplete > refused.json
# Exit 1, empty stdout. The opaque request state is not forwarded.
python -m unittest discover -s tests -p test_mcp_v2.py -v
```

An authorized application using this SDK may explicitly receive an
unfinished result with `allow_input_required=True` when calling
`session.call_tool`. The ToolSlice client adapters refuse it, even if
the other calls in the same model turn completed. The application must
decide outside ToolSlice how to handle any request for more input, and
capture only an authorized completed result before producing a continuation.
Do not forward opaque request state, sampling/elicitation requests, or
exception detail to the model as tool output.

The real v2 fixture retains the same 20 selected rows (1,091 compact bytes)
in each complete representation; complete two-call payloads match all four
direct adapters byte-for-byte. A genuine SDK `InputRequiredResult` and a
completed execution error both refuse the full continuation. These are
offline transport and payload tests, not model or billing measurements.
The old SDK 1.29.0 tests remain separate. ToolSlice itself retains no SDK
runtime dependency.
