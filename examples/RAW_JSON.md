# Contract a raw tool result safely

Python's ordinary JSON parser silently accepts duplicate object keys:

```python
import json
raw = '{"id": 7, "id": 8, "diagnostics": "not for the model"}'
assert json.loads(raw)["id"] == 8
```

By the time a typed projector sees that dictionary, the evidence of the
duplicate is gone. If an API or tool returns raw JSON text/bytes, project
before using a permissive parser.

```python
from toolslice import ContractError, compile_policy, project_json_payload

policy = compile_policy({
    "type": "object", "fields": {"id": {"type": "integer"}}
})

try:
    project_json_payload(raw, policy)
except ContractError:
    # Report a safe failure to the caller, not the original payload.
    pass

safe = project_json_payload(
    b'{"id":7,"diagnostics":"not for the model"}',
    policy, max_input_bytes=100_000, max_bytes=32,
)
assert safe == b'{"id":7}'
```

The API rejects duplicate keys even in omitted nested fields, invalid UTF-8,
non-finite values, and invalid types. The input cap counts actual UTF-8
bytes (default 10 MB), not tokens. Output byte and optional tokenizer
budgets remain independent. Input violations raise `ContractError`;
oversized selected output raises `BudgetExceeded`. No partial output or
raw fallback is returned. This API is useful for tool-result text and
already-read HTTP response bytes. Apply an upstream bounded read as well:
the function cannot prevent a caller from downloading a huge response
before handing it over.

If your SDK already parsed the response to a dictionary, original duplicate
keys cannot be detected retroactively. Use `project_payload` for that case,
and validate the raw transport earlier when possible. The contract is not
an authorization layer and cannot tell whether approved values themselves
are sensitive.

## Bound file reads in the CLI (development)

From a development checkout, lower the existing 10,000,000-byte cap for each
JSON document read by the CLI, including stdin, policy files, expected-call
scopes and MCP source maps:

```sh
python -m toolslice examples/issues.json examples/policy.json --max-input-bytes 100000 --max-bytes 2000
```

The limit is raw UTF-8 file bytes (including whitespace and newlines), not
compact JSON bytes or tokens. Set an integer from 1 to 10,000,000; the default
remains 10,000,000. It is a **per-document** limit, not the sum of all input
files and not a network-download cap. The loader reads at most the limit plus
one byte from each input; an oversized document exits 2 before projection,
without stdout or raw-input excerpts. Output limits are separate; an oversized
selected payload exits 1. The input flag is not applicable to the built-in
`--demo` fixture. It is also available in schema, comparison and scope modes.
