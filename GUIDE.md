# ToolSlice reference guide

[Back to quickstart](README.md) · [Examples](examples/) · [Release checklist](RELEASING.md)

**Don't send 33 KB of API response to your AI agent when it needs 1 KB.**

ToolSlice selects only the fields your tool consumer actually needs, verifies
their types, preserves array order and length, and refuses to silently
truncate required information. Local Python library and CLI, no model,
network, telemetry or required runtime dependencies. Optional token counting
uses a local tokenizer after its vocabulary is installed.

```text
Synthetic issue-list payload     33,522 bytes
Contracted result                 1,091 bytes
Reduction                        96.75%
Rows retained                    20 / 20
```

These are compact UTF-8 JSON bytes measured on the included synthetic example.
On a second, real historical USGS catalog subset, the same approach preserves
all 23 input events and reduces literal JSON tokens from 5,940 to 1,989
(66.52%, `o200k_base`). Neither experiment measures API billing, full prompt
cost or model accuracy.

[Try the offline playground](#interactive-playground) ·
[Read the field-projection walkthrough](docs/developer-article.md) ·
[Read the practical USGS tutorial](examples/usgs/tutorial.md) ·
[v0.3.0 GitHub pre-release](https://github.com/Akashsinghpanwar/toolslice/releases/tag/v0.3.0) ·
[Report a use case or regression](https://github.com/Akashsinghpanwar/toolslice/issues/new/choose)

![Measured synthetic issue-list projection: 4,949 to 310 literal JSON tokens, all 20 rows preserved, refuse incomplete or oversize output.](docs/projection-flow.png)

## Interactive playground

**No installation:** open the [development standalone HTML file on GitHub](https://github.com/Akashsinghpanwar/toolslice/blob/main/docs/index.html),
use GitHub's download/raw-file control to save `index.html`, then open it
locally in your browser. GitHub's source viewer does not execute the demo.

Inspect both fixtures, trusted policies, actual projected outputs and measured
byte and token counts. Try a budget exactly equal to the result, then one
below it: the complete output is refused rather than truncated. The page
works offline, with no upload or telemetry. The browser compares budgets
against precomputed Python results; it does not execute arbitrary projection
policies or tokenize new inputs. The address fragment stores only the public
fixture key, measurement unit and valid positive integer limit (or a fixed
invalid marker). Reopen the same page with it to restore the selected state.

The initial v0.1.0 release predates the playground, USGS fixture and policy
compatibility comparison. Use the demo-capable checkout below, not the alpha
archive, to regenerate the page with `python -m pip install tiktoken==0.14.0`
and `python -m examples.build_playground`.

## Install

**Latest early alpha (v0.4.0):** [Download the approved release](https://github.com/Akashsinghpanwar/toolslice/releases/tag/v0.4.0) with Python 3.10+ and a fresh virtual environment:

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/toolslice/releases/download/v0.4.0/toolslice-0.4.0-py3-none-any.whl#sha256=23e94f1a89a48b5a8215bc1e709acb2e0df82cbb0562b25e012527b407c86227'
toolslice --help
```

The v0.4.0 source tag includes the previously labelled development examples.
The v0.3.0 section below is retained for reproduction. No PyPI upload.

### Install with uv and enforce the checksum

If you already use [uv](https://docs.astral.sh/uv/), start in a fresh project
directory. This uses an isolated virtual environment and explicitly requires
hash verification of the released wheel (tested with uv 0.13.15 and Python 3.12):

```sh
uv venv --python 3.12 .venv
# Activate .venv (for example, on Linux/macOS: source .venv/bin/activate).
uv pip install --require-hashes --no-deps 'https://github.com/Akashsinghpanwar/toolslice/releases/download/v0.4.0/toolslice-0.4.0-py3-none-any.whl#sha256=23e94f1a89a48b5a8215bc1e709acb2e0df82cbb0562b25e012527b407c86227'
toolslice --demo --max-bytes 1091
toolslice --demo --max-bytes 1090
```

The first demo succeeds with all 20 rows; the second exits 1 without any
projected output. An independently attempted install with a deliberately wrong
SHA-256 and a fresh cache failed before installation in `uv pip --require-hashes`.
We do not recommend substituting `uvx --from` for the checksum-enforced
install: the tested uv 0.13.15 invocation ran despite an incorrect URL hash
fragment. This observation is specific to that version and invocation.



**Early alpha (v0.3.0):** Python 3.10+. Install the checksum-pinned published wheel (no Git required):

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/toolslice/releases/download/v0.3.0/toolslice-0.3.0-py3-none-any.whl#sha256=870f465f47e907097a715fd54aae01c19b27c6e8f98d7b42f6735eda48821339'
toolslice --help
```

The [release page](https://github.com/Akashsinghpanwar/toolslice/releases/tag/v0.3.0)
contains the distribution artifacts. No PyPI distribution is claimed.

**Examples and integrations:** clone the tagged snapshot to reproduce the release
examples, including the raw JSON and multi-call APIs, notebook, consumer schema import,
provider adapters and measured comparison against the actual Shrinkfit SDK:

```sh
git clone --branch v0.3.0 https://github.com/Akashsinghpanwar/toolslice.git
cd toolslice
python -m pip install -e .
```

For the full parallel-call CI starter, [download the pinned starter snapshot](examples/ci_starter/README.md#get-the-starter-files),
added after the release and tested with its wheel. The v0.3.0 source
archive contains the earlier compatibility-only starter.

The [release CI](https://github.com/Akashsinghpanwar/toolslice/actions/runs/52594496242) passed all 16 jobs. The original v0.1.0 alpha predates these examples. Use separate virtual
environments for different versions.

## Try it in 30 seconds

The v0.3.0 release includes a bundled offline demo. With Python
installed, use a fresh virtual environment:

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/toolslice/releases/download/v0.3.0/toolslice-0.3.0-py3-none-any.whl#sha256=870f465f47e907097a715fd54aae01c19b27c6e8f98d7b42f6735eda48821339'
toolslice --demo
toolslice --demo --max-bytes 1090
# second command exits 1, no partial demo output
```

No clone, fixture file, model or API key is needed to run the demo. It
measures the synthetic source and projection, preserving all 20 issue rows.
This pins the v0.3.0 early-alpha release, not the initial v0.1.0 release.

From the demo-capable checkout above, run:

```sh
python -m toolslice examples/issues.json examples/policy.json --report
```

The output JSON contains issue IDs, titles, states and the pagination flag.
The size report is emitted separately on stderr. Try a too-small budget:

```sh
python -m toolslice examples/issues.json examples/policy.json --max-bytes 5
# exit 1; no JSON output
```

Exit 0: complete projected JSON. Exit 1: selected output exceeds a byte or token budget.
Exit 2: invalid input, missing required field, mismatched type, or invalid policy.
No error falls back to returning the original payload.
In development, use [`--max-input-bytes`](examples/RAW_JSON.md#bound-file-reads-in-the-cli-development) to lower the CLI's per-file raw-input cap independently of output budgets.

## Measure and cap real JSON token counts

Install the optional tokenizer from the cloned repo:

```sh
python -m pip install '.[tokens]'
python -m toolslice examples/issues.json examples/policy.json --encoding o200k_base --report
# source_tokens: 4949, output_tokens: 310, saved_tokens: 4639

python -m toolslice examples/issues.json examples/policy.json --encoding o200k_base --max-tokens 309
# exit 1; no JSON output
```

The included synthetic fixture measures **4,949 → 310 literal JSON tokens**
(93.74% reduction) using [tiktoken](https://github.com/openai/tiktoken) 0.14.0, `o200k_base`. This measures the
compact serialized JSON, not message framing, other prompt context, model
output, or API billing. Choose the encoding appropriate to your application.
First use may fetch the public tokenizer vocabulary; actual JSON is tokenized
locally, never sent to an API. Special-token-looking strings are counted as
literal text. The CLI's final newline is not included.

Python: `project(raw, policy, encoding="o200k_base", max_tokens=500)` (also
supported by a compiled policy). If you specify both byte and token limits,
both must pass. Missing tokenizer, invalid encoding, or invalid options fail
closed (exit 2); no approximate byte-to-token conversion or raw fallback.

### Measure a real API-derived payload

The [USGS earthquake catalog fixture](examples/usgs/README.md) is a frozen
historical subset of 23 USGS-only records, with documented source query,
license and hashes. ToolSlice preserves all 23 inputs (including event IDs,
time, magnitude/type and coordinates) while reducing compact JSON from
16,471 to 5,998 bytes (63.58%) and literal o200k_base JSON tokens from
5,940 to 1,989 (66.52%). These measurements are from the curated subset,
not the entire original response nor a model benchmark. See the example
for limitations and exact reproducible commands.

### Budget a complete Responses API continuation

In the latest development checkout, project multiple already-authorized
function results into the exact compact JSON representation of the input
array. The [offline SDK demo](examples/OPENAI_RESPONSES.md#budget-multiple-function-results-together)
retains 43 rows across two calls, reduces the literal array from 11,138 to
2,444 o200k_base tokens, and refuses a 2,443-token cap before sending anything.
This measures the serialized input array (including escaped output strings),
not model prompt usage or billing. The development batch helper also accepts
raw UTF-8 JSON from multiple tools and checks their aggregate raw input cap
([guide](examples/BATCH.md#raw-json-across-a-batch)).

## Use it in your agent

```python
from toolslice import project

policy = {
    "type": "object",
    "fields": {
        "id": {"type": "integer"},
        "status": {"type": "string"},
        "next_page": {"type": "string", "nullable": True},
    },
}

raw = {
    "id": 42, "status": "open", "next_page": None,
    "debug_metadata": "not needed in the model context",
}
result = project(raw, policy, max_bytes=500)
assert result.value == {"id": 42, "status": "open", "next_page": None}
print(result.report())
```

Put the policy at the trusted application boundary, **not** under model control.
The agent must be designed to consume the projected contract; keep source data
in your existing system and do not silently replace an MCP result that must
conform to an advertised output schema.

### Contract a raw JSON response before parsing

In the latest development checkout, use `project_json_payload(raw, policy)`
when a tool or HTTP response arrives as UTF-8 bytes or JSON text. This
rejects duplicate keys anywhere in the input, including omitted fields, and
enforces an input byte cap before decoding. A normal `json.loads` can silently
keep only the last duplicate key, which makes later projection too late to
identify the ambiguity. [See the raw JSON example](examples/RAW_JSON.md).

### Budget multiple tool results together

For a batch of tool responses, the latest development checkout provides
`project_batch_payload(calls, policies, max_bytes=..., encoding=..., max_tokens=...)`.
It preserves every call ID and result order, projects through a trusted
per-tool registry, and checks the **complete serialized envelope** against a
single budget. A malformed or oversized result refuses the entire batch.
[Try the measured two-tool fixture](examples/BATCH.md).

### Reuse a validated contract in a long-running service

```python
from toolslice import compile_policy

contract = compile_policy(policy)  # validate once at startup
schema = contract.output_schema()  # same snapshot used for both operations
result = contract.project(raw, max_bytes=500)
```

Compiling takes a read-only snapshot of the nested policy; later edits to the
original dictionary or to an exported schema cannot change it. Reuse the
compiled policy across requests; each call validates the new source and byte
budget and returns a separate output. Build a new compiled policy to change
the contract. Do not mutate the input payload during a call. The ordinary
`project(raw, policy)` and `output_schema(policy)` APIs still work with either
a dictionary or a compiled policy.

### Return the payload without calculating a savings report

If the application needs only the compact JSON, use the payload-only API
in the pinned development checkout above:

```python
from toolslice import compile_policy, project_payload

contract = compile_policy(policy)
body = contract.payload(raw, encoding="o200k_base", max_tokens=310)
assert isinstance(body, bytes)
# Equivalent: project_payload(raw, contract, encoding="o200k_base", max_tokens=310)
```

It returns the exact same compact UTF-8 bytes as `encode(project(raw, contract).value)`,
validates even discarded fields, preserves all selected rows and enforces
identical output bounds. It avoids serializing and tokenizing the entire original
source just to compute savings. Use `project` if you need source sizes and
reports. In the development CLI, both projected JSON and machine-readable
reports use UTF-8 independent of the host code page; use a byte-preserving
redirect. The CLI without `--report` uses the payload-only path; adding
`--report` preserves metrics and the same stdout. There is still no partial
output or raw fallback, and the full source is already in application memory.
This does not reduce the upstream API payload size or enforce provider billing.

## Generate a schema for your tool consumer

Create the JSON Schema representing the projected result:

```sh
python -m toolslice --schema examples/policy.json
```

Or call `output_schema(policy)` in Python. It produces a Draft 2020-12 schema
with closed objects, required and optional properties, nested arrays, and
nullable types. Generate the schema from the same trusted policy you deploy
so the field selection and advertised contract do not drift.

This schema describes projected JSON, not the raw upstream response.
For MCP, use it as the basis for a new tool's output schema (object root);
do not silently shrink a response already bound to a different output schema.
Individual providers can support only a subset of JSON Schema; no live
provider acceptance is asserted. JSON Schema considers mathematical integers
such as 1.0 valid integers; ToolSlice's Python integer policy is stricter.

## Detect an incompatible output-contract change in CI

Compare old and proposed policies before deployment:

```sh
python -m toolslice --compare old-policy.json new-policy.json
```

This emits a bidirectional compatibility report. Exit 0 means every output
shape allowed by the proposed policy is accepted by the old **closed**
consumer contract. Exit 1 means the proposed output may break that consumer;
exit 2 means an invalid policy or command. The report also checks the
reverse direction, including path-specific unexpected fields, missing
required-field guarantees and incompatible types.

Important examples:

| Proposed change | Old consumer accepts every proposed output? |
| --- | --- |
| Add an optional field to a closed object | No (the extra field may appear) |
| Remove an optional field | Yes |
| Required field becomes optional | No |
| Integer becomes number | No (float may appear) |
| Number becomes integer | Yes |
| Non-nullable becomes nullable | No |
| Add an allowed string enum value (development) | No |
| Remove an allowed string enum value (development) | Yes |

Python equivalent: `compare_policies(old, new)` also accepts compiled
contracts. Paths use JSON Pointer escaping, with `*` indicating array items
and an empty root path. The check uses ToolSlice's strict Python scalar
types, not broader JSON Schema mathematical-integer semantics. It compares
possible projected **output shapes and explicit string domains**, not acceptance of upstream input,
semantic sufficiency, object-key serialization order, external provider
subsets, token/byte budgets, authorization or actual production migrations.

## Try a real local MCP tool

The runnable example uses the [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
v1.29.0 (not SDK v2), stdio transport and the synthetic issue-list fixture.
From the repository root:

```sh
python -m pip install 'mcp==1.29.0'
python -m examples.mcp_client
python -m examples.mcp_client --max-bytes 5
# second command exits 1; no raw content returned
```

The client actually initializes an MCP session, lists the tool and calls it.
The server advertises the schema derived from a compiled policy and returns
the compact projection in both text and structured content. The SDK validates
the successful output. On a contract or budget failure it returns an MCP
error with no raw payload or partial success. Keep your actual permission
checks and API retrieval upstream of this trusted server-side boundary.
This is a read-only local demo, not a general-purpose MCP proxy; it never
contacts an external API. The measured JSON count applies to one compact
projection, not the total MCP envelope or both copies in the tool result.

### LangChain MCP: separate model-visible text from the application artifact

The development branch includes an [actual local MCPAdapter example](examples/LANGCHAIN_MCP.md).
A FastMCP server returns the 23-event USGS fixture as the authorized
application artifact and emits only the typed projection as model-visible
text (1,989 literal JSON tokens versus 5,940 in the full serialization).
A one-token-too-small budget produces an explicit error with no raw
fallback. This measures the message boundary, not billing or wire size.
No model calls; optional beta SDKs are pinned in the tutorial.

### OpenAI Responses API: send only the contracted function output

The [offline Responses example](examples/OPENAI_RESPONSES.md) uses the real
OpenAI Python SDK with a mock HTTP transport to capture exactly what the
SDK would send. It preserves the function call ID and all 20 synthetic
issues, projects the literal JSON to 310 tokens, and aborts before the
SDK request on a 309-token budget or a missing required field. No model,
credentials, or live provider calls. The pinned checkout above includes the
example using the payload-only API.

## Contract format

- `object`: nonempty `fields` mapping; optionally list explicitly `optional`
  fields. Missing required fields fail. All other fields are omitted.
- `array`: one `items` contract applied to every element; no row is skipped
  or reordered. An empty array remains empty.
- `string`, `integer`, `number`, `boolean`, `null`: strict JSON scalar
  types, no coercion. Boolean is not a number. `nullable: true` explicitly
  permits null on a node. Measurements and projection preserve parsed JSON
  values, not the original number spelling or formatting; Python floats use
  binary floating-point. Use strings for exact decimal amounts if needed.
- Development: a string node can specify a nonempty unique `enum` list of
  strings; values outside it fail closed. Null is controlled independently
  by `nullable`. See [string enum schema import](examples/SCHEMA_IMPORT.md#string-enum-and-literal-consumer-development).
- `max_bytes` is a hard bound on compact JSON bytes (the CLI adds one newline).
  An optional named encoding enforces the literal JSON token count, not the
  provider's total request budget.

ToolSlice does not summarize or infer relevance, enforce authorization,
automatically detect secrets, or prove that selected fields are safe or
sufficient for every task. A selected string may contain private data; validate
the policy for your use case. No field values are included in size reports.
Use field-level authorization before projection. An omitted value is omitted
intentionally, not implicitly recoverable via ToolSlice.

## Why this exists

Verbose tool results are a documented concern in the MCP community:
[field projection proposal #1704](https://github.com/modelcontextprotocol/modelcontextprotocol/issues/1704).
Existing proxies and query languages offer projection. ToolSlice is a small
standalone application-boundary library: explicit typed field contracts,
row preservation, failure rather than raw fallback, and a hard byte budget.
It is an early prototype, not a new protocol standard or an MCP proxy.

## Roadmap

- Additional SDK versions and integrated agent-framework examples.
- More migration examples and upstream input compatibility checks.
- Additional openly licensed tool payloads and framework examples.
- Package release preparation.

```sh
python -m unittest discover -s tests -v
```

If `jsonschema` is installed, the suite also cross-checks generated output
against the independent Draft 2020-12 validator (101 shapes and 202 invalid
mutations); this is an optional test dependency, not a runtime requirement.

See [CONTRIBUTING.md](CONTRIBUTING.md) for reporting a minimal reproduction.
MIT licensed. AI-assisted development; review and validate before production use.
