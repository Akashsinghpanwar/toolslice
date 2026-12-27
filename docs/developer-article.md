# Stop truncating AI tool results: 4,949 tokens to 310 without dropping rows

An agent calls a tool to list open issues. The API returns 20 records, with
long descriptions, metadata and other fields. The agent only needs issue
IDs, titles, states and whether another page exists.

Do you pass everything to the model? Keep the first five rows? Cut the
response at a fixed character limit?

Those shortcuts either waste context or silently drop information. There
is another option: **preserve the rows and project the fields the
consumer actually needs.** This is particularly useful for structured AI
tool calls where you own the application's data contract.

![ToolSlice flow: 4,949 literal JSON tokens become 310, all 20 rows retained.](projection-flow.png)

## 1. Specify the fields before touching the output

Here's a small independent Python example using ToolSlice, an early
open-source library for strict JSON field projection.

```python
from toolslice import compile_policy

policy = {
    "type": "object",
    "fields": {
        "issues": {
            "type": "array",
            "items": {
                "type": "object",
                "fields": {
                    "id": {"type": "integer"},
                    "title": {"type": "string"},
                    "state": {"type": "string"},
                },
            },
        },
        "has_more": {"type": "boolean"},
    },
}

contract = compile_policy(policy)
raw = {
    "issues": [
        {"id": 1, "title": "Fix pagination", "state": "open",
         "description": "Long text that this consumer does not need"},
        {"id": 2, "title": "Add search", "state": "closed"},
    ],
    "has_more": True,
}

result = contract.project(raw)
print(result.value)
```

The result still contains two issues, in the original order, plus
`has_more`. The descriptions and unselected metadata are omitted.
Missing required fields or the wrong JSON type cause an explicit error.
No row is silently skipped.

The point is not to guess what the model needs. The developer chooses a
contract based on the task. If the question is about the text in those
descriptions, this policy is not appropriate.

## 2. Measure it, then enforce a real budget

The benchmark uses a synthetic 20-issue fixture and a frozen subset of public-domain
USGS historical earthquake data to make the comparison reproducible.

| Fixture | Original JSON tokens | Projected JSON tokens | Input rows retained |
|---|---:|---:|---:|
| Synthetic issues | 4,949 | 310 | 20/20 |
| Historical USGS subset | 5,940 | 1,989 | 23/23 |

These are literal compact JSON token counts using `tiktoken` and
`o200k_base`, not the full request context, billing, latency or model
accuracy. The USGS source originally returned 25 records; the fixture
excludes two non-USGS contributors before measurement. The original query,
source attribution and the scope of the selected fields are documented
in the [USGS fixture notes](https://github.com/Akashsinghpanwar/toolslice/blob/967de01a0559c12262d4e287aa5b6eb2a8ee2ca7/examples/usgs/README.md).

Try the same measurement with a pinned, tested development checkout:

```bash
git clone https://github.com/Akashsinghpanwar/toolslice.git
cd toolslice
git checkout --detach 967de01a0559c12262d4e287aa5b6eb2a8ee2ca7
python -m pip install tiktoken==0.14.0 .

toolslice examples/issues.json examples/policy.json \
  --encoding o200k_base --max-tokens 310 --report
```

Now reduce the budget by one:

```bash
toolslice examples/issues.json examples/policy.json \
  --encoding o200k_base --max-tokens 309
# exits 1; no JSON output
```

This is an important distinction from truncation. If the complete
contracted output does not fit, the tool refuses it instead of dropping
a record or returning the raw response.

## 3. Put the contract at the application boundary

In an OpenAI Responses function-call workflow, the application can build
the function result from the projected bytes:

```python
from toolslice import ContractError

try:
    payload = contract.payload(authorized_raw, encoding="o200k_base",
                               max_tokens=310)
except ContractError:
    # Stop, or handle the failure without returning raw data.
    raise

item = {
    "type": "function_call_output",
    "call_id": actual_call_id,
    "output": payload.decode("utf-8"),
}
```

Here `authorized_raw` is the result of an application tool that already
performed its access checks; `actual_call_id` comes from the originating
response. The example's [SDK integration test](https://github.com/Akashsinghpanwar/toolslice/blob/967de01a0559c12262d4e287aa5b6eb2a8ee2ca7/examples/OPENAI_RESPONSES.md)
uses the real Python SDK with an HTTP mock transport. It verifies the exact
serialized output, including the call ID, and confirms the request is
never constructed when a required field is missing or the budget is too
small. There is no live provider/model call.

The payload-only path validates the full source but doesn't tokenize
discarded fields just to calculate a savings report.

## 4. Where I wouldn't use this approach

Field projection isn't semantic summarization, a security layer, or a
universal accuracy guarantee. Selected strings can still contain private
data or instructions, and a task can genuinely need an omitted field.
Authorization belongs upstream. Validate the contract with the people who
use the answers, and evaluate task accuracy and total usage independently.

The same pattern works at an MCP tool boundary if its advertised
output schema matches the contracted result. Do not silently change the
shape of a result already bound to a different schema.

The runnable examples, tests and local playground are in
[ToolSlice on GitHub](https://github.com/Akashsinghpanwar/toolslice).
The alpha is MIT-licensed; the newer tested checkout is a development
version, not a new published package release.

I'm interested in a concrete failure mode: what is the largest structured
tool result your agent receives, and which fields does the downstream
consumer actually require?

*AI-assisted development and drafting. All counts are from the included
fixtures and the demonstrated tests; no unmeasured billing or accuracy
claims.*
