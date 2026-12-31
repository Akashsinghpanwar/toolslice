---
name: toolslice
description: Reduce model-facing JSON from authorized API or MCP tool results using an explicit typed field contract, preserving all rows and complete parallel tool calls. Use when tool payloads are verbose or exceed a model budget, not for arbitrary prose compression or automatic secret removal.
---

# Reduce AI tool payloads safely

ToolSlice makes an application's approved JSON field selection deterministic.
Start with a local representative capture and a known consumer contract.
Never optimize away records or fields just because they look redundant.

## Try the released version

When installation is authorized, use a fresh Python 3.10+ virtual environment
and the published v0.4.0 early alpha. This does not require a model or API key.

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/toolslice/releases/download/v0.4.0/toolslice-0.4.0-py3-none-any.whl#sha256=23e94f1a89a48b5a8215bc1e709acb2e0df82cbb0562b25e012527b407c86227'
toolslice --demo
toolslice --demo --max-bytes 1090
```

The demo retains 20/20 synthetic rows and emits 1,091 compact UTF-8 bytes.
The second command is expected to refuse (exit 1).
[Browser demo](https://akashsinghpanwar.github.io/toolslice/) needs no install.

## Project an existing tool result

1. Identify the actual model-facing boundary and the authorized application's
   required fields and types; preserve the original consumer's expected output
   shape. If the consumer needs a field not yet known, ask before changing the
   contract. Do not change authorization, API permissions or tool routing.
   Use a local captured fixture, not live tools or provider calls unless
   separately authorized. Apply upstream transport and memory limits.

2. Write a trusted contract independent of the source payload. The default
   is required fields; an omitted field is not forwarded. Every element of
   an array remains in its original order. Example `policy.json`:

   ```json
   {"type":"object","fields":{"issues":{"type":"array","items":{"type":"object","fields":{
     "id":{"type":"integer"},"status":{"type":"string"}
   }}}}}
   ```

   Synthetic `source.json`:

   ```json
   {"issues":[{"id":42,"status":"open","debug":"not needed"},{"id":17,"status":"closed","debug":"not needed"}]}
   ```

   Test with a fixed output byte budget (100 for this toy example, not a
   general recommended limit). Keep the authorized result and size report
   local; stdout includes selected values.

   ```sh
   toolslice source.json policy.json --max-bytes 100 --report > projected.json 2> sizes.json
   ```

   Expect `{"issues":[{"id":42,"status":"open"},{"id":17,"status":"closed"}]}`.
   For transport JSON, preserve the original bytes until strict parsing.
   When using Python directly use `project_json_payload` for raw inputs,
   `project_payload` for already decoded objects. Original duplicate keys
   lost by a permissive parser cannot be recovered.

3. Check the exact projected values, types, row count and order against an
   independently reviewed expected fixture. Test a too-small limit and a
   missing required field. For existing closed consumers compare approved
   and candidate policies before deployment:

   ```sh
   toolslice --compare old-policy.json policy.json
   toolslice --schema policy.json
   ```

   Compatibility is output-shape inclusion, not semantic equivalence. Do
   not silently change a server's advertised output schema. The
   [copyable CI starter](https://github.com/Akashsinghpanwar/toolslice/tree/main/examples/ci_starter)
   shows exact wire and refusal checks.

## Complete parallel calls and MCP inputs

For tool batches, keep the exact IDs and names of original authorized calls
recorded before execution, not inferred from finished results. For a provider
assistant turn, the CLI can extract the scope:

```sh
toolslice original-turn.json --scope-from responses > scope.json
```

Choose responses, anthropic or bedrock to match the actual provider.
Keep an independently trusted registry of policies by tool name and a
scope file, then project the captured results atomically:

```sh
toolslice calls.json registry.json --batch-format responses --expected-calls scope.json --max-bytes 2000 --report > projected.json 2> sizes.json
```

The byte budget above is illustrative; choose the application's actual cap
and provider framing. For existing MCP servers, use `--mcp-batch-sources`
with a trusted per-tool source map (explicit structured or text), and
captured `result` envelopes rather than generic `source` objects.
See the [MCP integration guide](https://github.com/Akashsinghpanwar/toolslice/blob/v0.4.0/examples/MCP_CLIENT.md)
and [batch capture format](https://github.com/Akashsinghpanwar/toolslice/blob/v0.4.0/examples/BATCH.md)
for exact schema details. No raw fallback, incomplete continuation or
silent representation switching on failures.

## Report the result

- Exit 0: projected payload exists. Count actual UTF-8 compact bytes,
  excluding the CLI's terminating newline; use the report and exact
  expected fixture. Single-source reports compare original and projected
  compact JSON; batch reports measure the complete output envelope.
- Exit 1: budget or compatibility failed. Do not substitute a raw or partial
  payload. Explicitly review field requirements or budget with the user.
- Exit 2: invalid contract, scope, JSON or flags. Stop before forwarding.
  Report the failure category, not diagnostics, raw payload or tracebacks.
- For optional token budgets choose an authorized local tokenizer and
  explicit encoding; these are literal JSON token counts, not provider
  billing, full conversation usage or model quality.
- Do not claim automatic redaction or security approval. Data access must
  already be authorized; even selected values can contain sensitive data.
  Keep raw data, exception internals and selected values out of public logs.

See the [released reference](https://github.com/Akashsinghpanwar/toolslice/blob/v0.4.0/GUIDE.md)
for policy and SDK details. Never upload example user data or modify production
integrations without the user's authorization.
