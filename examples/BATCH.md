# One budget for multiple completed tool calls

A tool-calling agent can receive several tool results in one turn. Applying
a 2,000-token limit independently does not enforce 2,000 tokens across
all results. ToolSlice v0.3.0 can contract the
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

## Verify the original call scope

A payload can fit its budget and preserve every result it received while
still missing one parallel tool result. Save the original authorized tool
requests before dispatch and supply their IDs and names independently:

<!-- released-call-coverage:start -->
```python
from toolslice import ContractError, project_batch_payload

# Recorded from the original authorized requests, before execution.
expected_calls = [
    {"call_id": "call-1", "tool": "lookup"},
    {"call_id": "call-2", "tool": "lookup"},
]
# Completed results may arrive in either order.
calls = [
    {"call_id": "call-2", "tool": "lookup", "source": {"id": 8, "debug": "internal"}},
    {"call_id": "call-1", "tool": "lookup", "source": {"id": 7, "debug": "internal"}},
]
policies = {"lookup": {"type": "object", "fields": {"id": {"type": "integer"}}}}
payload = project_batch_payload(calls, policies, expected_calls=expected_calls,
                                max_bytes=128)
print(payload.decode())
try:
    project_batch_payload(calls[:1], policies, expected_calls=expected_calls,
                          max_bytes=128)
except ContractError:
    print("Refused incomplete batch")
else:
    raise AssertionError("Missing result was not detected")
```
<!-- released-call-coverage:end -->

Missing, extra, duplicate or tool-name-mismatched results refuse the whole
batch **before** raw JSON decoding or field projection. Completion order
may differ from request order; output preserves the supplied result order.
An empty expected list is invalid for a nonempty result batch. The same
keyword works for `project_responses_payload` and `project_bedrock_payload`;
it is mandatory for `project_anthropic_payload`. Omitting it (or passing
`None` for the first three) preserves the earlier behavior, which validates
only the supplied results and cannot detect missing originally requested
calls. Do not derive the expected scope from completed results. This is
exact ID/name correlation, not call authentication or argument validation.
The application still owns authorization, dispatch, origin-turn identity
and refusal handling.

## Extract the scope from the original provider turn (development)

