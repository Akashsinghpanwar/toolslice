# Fit complete tool results into a Pydantic AI agent's context

Use ToolSlice when you know which fields an agent needs and cannot safely
truncate rows or silently substitute raw data. This runnable example
executes the actual Pydantic AI 2.85.0 agent/tool-request loop using its
local `FunctionModel`, not a provider or a simulated tool-return envelope.

Install from a development checkout (Python 3.12):

```sh
python -m pip install pydantic-ai-slim==2.85.0 tiktoken==0.14.0 .
python -m examples.pydantic_ai_demo
```

The example captures the real `ToolReturnPart.model_response_str()` text
from two independent local runs on the synthetic issue fixture. No provider
calls, API key or learned model. The tokenizer may fetch its public vocabulary
on first use; the replay tests warm it before blocking socket connections.

| Actual literal tool-return text | Before | After |
| --- | ---: | ---: |
| Compact UTF-8 bytes | 33,522 | 1,091 |
| Local o200k_base tokens | 4,949 | 310 |
| Issue rows | 20 | 20 |

These are the actual SDK model-bound text strings within the local function
model, not provider request framing, total prompt tokens, bills, speed
or model quality. The raw comparator is **only for the bundled synthetic
data**. Do not send raw real-world tool content to a model as a baseline.

## Production pattern

The developer owns the projection policy and byte/token caps; the tool
first authorizes data access and validates arguments. Return the complete
projected JSON string rather than allowing automatic truncation or raw
fallback. On contract failure, the example raises a fixed safe error,
terminating the agent run without a second model request.

```sh
python -m examples.pydantic_ai_demo --max-bytes 1090
python -m examples.pydantic_ai_demo --max-tokens 309
```

Both intentionally exit 1 with an empty stdout. Missing and incorrectly
typed required fields fail the same way. Call identity and exact selected
row order are verified in the tests. No model-generated policy is accepted.

See [official Pydantic AI testing guide](https://pydantic.dev/docs/ai/guides/testing/)
for local model testing and [source example](pydantic_ai_demo.py).
The library has no mandatory agent-framework dependency. Test the actual
production provider and message framing independently before using budgets
as total context limits.

```sh
python -m unittest discover -s tests -p test_pydantic_ai_demo.py -v
```
