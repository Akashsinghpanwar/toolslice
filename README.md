# ToolSlice ⚡

**Don't send 33 KB of API response to your AI agent when it needs 1 KB.**

ToolSlice is a tiny Python library and CLI that lets your AI agent receive
only the fields your application approves from large API or MCP tool responses. Keep every array row, enforce hard
output limits, and fail closed instead of truncating or returning raw data.
No model, API key, telemetry or mandatory runtime dependencies.

**Choose your starting point:**

- [Try the visual demo](https://akashsinghpanwar.github.io/toolslice/) in your browser, no installation.
- [Run the 30-second Python demo](#try-v040-in-30-seconds), no Git or API key.
- [Add a tool-output test to your project](examples/ci_starter/README.md), now including MCP batch checks using the released v0.4.0 wheel.
- [Use the AI agent skill](skills/toolslice/SKILL.md) to guide a local payload audit in plain English.

[Download v0.4.0](https://github.com/Akashsinghpanwar/toolslice/releases/tag/v0.4.0) · [Open in Colab](https://colab.research.google.com/github/Akashsinghpanwar/toolslice/blob/main/examples/quickstart.ipynb) · [Notebook source](examples/quickstart.ipynb) · [Reference guide](GUIDE.md) · [Report a use case](https://github.com/Akashsinghpanwar/toolslice/issues/new/choose)

![Measured synthetic issue-list projection: 4,949 to 310 literal JSON tokens, all 20 rows preserved, refuse incomplete or oversize output.](docs/projection-flow.png)

## Try v0.4.0 in 30 seconds

The [latest GitHub early alpha](https://github.com/Akashsinghpanwar/toolslice/releases/tag/v0.4.0) adds complete scope-bound MCP batch projection, CLI aggregate budgets and headroom reports, and Windows/Linux CLI checks. Python 3.10+, no Git required:

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/toolslice/releases/download/v0.4.0/toolslice-0.4.0-py3-none-any.whl#sha256=23e94f1a89a48b5a8215bc1e709acb2e0df82cbb0562b25e012527b407c86227'
toolslice --demo
toolslice --demo --max-bytes 1090
```

The demo retains 20/20 rows at 1,091 compact UTF-8 bytes; the one-byte-smaller
limit refuses without a partial result. These are fixture bytes, not
provider billing. [Using uv? Install with explicit checksum enforcement](GUIDE.md#install-with-uv-and-enforce-the-checksum). Development examples in the earlier documentation are
included in v0.4.0; older v0.3.0 pins below remain reproducible.

## Use as an AI agent skill

Install the reviewed skill into your current project (Node.js 22.20+, using
the third-party [skills CLI](https://github.com/vercel-labs/skills)):

```sh
npx --yes skills@1.13.1 add https://github.com/Akashsinghpanwar/toolslice/tree/160deb5cc50cef396b132b5f62445ab235a6e5a8/skills/toolslice --skill toolslice --agent codex claude-code --project --copy --yes --no-telemetry --no-config
```

This installs the skill for both Codex and Claude Code in the current
project, not globally. To install for just one, supply only its agent name.
The CLI and skill revision are pinned; installation telemetry is disabled.
The command writes local skill files and a project lockfile. Alternatively,
copy the [reviewed skill folder](https://github.com/Akashsinghpanwar/toolslice/tree/160deb5cc50cef396b132b5f62445ab235a6e5a8/skills/toolslice)
manually into `.agents/skills/` (Codex) or `.claude/skills/` (Claude Code).

Restart your coding agent session and ask:

> Use the toolslice skill to reduce my AI agent's tool payloads while keeping
> every required field and row. Start with the offline demo, then inspect a
> local representative capture and prove the output fits my budget.

The [Agent Skills](https://agentskills.io/) format provides portable guidance,
not automatic model integration. It uses the released Python wheel and
explains how to verify selected values, scope and byte budgets without
sending user data to a provider. In an isolated project the installer found
one skill and copied byte-identical instructions into both agent paths.
The workflow was replayed locally against the released v0.4.0 wheel;
no model-specific behavior, actual model calls, or user installs were tested.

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
- Verify the [complete original call scope](examples/BATCH.md#verify-the-original-call-scope) before projection; [extract IDs from the original provider turn](examples/BATCH.md#extract-the-scope-from-the-original-provider-turn-development) (development).
- [Explicit terminal tool failures](examples/BATCH.md#explicit-terminal-tool-failures-development) for Claude and supported Bedrock models (development).

Keep the policy under application control. Authorize data access **before**
projection; ToolSlice does not infer relevance, detect secrets, or guarantee
that the selected fields are safe or sufficient. Development error handling
suppresses upstream exception causes in standard tracebacks (including tokenizer
exceptions that echo input). Keep raw input, exception internals and captured
locals out of logs; this is not a general redaction or data-loss-prevention tool.

## Measured examples

| Fixture | Literal JSON tokens (before → after) | Rows kept |
| --- | ---: | ---: |
| Synthetic issue list | 4,949 → 310 (93.74% less) | 20/20 |
| Frozen USGS catalog subset | 5,940 → 1,989 (66.52% less) | 23/23 |
| Two tool calls, Responses SDK input array | 11,138 → 2,444 | 43/43 |
| Two tool calls, Chat Completions tool message array (development) | 11,136 → 2,442 | 43/43 |

Counts use local `o200k_base` tokenization of the compact JSON or exact
serialized input array (including output-string escaping), not total prompt
usage, model accuracy, API billing or upstream response size. The USGS
subset is historical and curated. [Reproduce the measurements](GUIDE.md#measure-and-cap-real-json-token-counts).

## Interactive playground

[Open the live playground](https://akashsinghpanwar.github.io/toolslice/) in your browser; no install or sign-in required.

[Download the standalone HTML](https://github.com/Akashsinghpanwar/toolslice/blob/main/docs/index.html)
using GitHub's download/raw-file control, then open it locally in your
browser. Inspect both fixtures and try exact versus too-small budgets.
The URL fragment remembers the public fixture, budget unit and integer limit.
The page uses precomputed Python results; it doesn't project arbitrary new
inputs or call a live model. [Details](GUIDE.md#interactive-playground).

## Integrations

| Example | What it demonstrates |
| --- | --- |
| [Copyable CI contract starter](examples/ci_starter/README.md) | Gate policy changes, exact output fidelity and complete parallel calls; [get the tested files without Git](examples/ci_starter/README.md#get-the-starter-files) |
| [Raw JSON boundary](examples/RAW_JSON.md) | Reject ambiguous duplicate keys before parsing |
| [Batch projection](examples/BATCH.md) | One aggregate byte/token budget across tools; [CLI](examples/BATCH.md#complete-batches-from-the-command-line-development) and [redacted budget headroom](examples/BATCH.md#budget-headroom-without-logging-tool-data-development) (development) |
| [MCP stdio](GUIDE.md#try-a-real-local-mcp-tool) | Real SDK, derived output schema, explicit failures |
| [Client-side MCP projection](examples/MCP_CLIENT.md) | No server changes; strict single/batch projection, MCP SDK 1.29 and 2.4 (development) |
| [Complete paginated results](examples/PAGINATION.md) | Check snapshot and cursor chain before one aggregate output budget |
| [LangChain MCP](examples/LANGCHAIN_MCP.md) | Separate model-visible text from the application artifact |
| [OpenAI Responses](examples/OPENAI_RESPONSES.md) | Actual SDK serialization via mock transport, no paid calls |
| [OpenAI Chat Completions](examples/CHAT_COMPLETIONS.md) | Complete scope-bound tool messages and actual offline SDK serialization (development) |
| [USGS tutorial](examples/usgs/tutorial.md) | Project a frozen real-world public dataset |
| [GitHub release-list tool](examples/github_releases/README.md) | Real public API page: 3 releases, 66 assets, 86.08% fewer compact JSON bytes |
| [Claude Messages](examples/ANTHROPIC_MESSAGES.md) | Complete parallel client tool results, verified original call IDs |
| [AWS Bedrock Converse](examples/BEDROCK_CONVERSE.md) | Complete multi-tool JSON message, actual offline SDK serialization |
| [Pydantic AI](examples/PYDANTIC_AI.md) | Actual tool-return boundary, no provider calls |
| [Pydantic consumer](examples/SCHEMA_IMPORT.md#real-nested-pydantic-consumer) | Import the actual nested consumer schema and validate emitted bytes |
| [AsOf Guard + ToolSlice v0.3.0](https://github.com/Akashsinghpanwar/asof-guard/blob/106a8f87c2904377139391be5028d2fe6fe31adc/examples/cross_project/CONTEXT_PROJECTION.md) | 96.1% smaller illustrative JSON payloads, all 168 context and evidence checks pass |

## Try it in 30 seconds

This older section is retained for v0.3.0 reproduction.

v0.3.0 adds original-call coverage for parallel tool results, new provider
adapters, and strict consumer schema import.

Python 3.10+, in a fresh virtual environment. The pinned wheel is the
actual published release; pip verifies its SHA-256. No Git required:

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/toolslice/releases/download/v0.3.0/toolslice-0.3.0-py3-none-any.whl#sha256=870f465f47e907097a715fd54aae01c19b27c6e8f98d7b42f6735eda48821339'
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

This uses the exact [v0.3.0 GitHub pre-release](https://github.com/Akashsinghpanwar/toolslice/releases/tag/v0.3.0).
The [initial v0.1.0 alpha](https://github.com/Akashsinghpanwar/toolslice/releases/tag/v0.1.0)
predates this demo and newer integrations. The v0.2.0 tag remains unchanged. No PyPI release.
[Installation and release details](GUIDE.md#install).

## Learn more

- [Measured comparison with recoverable MCP previews](examples/SHRINKFIT_COMPARISON.md)

- [Field projection walkthrough](docs/developer-article.md)
- [Contract format](GUIDE.md#contract-format)
- [Schema generation](GUIDE.md#generate-a-schema-for-your-tool-consumer) and [strict output-schema import](examples/SCHEMA_IMPORT.md)
- [Compatibility gates in CI](GUIDE.md#detect-an-incompatible-output-contract-change-in-ci)
- [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [Release checklist](RELEASING.md)

ToolSlice addresses the verbose-tool-result problem discussed in
[MCP field projection #1704](https://github.com/modelcontextprotocol/modelcontextprotocol/issues/1704).
It complements existing projection/query tools; it is not an MCP proxy or
a protocol standard. Do not silently shrink a result bound to a different
advertised output schema. See the [reference guide](GUIDE.md) for limitations.

MIT licensed · Early alpha · AI-assisted development; review before production use.
