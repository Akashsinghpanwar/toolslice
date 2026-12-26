# Keep the application artifact; shrink model-visible MCP text

A tool result can contain data the application needs but the model does not.
This example demonstrates the boundary with **actual LangChain MCPAdapter
and an in-process FastMCP server** over the repository's frozen public USGS
historical catalog. There is no provider model call or remote MCP service.

The original fixture contains 23 curated events. The server checks the top-level
artifact shape and uses ToolSlice to validate the selected fields and project
the result. It returns two representations:

- MCP text content: the compact typed projection intended for the model.
- MCP structured content: the original full JSON fixture for the authorized
  client application. LangChain maps it to the ToolMessage application artifact.

This is not an authorization or data-loss-prevention mechanism. Only retain a
full artifact if the client has permission to access it. Artifacts, tracing,
logs, checkpointing, or other middleware can retain or expose full data;
do not send secrets and configure those boundaries independently. Generic
MCP clients may display or use both representations. The demo verifies
LangChain's message boundary, not a particular model provider's final wire
request. The artifact has a minimum structural schema, not an exhaustive
USGS scientific-data validator.

## Reproduce

From current main in a fresh Python 3.12 environment (this example postdates
the initial release and pinned playground checkout):

```sh
python -m pip install 'langchain[mcp]==1.7.1' langchain-core==1.9.6 fastmcp==4.2.11 mcp==2.4.1 tiktoken==0.14.0 .
python -m examples.langchain_mcp_demo --max-tokens 1989 > projected.json
python -m examples.langchain_mcp_demo --max-tokens 1988 > refused.json
# Exit 1; no JSON output
python -m unittest discover -s tests -p test_langchain_mcp_demo.py -v
```

The optional modern LangChain MCP bridge is beta and uses MCP SDK 2.4.1.
Use a different environment for the repository's earlier stdio demo
(which targets SDK 1.29.0). The ToolSlice core itself is dependency-free.

In [the real adapter test](../tests/test_langchain_mcp_demo.py), one actual
ToolMessage has a single text block containing the complete projection and
an artifact whose structured content equals the original frozen JSON. Every
input event ID survives in order. Literal compact JSON token counts,
measured with tiktoken 0.14.0, `o200k_base`:

| Representation | Tokens |
|---|---:|
| Full application artifact | 5,940 |
| Model-visible JSON text | 1,989 |
| Reduction in text vs. serializing full artifact | 66.52% |

No claim is made about reduced wire payload, billing, the entire model
request or semantic sufficiency. The full artifact remains in application
memory. First tokenizer use may fetch a public vocabulary; the fixture is
tokenized locally. The CLI disables FastMCP telemetry mode and the invocation
disables LangSmith tracing.

At 1,988 tokens, or when the source lacks a required selected field, the
adapter returns a failed ToolMessage with no artifact or raw fallback.

Source and license: [USGS fixture provenance](usgs/README.md).
Relevant SDK references: [LangChain MCP tools](https://docs.langchain.com/oss/python/langchain/mcp/tools),
[FastMCP client results](https://gofastmcp.com/docs/v3/clients/tools).
