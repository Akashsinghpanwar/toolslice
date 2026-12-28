# One budget for multiple completed tool calls

A tool-calling agent can receive several tool results in one turn. Applying
a 2,000-token limit independently does not enforce 2,000 tokens across
all results. ToolSlice's latest development checkout can contract the
complete batch as a single literal JSON envelope.

```python
from toolslice import project_batch_payload

calls = [
    {"call_id":"call-1", "tool":"lookup", "source":{"id":7,"debug":"internal"}},
    {"call_id":"call-2", "tool":"lookup", "source":{"id":8,"debug":"internal"}},
]
policies = {"lookup": {"type":"object","fields":{"id":{"type":"integer"}}}}
payload = project_batch_payload(calls, policies, max_bytes=128)
print(payload.decode())
```

Output (compact JSON):

```json
[{"call_id":"call-1","tool":"lookup","output":{"id":7}},{"call_id":"call-2","tool":"lookup","output":{"id":8}}]
```

The application provides already-authorized call IDs, tool names and a
trusted policy registry. Each result must meet its own contract; unknown
tools, duplicate call IDs, invalid JSON or any missing required field cause
the entire batch to fail. The default call cap is 100. No result or array
row is silently removed. A successful return contains only the envelope;
there is no automatic raw fallback.

## Measure two real-sized fixture results

From the latest development checkout (switch to main from a clean pinned
clone if necessary):

```sh
python -m pip install tiktoken==0.14.0
python -m examples.batch_demo --encoding o200k_base --max-tokens 2331 > batch.json
python -m examples.batch_demo --encoding o200k_base --max-tokens 2330 > refused.json
# exit 1; refused.json is empty
```

The demo combines the synthetic issue list (20 records) and the public
historical USGS subset (23 records). Measured on the actual compact JSON
envelopes with `o200k_base`:

| Measurement | Original envelope | Contracted envelope |
| --- | ---: | ---: |
| UTF-8 bytes | 50,102 | 7,198 |
| Literal JSON tokens | 10,921 | 2,331 |
| Records | 43 | 43 |

Each projected response alone fits a 2,000-token limit (310 and 1,989),
but their combined envelope does not. The exact aggregate measurement
includes JSON punctuation, call IDs and tool names, and does not assume
individual token counts are additive. The limit is inclusive.

This is a custom JSON envelope for applications that consume this shape.
It is **not** an OpenAI Responses, MCP, or other provider-native tool-message
format. Do not substitute the envelope for a provider's required call
correlation protocol; if the provider uses separate message objects,
measure that actual serialized representation separately. This is not
a context-window, billing, or model-accuracy estimate. The size cap is
checked after constructing the complete output, not a streaming memory
limit. Authorization and sensitivity of the selected values remain the
caller's responsibility.
