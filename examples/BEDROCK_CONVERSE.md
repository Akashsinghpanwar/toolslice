# Bedrock Converse: one complete budget for multiple tool results

A single assistant turn may request several tools. When sending their results
back, preserve every tool-use ID, all required fields, and every array row.
Do not return a partial batch or the original verbose data on failure.

The unreleased `project_bedrock_payload` adapter produces one compact
Converse user message of JSON tool-result blocks. It uses the same trusted
registry and exact aggregate budgets as the generic batch adapter, with
Bedrock's documented ID syntax. The caller remains responsible for authorizing
all tool calls/results, matching them to the current assistant turn, selecting
a model that supports JSON tool results, and handling a refusal. ToolSlice
never executes tools, calls Bedrock, or chooses fields autonomously.

Use after obtaining authorized results, before sending a continuation:

```python
import json
from toolslice import project_bedrock_payload

# Each call contains call_id, tool, and exactly one of source or source_json.
calls = [{"call_id": "tooluse_123", "tool": "list_issues", "source": {
    "issues": [{"id": 17, "status": "open", "debug": "not needed"}]}}]
policies = {"list_issues": {"type": "object", "fields": {
    "issues": {"type": "array", "items": {"type": "object", "fields": {
        "id": {"type": "integer"}, "status": {"type": "string"}}}}}}}
# Capture this independently from the original assistant tool-use turn.
expected_calls = [{"call_id": "tooluse_123", "tool": "list_issues"}]
message = json.loads(project_bedrock_payload(
    calls, policies, expected_calls=expected_calls, max_bytes=300))
assert message == {"role": "user", "content": [{"toolResult": {
    "toolUseId": "tooluse_123", "content": [{"json": {
        "issues": [{"id": 17, "status": "open"}]}}]}}]}
# Append message to the conversation after the original assistant tool-use turn.
# No SDK or API call is needed to build the message.
```

Use JSON objects/arrays as tool results (wrap scalar values in a named
object). Invalid or duplicate IDs, absent registry entries, wrong types,
ambiguous raw JSON, and oversize output raise a contract error before any
payload is returned. Do not pass the raw result to the model on that error.
The new optional `expected_calls` keyword verifies exact result ID/name
coverage against the independently saved originating assistant tool-use
blocks before source decoding or field projection. Omitting it preserves
the earlier supplied-results-only behavior. The SDK replay now builds the
assistant message independently of completed results and rejects missing
or mismatched calls before constructing the SDK client. The adapter
deliberately omits model-specific optional status fields.

## Reproduce the offline SDK experiment

From the development checkout, in a fresh environment:

```sh
python -m pip install . botocore==1.45.8 tiktoken==0.14.0
python -m examples.bedrock_converse_demo --max-bytes 7240 --max-tokens 2343
python -m unittest discover -s tests -p test_bedrock_demo.py -v
```

The demonstration builds a real Botocore Converse request using dummy
credentials and an intercepted HTTP transport. There are no AWS requests,
no cloud resources and no API charges. The tokenizer may fetch its public
vocabulary on first use; the SDK integration tests block network connections
after that warmup. Synthetic issue-list data and the frozen USGS catalog
subset are used, not live or private tool results.

| Compact final user message | Bytes | Literal o200k_base tokens | Rows |
| --- | ---: | ---: | ---: |
| Full-result comparator | 50,144 | 10,933 | 43 |
| ToolSlice | 7,240 | 2,343 | 43 |

Both tool-use IDs and all 20 issue / 23 event rows match the trusted projected
values in the actual serialized SDK request. A 7,239-byte or 2,342-token
limit refuses the entire continuation before SDK construction. These
measurements are for the compact JSON reconstruction of the captured final
message including its block framing, **not** the complete HTTP body,
provider token counts, billing or model accuracy. The SDK may serialize JSON
differently and the actual model may use different tokenization.

References: [AWS ToolResultBlock](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_ToolResultBlock.html),
[client-side tool use](https://docs.aws.amazon.com/bedrock/latest/userguide/tool-use-client-side.html).
