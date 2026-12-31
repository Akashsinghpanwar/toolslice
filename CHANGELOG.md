# Changelog

## 0.5.0.dev0 (unreleased)

- Add scope-bound Chat Completions tool-role message projection, including direct and MCP batch SDK/CLI paths, complete single-choice origin extraction, exact literal budgets and actual offline SDK transport tests.

- Allow a stricter per-document CLI input byte cap across JSON file, stdin, policy, and complete-call scope inputs; oversized reads refuse before projection without raw output.

- Add verified uv installation with explicit SHA-256 enforcement and document the wrong-hash counterexample for uvx.

- Document a tested project-local install command for ToolSlice in Codex and Claude Code, pinning the skills CLI and skill commit with telemetry disabled.

- Portable ToolSlice Agent Skill guides local typed projection and complete provider turn checks with the released v0.4.0 wheel and explicit byte budgets.

- Copyable CI starter upgrades to the checksum-pinned released v0.4.0 wheel and checks mixed MCP representations, exact provider payloads, redacted budget headroom and whole-batch refusal across all four formats.

- Suppress underlying validation/serialization and optional-tokenizer exception causes in ordinary tracebacks; a tokenizer regression demonstrates that a rejected result cannot leak unselected source text through chained errors.


## 0.4.0 (early alpha, 2026-12-31)

- Machine-readable size reports on stderr use UTF-8 like projected stdout, independent of host encodings. Windows installed-CLI smoke tests exercise Unicode paths, byte-faithful projections, batch reports and refusals.

- CLI batch reports expose only exact output envelope bytes, optional literal token counts and budget headroom on stderr; all four adapters (including scoped MCP inputs) preserve fail-closed stdout.

- Copyable snapshot-pagination example refuses missing, inconsistent and oversized page sequences before an atomic model-facing projection.

- Release artifact content gate checks tracked fixture and runtime bytes, rejects unexpected files or mandatory dependency drift, and runs the standard test suite from the extracted sdist.

- Playground links restore fixture, budget unit and exact limit, with responsive layout and actual Chromium checks for complete and refused outputs.

- Archived MCP batch results can be replayed through the CLI with independently captured call scope, a trusted per-tool source map and exact four-format continuation budgets; incomplete results fail without output.

- Real MCP 2.4.1 modern protocol stdio fixture, exact four-provider continuation tests, and fail-closed actual input-required or execution-error results without raw fallback.

- Complete multi-call MCP client projection across generic JSON, Responses, Claude Messages and Bedrock: independent originating scope, trusted per-tool sources, aggregate input and output budgets, real stdio integration tests.

- Client-side MCP JSON projection for existing servers: explicit structured/text representation, refuse errors/task handles/mixed text, exact budgets, CLI and real local stdio example.

- Opt-in native Claude and supported Bedrock error blocks for explicitly failed calls with complete independent scope; fixed output text, no raw/error fallback, aggregate budgets and CLI support.

- Independent client-call scope extraction from completed Responses, Claude Messages and Bedrock Converse turns via SDK and CLI; unsupported or ambiguous tool blocks refuse the entire scope.

- Copyable CI starter verifies complete originating calls and exact independent wire bytes for generic JSON, Responses, Bedrock and Anthropic adapters using the released v0.3.0 wheel.

- Published v0.3.0 checksum-pinned no-Git quickstart, CI starter and independently verified origin-call scope example.

## 0.3.0 (early alpha, 2026-12-29)

- Optional originating-call scope for generic, Responses and Bedrock batch adapters, sharing strict Claude ID/name coverage preflight; offline SDK demos refuse missing/mismatched results before client construction.

- Claude Messages parallel client-tool adapter checks complete expected call identity and aggregate message budget, with actual offline Anthropic SDK serialization tests.

- Strict string enums and supported string enum/const JSON Schema import, immutable domain enforcement, bidirectional compatibility and actual Pydantic enum/literal consumer tests.

- Bedrock Converse multi-tool JSON message adapter with aggregate budgets, validated tool-use IDs and offline Botocore serialized-request tests.

- Pydantic AI local FunctionModel integration: exact tool-return text, call identity, row fidelity and refusal before continuation.

- Import exact nullable two-branch anyOf schemas, including Pydantic nested nullable references, without weakening other constraints.

- Import the supported closed JSON Schema output subset as a trusted projection policy; reject unsupported validation keywords.

- Copyable v0.2.0 starter for closed-consumer compatibility and exact projection tests in CI.

## 0.2.0 (early alpha, 2026-12-28)

- Reproducible comparison against actual mcp-compressor Shrinkfit previews, including field fidelity and full recovery.

- Installed CLI `--demo` runs a bundled offline synthetic projection with real byte and optional token budgets.

- Raw UTF-8 JSON support for both batch shapes, strict duplicate-key rejection, and aggregate incoming-byte cap across raw results.

- Responses API multi-call input-array budgets with exact string serialization and an offline real-SDK continuation test.

- All-or-nothing multi-tool JSON envelope projection with one aggregate byte/token budget.

- Raw JSON payload API and shared CLI decoder reject nested duplicate keys,
  invalid UTF-8 and oversized source text before projection.

- Payload-only API and report-free CLI avoid full-source serialization and tokenization while retaining validation and exact output budgets.

- Offline OpenAI Responses SDK example verifies the actual serialized function output and fail-closed request boundary.

- Separate development version and package metadata checks for future releases.

- Actual LangChain MCPAdapter demo separates projected text from authorized full application artifact.

- Offline interactive playground using actual projections and token measurements.

- Bidirectional closed output-contract compatibility report and CI CLI.

- USGS public-domain historical catalog subset with reproducible byte and two-tokenizer measurements.

## 0.1.0 (initial alpha)

- Typed fail-closed JSON field projection with explicit optional and nullable
  fields, complete arrays, strict scalar types, and hard byte budgets.
- Immutable reusable compiled policies and derived closed JSON Schema.
- Optional real tiktoken counts and hard literal JSON token budgets.
- Synthetic issue-list example (33,522 to 1,091 compact UTF-8 bytes;
  4,949 to 310 tokens using tiktoken 0.14.0, o200k_base).
- Read-only local MCP v1.29.0 stdio example and actual client/server tests.
- Dependency-free core, MIT license, Python 3.10–3.13 CI.

Not an authorization layer, secret detector, semantic summarizer, usage
or billing estimator, or a production-ready proxy. Payload relevance and
permissions remain the application's responsibility.
