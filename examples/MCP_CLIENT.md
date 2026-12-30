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