Use the original completed response, *before* tool execution, rather than
manually reconstructing IDs from results. The dependency-free SDK helper
accepts the decoded provider JSON (or an SDK object's JSON-mode dump).

```python
from toolslice import expected_calls_from_turn

# A synthetic completed Responses API turn; in production use the actual response.
origin = {"status": "completed", "output": [
    {"type": "function_call", "call_id": "call-1", "name": "lookup", "arguments": "{}"},
    {"type": "function_call", "call_id": "call-2", "name": "lookup", "arguments": "{}"},
]}
scope = expected_calls_from_turn(origin, format="responses")
assert scope == [{"call_id": "call-1", "tool": "lookup"},
                 {"call_id": "call-2", "tool": "lookup"}]
# Keep scope independent of the completed results, and pass expected_calls=scope.
```

For a completed Claude `Message`, deserialize it or use
`message.model_dump(mode="json", exclude_none=True)` with `format="anthropic"`.
For Bedrock use the complete decoded Converse `response` with
`format="bedrock"`. The Responses adapter uses the call's `call_id`, *not*
its separate output-item `id`. Supported text/reasoning blocks are ignored;
unknown, server-side or ambiguous blocks, missing/duplicate IDs, incomplete
or missing completion statuses and empty scopes refuse the whole turn.
This deliberately supports only ordinary client tool calls with object inputs
(Claude/Bedrock). See provider references: [Responses function calling](https://platform.openai.com/docs/guides/function-calling),
[Claude tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls),
and [Converse tool use](https://docs.aws.amazon.com/bedrock/latest/userguide/tool-use-client-side.html).

To generate a scope file in a shell workflow (development command):

```sh
toolslice origin.json --scope-from responses > scope.json && \
  toolslice calls.json registry.json --batch-format responses --expected-calls scope.json --max-bytes 1024
```

The scope command writes no stdout on invalid input and returns exit 2.
Use a trusted, complete non-streaming turn (or fully assembled response)
and validate tool arguments, authorization and dispatch separately. This
helper does not authenticate the origin or execute anything. Do not pass
partial streaming events or model output that has already been edited to
remove tool calls. The three provider demos use the extractor against
independent original-turn fixtures, and their real SDK continuation tests
still assert exact output bytes and no transport on refusal. Not in v0.3.0.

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

## Raw JSON across a batch

In the latest development checkout, either batch function accepts raw
JSON bytes or text in `source_json`, alongside already parsed JSON in
`source`. Exactly one is required per call; a parsed JSON string remains
a string, while raw JSON text is decoded as JSON. Use it when the HTTP
client provides original response bytes, before parsing can hide duplicate
keys.

```python
from toolslice import project_batch_payload, project_responses_payload

# Example calls already fetched and authorized by the application.
calls = [
    {"call_id": "request-1", "tool": "list_issues", "source_json": issues_bytes},
    {"call_id": "request-2", "tool": "list_events", "source_json": events_bytes},
]
payload = project_batch_payload(calls, trusted_policies, max_input_bytes=100_000)
# Or project_responses_payload(...) for Responses function output items.
```

`max_input_bytes` is the aggregate incoming UTF-8 length of all raw sources
(default 10,000,000). It is checked before decoding any wire input. It does
not count parsed sources or protect a streaming network read; use separate
HTTP/body constraints upstream. Bytes and text count by their actual UTF-8
length, not character count. Parsing rejects duplicate keys at all levels
(including omitted fields), nonfinite values and invalid UTF-8. All results
must be valid and fit the output budget before anything is returned. Never
substitute the original source on failure.

Tests compare the two frozen fixtures' raw, parsed and mixed representations
byte-for-byte, and the actual offline Responses SDK test verifies that a
second malformed result or one-byte-too-small aggregate cap prevents the
client from being constructed.

## Complete batches from the command line (development)

For shell scripts and CI, the current development CLI uses the same
SDK adapters without Python glue. The scope file is **required** for every
format, and must be recorded independently before executing the tools.
This command is not included in the released v0.3.0 wheel.

From a reviewed development checkout, install with `python -m pip install .`.
Create these three local JSON files (synthetic example):

```sh
printf '%s' '[{"call_id":"call-1","tool":"lookup"},{"call_id":"call-2","tool":"lookup"}]' > scope.json
printf '%s' '{"lookup":{"type":"object","fields":{"id":{"type":"integer"}}}}' > registry.json
printf '%s' '[{"call_id":"call-2","tool":"lookup","source":{"id":8}},{"call_id":"call-1","tool":"lookup","source":{"id":7}}]' > calls.json

toolslice calls.json registry.json --batch-format generic --expected-calls scope.json --max-bytes 111
# [{"call_id":"call-2","tool":"lookup","output":{"id":8}},{"call_id":"call-1","tool":"lookup","output":{"id":7}}]
toolslice calls.json registry.json --batch-format generic --expected-calls scope.json --max-bytes 110
# exit 1; stdout is empty
```

Choose `generic`, `responses`, `bedrock`, or `anthropic` to emit the
respective complete JSON envelope. Each has a different serialized cost;
set a suitable budget for the actual format, not the 111-byte generic
example. The CLI writes one terminating newline after the budgeted JSON
document, excluded from the byte/token limit. Use `--encoding o200k_base
--max-tokens N` with the optional local tokenizer if required.

Exactly one input may be stdin (`-`); each file or stdin input has the
CLI's fixed 10 MB read cap. Nested `source_json` text is also checked by
the SDK raw-input budget and strict JSON decoder. Exit 0 means a complete
payload; exit 1 means over budget; exit 2 means invalid contract, scope,
input or arguments. On refusal, stdout is empty. This does not execute
tools, authenticate call IDs, or estimate provider billing. Never derive scope
from completed results or fall back to raw payload when the command fails.

### Budget headroom without logging tool data (development)

Add `--report` to any batch format, including `--mcp-batch-sources`, to send
a small UTF-8 JSON report to stderr. Stdout is unchanged, so a downstream consumer
receives exactly the same complete UTF-8 JSON plus its terminating newline.
Capture both streams as bytes; some older shells transcode native-command
redirection.

```sh
toolslice calls.json registry.json --batch-format generic --expected-calls scope.json --max-bytes 128 --report > projected.json 2> budget.json
# budget.json: {"format": "generic", "calls": 2, "output_bytes": 111, "max_bytes": 128, "remaining_bytes": 17}
```

When `--encoding` is specified, the report also includes `output_tokens`
and `encoding`; with `--max-tokens` it includes the token limit and
remaining headroom. It measures the exact emitted compact envelope, not the
input record structure, provider message framing, or API billing. There is
no savings ratio because the incoming capture format and outgoing provider
message are not the same structure. Counts include explicit terminal
failures if enabled. The report contains no payload values or call IDs;
review aggregate counts before sharing. Refusal emits no stdout and no
success report (only the ordinary diagnostic to stderr).

## Explicit terminal tool failures (development)

Sometimes a parallel tool turn completes with one tool failing, and the
application wants to let the model handle the failure rather than abort the
conversation. For Claude Messages and supported Bedrock Converse models
only, the development adapters accept an **explicit application-selected**
failure marker. The whole originating scope is still required.

```python
from toolslice import project_anthropic_payload

scope = [{"call_id": "call-1", "tool": "lookup"},
         {"call_id": "call-2", "tool": "lookup"}]
policies = {"lookup": {"type": "object", "fields": {"id": {"type": "integer"}}}}
calls = [
    {**scope[0], "source": {"id": 7, "verbose": "not needed"}},
    {**scope[1], "failed": True},
]
message = project_anthropic_payload(
    calls, policies, expected_calls=scope, allow_tool_errors=True,
)
```

In production, derive `scope` from the original assistant turn, not the
results. Only mark a call failed after your application has independently
observed a terminal execution failure and decided it is safe to disclose
that fact. Do not treat projection errors or missing results as execution
failures; they still refuse the entire message. The only accepted failure
record contains `call_id`, `tool` and literal `failed: true`. No exception,
stack trace, partially returned source or arbitrary failure message is
accepted. Failed calls require a trusted registered tool policy, too.

Successful records still use the same contracts, and all calls retain
their IDs and order. Claude receives a native `is_error: true` block with
fixed text; Bedrock receives a `status: "error"` result with the same fixed
text. Bedrock's error status is supported by Amazon Nova and Claude 3/4
models; callers must verify their chosen model supports it ([AWS API reference](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_ToolResultBlock.html)).
The error block is not a success-schema output. This option is deliberately
not available for generic JSON or Responses payloads, where this library
does not provide a separate native error marker.

The entire provider message, including explicit errors, remains subject
to its aggregate byte and token budgets. Missing, duplicate, mismatched,
malformed or oversized batches still return nothing. No tools are executed
or retried by ToolSlice.

CLI equivalent (development checkout):

```sh
toolslice calls.json policies.json --batch-format anthropic \
  --expected-calls scope.json --allow-tool-errors --max-bytes 500
```

The offline SDK tests verify native mixed-result serialization with sockets
blocked. No live provider compatibility or model behaviour is claimed.

For original single-choice Chat Completions function-tool turns, see the [development Chat Completions adapter](CHAT_COMPLETIONS.md), including direct and MCP batch output and exact CLI budgets.
