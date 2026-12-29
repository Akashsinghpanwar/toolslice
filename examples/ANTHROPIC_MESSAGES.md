# Claude Messages: complete parallel client tool results

When Claude requests several ordinary synchronous custom client tools in one
assistant turn, return one user message containing a corresponding
`tool_result` for every request. A missing result, swapped tool name or
partial budgeted batch should not be silently submitted.

The development `project_anthropic_payload` adapter contracts already
authorized JSON results, matches their IDs and names against the original
assistant turn, and budgets the complete compact user message. It does not
execute tools, verify authorization, or issue an API request. It supports
successful ordinary custom client tool calls only, not server tools,
computer/browser toolsets, late or asynchronous results, or error blocks.

```python
import json
from toolslice import project_anthropic_payload

# In a live application these IDs/names come from the actual assistant
# tool-use blocks, not the results. Validate arguments and authorize first.
expected = [{"call_id": "toolu_fixture", "tool": "list_issues"}]
calls = [{"call_id": "toolu_fixture", "tool": "list_issues",
          "source": {"issues": [{"id": 42, "debug": "discard"}]}}]
policies = {"list_issues": {"type": "object", "fields": {
    "issues": {"type": "array", "items": {"type": "object", "fields": {
        "id": {"type": "integer"}}}}}}}
message = json.loads(project_anthropic_payload(
    calls, policies, expected_calls=expected, max_bytes=200))
assert message == {"role": "user", "content": [{
    "type": "tool_result", "tool_use_id": "toolu_fixture",
    "content": '{"issues":[{"id":42}]}'}]}
# Append to the conversation directly after the original assistant turn.
# No provider call is made by ToolSlice.
```

Missing, duplicate, unexpected or mismatched result identities are rejected
before projection. Untrusted raw JSON is validated by the existing strict
decoder, with aggregate raw input limits. All selected values, order and
array rows survive the projection, or the entire message fails. Result
order follows the supplied list. Use the application's protocol-aware
error handling on refusal; never send an incomplete result message or
fall back to verbose raw data.

## Actual SDK serialization, no paid calls

From the development checkout:

```sh
python -m pip install . anthropic==2.25.0 httpx2==2.18.4 tiktoken==0.14.0
python -m examples.anthropic_messages_demo --max-bytes 8288 --max-tokens 2450
python -m unittest discover -s tests -p 'test_anthropic*.py' -v
```

The synthetic assistant turn and two authorized fixture results are fed to
the real SDK via a mocked HTTP transport with dummy credentials. Tests
intercept the serialized request and compare every JSON output with its
trusted projected value. No live Claude call is made. First-time tokenizer
vocabulary download may require network access; the integration test blocks
socket connections after warming it.

| Compact final user message | Bytes | Literal o200k_base tokens | Rows |
| --- | ---: | ---: | ---: |
| Full-data comparator | 52,982 | 11,144 | 43 |
| ToolSlice | 8,288 | 2,450 | 43 |

Both tool-use IDs and all 20 synthetic issue rows and 23 frozen USGS event
rows are preserved. A byte cap of 8,287, token cap of 2,449, missing call
or malformed output refuses before any SDK continuation. Literal
`o200k_base` counts here are **not Claude's tokenizer**, total prompt usage,
HTTP-body byte counts, billing, or an accuracy benchmark. Compact message
counts include result-block metadata and escaped JSON strings.

References: [Claude parallel client tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/parallel-tool-use)
and [handling tool calls](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls).
