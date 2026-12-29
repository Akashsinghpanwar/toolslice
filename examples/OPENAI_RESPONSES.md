# OpenAI Responses API: project function output before returning it

A tool call can return far more fields than the model needs. If your tool
consumer expects a known subset of JSON, apply its trusted contract at the
point where the application creates a `function_call_output` item. Keep
the original source within the application rather than sending it to the
model and asking the model to ignore it.

The [runnable example](openai_responses_demo.py) uses the real OpenAI Python
SDK to serialize an outbound Responses API request. It uses an explicitly
synthetic no-argument function call and an HTTP mock transport; no model
runs, no real credentials are required, and the request is not sent to
OpenAI or any other endpoint.

## Try it

From a fresh Python 3.12 environment in a development checkout containing
this example:

```sh
python -m pip install openai==3.76.1 httpx2==2.18.2 tiktoken==0.14.0 .
python -m examples.openai_responses_demo > request.json
python -m examples.openai_responses_demo --max-tokens 309 > refused.json
# second command exits 1; refused.json is empty
python -m unittest discover -s tests -p test_openai_responses_demo.py -v
```

The SDK uses `httpx2` at this pinned version. The first invocation of
tiktoken may fetch its public vocabulary; no input payload is uploaded.
The mock API response is only a fixture, not a live provider acceptance test.

Inspect `request.json`: the function result has its original call ID plus
one compact JSON string containing all 20 synthetic issues (IDs, titles,
states) and the pagination flag. The source descriptions are absent.
The expected literal JSON count is 310 tokens, compared with 4,949 for the
source serialization, using `o200k_base`. This is not a count of the entire
Responses request or an estimate of billing.

## Adapt the boundary to your app

```python
from toolslice import ContractError, compile_policy

contract = compile_policy(policy)  # trusted application configuration

def make_output(call, authorized_raw):
    payload = contract.payload(authorized_raw, encoding="o200k_base",
                               max_tokens=310)
    return {
        "type": "function_call_output",
        "call_id": call.call_id,
        "output": payload.decode("utf-8"),
    }
```

Use this only after validating the tool name/arguments and permission to
read the upstream source. The example rejects unexpected names or arguments. The payload-only API
validates the full source but avoids tokenizing the discarded fields for a
source-savings report.
The application should associate the output with the actual originating
response and call ID, and pass the item to its normal Responses API
continuation flow. Never use the synthetic IDs or model in the example in
production. On `ContractError` (including `BudgetExceeded`), stop that
continuation or handle the failure explicitly without raw data. The offline
example aborts before constructing the SDK client; tests verify no client
is called for missing fields or a one-token-too-small budget.

ToolSlice is not a permission, data-loss prevention, prompt-injection, or
semantic summarization layer. Some tasks legitimately require omitted
fields. Choose and validate your consumer contract before deployment, and
evaluate accuracy and full prompt usage separately.

In the latest development checkout, the adapter also accepts raw UTF-8 tool
JSON text or bytes via `project_json_payload`. This refuses nested duplicate
keys before a permissive JSON parser can discard them, and enforces the
default incoming byte cap. The SDK smoke tests verify byte/dictionary output
parity and refuse duplicate keys before constructing a client.
See [the raw JSON guide](RAW_JSON.md).

## Budget multiple function results together

Use the latest development checkout (the initial alpha does not include this).
Each result can fit by itself while their combined continuation exceeds your
application's budget. `project_responses_payload` creates just the complete
compact JSON input array of `function_call_output` items and measures that
array, including call IDs and escaped output strings.

```python
import json
from toolslice import project_responses_payload

# Construct both from already-fetched, authorized tool results and the
# originating response's actual call IDs. No dispatch occurs here.
calls = [
    {"call_id": "call_a", "tool": "list_issues", "source": issues},
    {"call_id": "call_b", "tool": "list_events", "source": events},
]
# From the independently retained originating response, not results:
expected_calls = [
    {"call_id": item.call_id, "tool": item.name}
    for item in originating_response.output if item.type == "function_call"
]
payload = project_responses_payload(
    calls, trusted_policies, expected_calls=expected_calls,
    encoding="o200k_base", max_tokens=2444
)
items = json.loads(payload)
# Only after this succeeds, pass items as input to the SDK continuation.
```

This helper takes parsed JSON in `source` or raw UTF-8 JSON text/bytes
in `source_json` (latest development checkout). It validates every
source and policy and refuses the whole batch on any missing field, duplicate
call ID, unknown tool or budget violation. With the new development
`expected_calls` keyword, it also refuses missing, extra or mismatched
results before reading result content. The caller must collect the complete
authorized synchronous function-call scope from the actual originating
response (and handle incomplete or unsupported calls separately). Omitting
the keyword retains older supplied-results-only behavior. Validate
arguments, response identity and authorization before dispatch.

Reproduce the measured example with the pinned dependencies from the first
section. The real SDK uses an offline HTTP mock transport:

```sh
python -m examples.openai_batch_demo --max-tokens 2444 > request.json
python -m examples.openai_batch_demo --max-tokens 2443 > refused.json
# exit 1, no output or SDK request
```

| Literal compact input array | Bytes | o200k_base tokens |
| --- | ---: | ---: |
| Full tool JSON strings | 52,964 | 11,138 |
| Contracted tool JSON strings | 8,270 | 2,444 |

The comparison uses the same two synthetic and public USGS fixture calls
as [the provider-neutral batch demo](BATCH.md). All 20 issues and 23 events
remain, with their original call IDs. The SDK test captures the outbound
request, reserializes its `input` array using ToolSlice's compact encoding,
and checks byte-for-byte equality to the budgeted payload. The projected array
passes at exactly 2,444 tokens or 8,270 bytes; one less refuses before the SDK
client is constructed. The demo also refuses a missing result or wrong
call ID against its independently fixed synthetic origin before client
construction. Each individual output string fits 2,000 tokens, but
the combined array does not.

These are literal local tokenizer counts of the compact serialized input
array. Provider-side token accounting, message framing, system prompts, the
rest of the request, and model accuracy are not measured. No live provider
acceptance or billing claim is made.

For raw HTTP tool results, preserve the original bytes until this boundary
rather than calling a permissive JSON parser. Use exactly one of
`source` and `source_json` per call, in the same batch. The optional
`max_input_bytes` caps the sum of raw UTF-8 JSON bytes (10,000,000 by
default), not parsed Python values or the HTTP wire stream. A malformed
second tool result, duplicate key inside even an omitted object, or
aggregate incoming-byte excess refuses the entire continuation before
SDK construction. See [the raw batch guide](BATCH.md#raw-json-across-a-batch).
