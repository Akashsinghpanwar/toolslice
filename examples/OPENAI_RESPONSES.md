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
