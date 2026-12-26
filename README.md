# ToolSlice ⚡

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

These are compact UTF-8 JSON bytes measured on the included synthetic example,
not measured API tokens, billing savings, or an accuracy benchmark. Real
savings depend on the payload, model, and application.

## Try it in 30 seconds

Clone this repository, then run with Python 3.10+:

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

- SDK adapters for supported agent frameworks.
- Contract diff and regression checking before changing a policy.
- Realistic openly licensed payloads and additional tokenizer comparisons.
- Tiny browser demo and package release.

```sh
python -m unittest discover -s tests -v
```

If `jsonschema` is installed, the suite also cross-checks generated output
against the independent Draft 2020-12 validator (101 shapes and 202 invalid
mutations); this is an optional test dependency, not a runtime requirement.

MIT licensed. AI-assisted development; review and validate before production use.
