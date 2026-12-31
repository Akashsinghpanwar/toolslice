# OpenAI Chat Completions: complete tool-message projection

**Development checkout:** this adapter is not in the v0.4.0 release.
For applications using Chat Completions function tools, keep the exact
`tool_call_id` on each tool-role message while projecting only the
developer-approved JSON fields. The budget covers the entire compact
array of result messages, including string escaping and metadata, not
the full request, provider token usage or billed tokens.

The API accepts an independently captured single-choice, non-streaming
ChatCompletion response. It refuses incomplete, multi-choice,
legacy function-call, custom-tool and duplicate-ID turns; application
authorization, argument validation and safe tool execution are separate.
Use a completed response from the same originating chat turn, not an
object reconstructed from tool results. Do not fall back to raw output.

```python
from toolslice import expected_calls_from_turn, project_chat_completions_payload
import json

# origin = the completed SDK ChatCompletion returned by your assistant call.
# results = independently authorized completed tool results, each with
# call_id, tool, and source (parsed JSON) or source_json (raw JSON).
# policies = trusted per-tool contracts, not model suggestions.
scope = expected_calls_from_turn(
    origin.model_dump(mode="json", exclude_none=True), format="chat-completions"
)
wire = project_chat_completions_payload(
    results, policies, expected_calls=scope, max_bytes=9_000
)
# Keep the originating assistant message in the conversation before
# appending these messages to the same history.
messages.extend(json.loads(wire))
```

Existing MCP client results can use `project_mcp_batch_payload(...,
format="chat-completions", expected_calls=scope, sources=trusted_source_map)`
with the explicit per-tool structured/text source selection described in
[MCP client projection](MCP_CLIENT.md).

## Reproduce the actual offline SDK continuation

From a development checkout:

```sh
python -m pip install . openai==3.76.1 httpx2==2.18.2 tiktoken==0.14.0
python -m examples.chat_completions_demo --max-bytes 8250 > request.json
python -m examples.chat_completions_demo --max-bytes 8249 > refused.json
# second command exits 1, with empty stdout
python -m examples.chat_completions_demo --encoding o200k_base --max-tokens 2442
```

The fixture contains a synthetic issue list (20 rows) and historical
public USGS subset (23 rows). The official Python SDK parses the synthetic
origin and serializes the continuation through an in-memory mock
transport. No real key, external API call or model is used.

| Compact array of two tool messages | Before | After |
| --- | ---: | ---: |
| UTF-8 bytes | 52,944 | 8,250 |
| Literal tokens, tiktoken 0.14.0 / o200k_base | 11,136 | 2,442 |
| Rows retained | 43 | 43 |

The test measures tool-message text, not provider billing or task accuracy.
A one-byte or one-token smaller budget refuses before any request; a
missing, duplicate or mismatched result also refuses the entire array.

## CLI

With the actual archived originating response and independent completed
results JSON:

```sh
toolslice origin.json --scope-from chat-completions > scope.json &&
  toolslice calls.json registry.json --batch-format chat-completions \
    --expected-calls scope.json --max-bytes 8250 --report > tool-messages.json
```

The output is an array of `role: "tool"` messages; the CLI adds only a
final newline beyond the measured payload. The optional stderr report
has aggregate size/headroom, not content or call IDs. It exits 2 on a
contract/scope error and 1 on an output budget refusal; neither emits
a partial tool message. See the [official SDK types](https://github.com/openai/openai-python/tree/main/src/openai/types/chat)
for the provider representation.
