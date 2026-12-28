# Use an existing closed output schema as the ToolSlice policy

Many tool consumers already have an explicitly reviewed JSON Schema. The
development version of ToolSlice can import the supported closed subset
rather than requiring a second hand-written field contract.

For the supplied fixture, derive the output schema, import it and verify
the resulting policy is equivalent in both output-shape directions:

```sh
python -m toolslice --schema examples/policy.json > output-schema.json
python -m toolslice --policy-from-schema output-schema.json > imported-policy.json
python -m toolslice --compare examples/policy.json imported-policy.json
python -m toolslice examples/issues.json imported-policy.json --max-bytes 1091
```

The exact compact projection remains 1,091 bytes with all 20 issue rows.
The optional tokenizer still measures 310 literal o200k_base tokens, not
provider billing. Imported policies work with the same compiled policy,
raw JSON, batch and budget APIs.

Python:

```python
from toolslice import policy_from_schema, compile_policy

policy = policy_from_schema(trusted_consumer_output_schema)
contract = compile_policy(policy)
payload = contract.payload(already_authorized_raw_result, max_bytes=4096)
```

## Supported subset, not a general JSON Schema compiler

- Draft 2020-12 or no dialect declaration. Closed objects must have explicit
  nonempty `properties` and `additionalProperties: false`. The required
  list is optional; omitted means no required properties.
- Homogeneous arrays with a single supported `items` schema.
- Strict string, integer, number, boolean and null types. A union of one
  supported type and null expresses nullable values.
- String title/description annotations may be dropped because they do not
  constrain validation.

All other keywords or constructs are **rejected**, including open objects,
references, arbitrary unions, enum/const, string formats and patterns,
numeric ranges, array lengths and conditional constraints. The compiler
does not silently remove a constraint it cannot enforce. JSON Schema's
mathematical integer definition can accept values such as 4.0; ToolSlice
still requires a Python integer. This is output-shape import, not an
upstream-input schema converter. Do not import a broader raw tool schema
and assume the model-visible fields are safe, minimal or task-sufficient.
Authorize upstream data, approve the exact consumer schema and review
selected fields before projection. Never substitute a different output
shape for an advertised incompatible MCP tool result.
