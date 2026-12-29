# ToolSlice ⚡

**Don't send 33 KB of API response to your AI agent when it needs 1 KB.**

ToolSlice is a tiny Python library and CLI that projects verbose AI tool JSON
into a developer-defined, typed contract. Keep every array row, enforce hard
output limits, and fail closed instead of truncating or returning raw data.
No model, API key, telemetry or mandatory runtime dependencies.

[Download v0.2.0](https://github.com/Akashsinghpanwar/toolslice/releases/tag/v0.2.0) · [Open in Colab](https://colab.research.google.com/github/Akashsinghpanwar/toolslice/blob/main/examples/quickstart.ipynb) · [Notebook source](examples/quickstart.ipynb) ·
[Quickstart](#try-it-in-30-seconds) · [Reference guide](GUIDE.md) ·
[Interactive playground](#interactive-playground) · [Examples](#integrations) ·
[Report a use case](https://github.com/Akashsinghpanwar/toolslice/issues/new/choose)

![Measured synthetic issue-list projection: 4,949 to 310 literal JSON tokens, all 20 rows preserved, refuse incomplete or oversize output.](docs/projection-flow.png)

## Try it in 30 seconds

The v0.3.0 snapshot adds originating-call coverage, new provider adapters,
and stricter consumer schema import. Once the [v0.3.0 GitHub pre-release](https://github.com/Akashsinghpanwar/toolslice/releases/tag/v0.3.0)
is published, download its wheel, verify the accompanying SHA-256 checksums,
install in a fresh Python 3.10+ environment and run `toolslice --demo`.
The v0.2.0 quickstart below remains pinned for reproducibility.

Python 3.10+, in a fresh virtual environment. The pinned wheel is the
actual published release; pip verifies its SHA-256. No Git required:

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/toolslice/releases/download/v0.2.0/toolslice-0.2.0-py3-none-any.whl#sha256=cd49d6e3b4e68e54b77bddd71dcc251d72127deb3065bc3eabb13f3b07cdc3ae'
toolslice --demo
```

```text
Source compact JSON:     33,522 bytes
Projected compact JSON:   1,091 bytes
Reduction:                96.75%
Issue rows retained:      20/20
```

Try `toolslice --demo --max-bytes 1090`: exits 1 without emitting a partial
result. No checkout or fixture file needed after installation.

This uses the exact [v0.2.0 GitHub pre-release](https://github.com/Akashsinghpanwar/toolslice/releases/tag/v0.2.0).
The [initial v0.1.0 alpha](https://github.com/Akashsinghpanwar/toolslice/releases/tag/v0.1.0)
predates this demo and newer integrations. This snapshot identifies itself as `0.3.0`; the v0.2.0 tag remains unchanged. No PyPI release.
[Installation and release details](GUIDE.md#install).

## Use it in your agent

For an issue-list tool, keep the fields the model needs while retaining the
entire array and its original order. This example uses the same released wheel.

<!-- released-api-example:start -->
```python
from toolslice import project

policy = {
    "type": "object",
    "fields": {
        "issues": {"type": "array", "items": {
            "type": "object",
            "fields": {
                "id": {"type": "integer"},
                "status": {"type": "string"},
            },
        }},
    },
}
raw = {"issues": [
    {"id": 42, "status": "open", "debug_metadata": "not needed"},
    {"id": 17, "status": "closed", "debug_metadata": "not needed"},
]}
result = project(raw, policy, max_bytes=100)
assert result.value == {"issues": [
    {"id": 42, "status": "open"},
    {"id": 17, "status": "closed"},
]}
print(result.value)
```
<!-- released-api-example:end -->

- Select explicit fields and validate strict JSON types, including nested arrays.
- Preserve row counts and order. Missing required fields or wrong types fail.
- Enforce compact UTF-8 byte limits and optional exact local tokenizer budgets.
- Generate a closed JSON Schema from the same trusted contract and compare
  proposed output contracts before deployment.
- Project raw JSON while rejecting duplicate keys anywhere in the input.
- Budget multiple function outputs together, preserving their call IDs.
- On development main, verify the [complete original call scope](examples/BATCH.md#verify-the-original-call-scope-development) before projection.

Keep the policy under application control. Authorize data access **before**
projection; ToolSlice does not infer relevance, detect secrets, or guarantee
that the selected fields are safe or sufficient.

## Measured examples

| Fixture | Literal JSON tokens (before → after) | Rows kept |
| --- | ---: | ---: |
| Synthetic issue list | 4,949 → 310 (93.74% less) | 20/20 |
| Frozen USGS catalog subset | 5,940 → 1,989 (66.52% less) | 23/23 |
| Two tool calls, Responses SDK input array | 11,138 → 2,444 | 43/43 |

Counts use local `o200k_base` tokenization of the compact JSON or exact
serialized input array (including output-string escaping), not total prompt
usage, model accuracy, API billing or upstream response size. The USGS
subset is historical and curated. [Reproduce the measurements](GUIDE.md#measure-and-cap-real-json-token-counts).

## Interactive playground

[Download the standalone HTML](https://github.com/Akashsinghpanwar/toolslice/blob/f81c797c3213d9369bbc7ab3c9e8b430151c4151/docs/index.html)
using GitHub's download/raw-file control, then open it locally in your
browser. Inspect both fixtures and try exact versus too-small budgets.
The page uses precomputed Python results; it doesn't project arbitrary new
inputs or call a live model. [Details](GUIDE.md#interactive-playground).

## Integrations

| Example | What it demonstrates |
| --- | --- |
| [Copyable CI contract starter](examples/ci_starter/README.md) | Gate policy changes and exact output fidelity |
| [Raw JSON boundary](examples/RAW_JSON.md) | Reject ambiguous duplicate keys before parsing |
| [Batch projection](examples/BATCH.md) | One aggregate byte/token budget across tools |
| [MCP stdio](GUIDE.md#try-a-real-local-mcp-tool) | Real SDK, derived output schema, explicit failures |
| [LangChain MCP](examples/LANGCHAIN_MCP.md) | Separate model-visible text from the application artifact |
| [OpenAI Responses](examples/OPENAI_RESPONSES.md) | Actual SDK serialization via mock transport, no paid calls |
| [USGS tutorial](examples/usgs/tutorial.md) | Project a frozen real-world public dataset |
| [Claude Messages (development)](examples/ANTHROPIC_MESSAGES.md) | Complete parallel client tool results, verified original call IDs |
| [AWS Bedrock Converse (development)](examples/BEDROCK_CONVERSE.md) | Complete multi-tool JSON message, actual offline SDK serialization |
| [Pydantic AI](examples/PYDANTIC_AI.md) (development) | Actual tool-return boundary, no provider calls |
| [Pydantic consumer (development)](examples/SCHEMA_IMPORT.md#real-nested-pydantic-consumer) | Import the actual nested consumer schema and validate emitted bytes |
| [AsOf Guard + ToolSlice v0.2.0](https://github.com/Akashsinghpanwar/asof-guard/blob/bc8d948296c48624c2090570194f4b21a4aa84a5/examples/cross_project/README.md#try-both-released-packages-in-30-seconds) | 94.2% smaller illustrative JSON payloads, all 168 evidence checks pass |

## Learn more

- [Measured comparison with recoverable MCP previews](examples/SHRINKFIT_COMPARISON.md)

- [Field projection walkthrough](docs/developer-article.md)
- [Contract format](GUIDE.md#contract-format)
- [Schema generation](GUIDE.md#generate-a-schema-for-your-tool-consumer) and [strict output-schema import (development)](examples/SCHEMA_IMPORT.md)
- [Compatibility gates in CI](GUIDE.md#detect-an-incompatible-output-contract-change-in-ci)
- [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [Release checklist](RELEASING.md)

ToolSlice addresses the verbose-tool-result problem discussed in
[MCP field projection #1704](https://github.com/modelcontextprotocol/modelcontextprotocol/issues/1704).
It complements existing projection/query tools; it is not an MCP proxy or
a protocol standard. Do not silently shrink a result bound to a different
advertised output schema. See the [reference guide](GUIDE.md) for limitations.

MIT licensed · Early alpha · AI-assisted development; review before production use.
