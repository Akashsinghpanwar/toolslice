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
  supported type and null expresses nullable values. A two-branch `anyOf`
  with exactly one plain `{"type": "null"}` branch and one supported
  non-null branch is also accepted (including a local $ref).
- Nonempty, unique string enums and string constants (imported as singleton
  enums). Nullable string enums must explicitly include null in the schema
  enum, or use the supported nullable anyOf. No numeric or mixed-type enums.
- String title/description annotations may be dropped because they do not
  constrain validation.
- Root-level `$defs` and direct, acyclic `#/$defs/Name` references with simple
  ASCII definition names. All definitions must be used. No external URLs,
  anchors, nested definitions, constraint-bearing reference/anyOf siblings or
  recursive schemas. Expansion is bounded to 4,096 visits and depth 40.

All other keywords or constructs are **rejected**, including open objects,
other references, arbitrary unions, unsupported enum/const domains, string formats and patterns,
numeric ranges, array lengths and conditional constraints. The compiler
does not silently remove a constraint it cannot enforce. JSON Schema's
mathematical integer definition can accept values such as 4.0; ToolSlice
still requires a Python integer. This is output-shape import, not an
upstream-input schema converter. Do not import a broader raw tool schema
and assume the model-visible fields are safe, minimal or task-sufficient.
Authorize upstream data, approve the exact consumer schema and review
selected fields before projection. Never substitute a different output
shape for an advertised incompatible MCP tool result.

## Real nested Pydantic consumer

Pydantic 2.13.4 emits a closed object schema with a shared `Issue` definition
for nested issue rows. The runnable example imports that actual schema and
passes the **exact projected JSON bytes** into the original strict consumer
model. The synthetic fixture retains all 20 rows and the original field
values in 1,091 bytes; wrong types and a 1,090-byte cap fail explicitly.

From a development checkout:

```sh
python -m pip install pydantic==2.13.4 .
python -m examples.pydantic_consumer
```

See [the source](pydantic_consumer.py). The model must have reviewed,
closed, supported output types; arbitrary Pydantic schemas (e.g. constrained
strings, defaults, general unions, recursive models) are not
supported by this importer, except for the exact two-branch nullable union
described above. (Defaults remain unsupported.) Pydantic remains optional.

The example also validates a second consumer with required-but-nullable
nested owners and nullable array items, using actual Pydantic-generated
`anyOf` schemas. All 20 rows are retained, including ten explicit null
owners. Missing owners, wrong owner types, wrong label types and a budget
one byte below the exact output refuse. Required-but-nullable is not the
same as optional: a missing required field is never replaced with null.

For a provenance-sensitive consumer, keep source IDs explicitly. A
[combined replay with released AsOf Guard and ToolSlice v0.2.0](https://github.com/Akashsinghpanwar/asof-guard/blob/c5b49938386147b385216e964b06f05c1f64de62/examples/cross_project/README.md)
shows why a correct value alone is insufficient. That separate example uses
the released projection API, not the unreleased schema importer.


## String enum and literal consumer (development)

A string field like a ticket status must often be limited to known states.
The native policy can now express that exact domain:

```python
from toolslice import compile_policy, compare_policies

old = {"type": "string", "enum": ["open", "closed"]}
contract = compile_policy(old)
assert contract.payload("open") == b'"open"'
assert not compare_policies(old, {"type": "string"})["old_accepts_new_outputs"]
assert compare_policies(old, {"type": "string", "enum": ["open"]})["old_accepts_new_outputs"]
```

The enum list is snapshotted into an immutable compiled contract.
Membership is case-sensitive and checked before returning any payload.
Set `nullable: true` separately to permit null; the native enum list itself
contains only strings. In derived JSON Schema, null appears in the enum
as well as the type union. Unsupported constraints and ambiguous nullable
enum forms fail closed. `compare_policies` checks domain inclusion in both
directions and emits `ENUM_NOT_ACCEPTED` without printing allowed values.

The actual Pydantic consumer example includes a string Enum, a required
nullable Enum and a string Literal. It validates precisely the emitted
JSON bytes. All 20 fixture rows pass in 1,423 compact JSON bytes; a new state, wrong previous state,
wrong literal or too-small budget fails the entire projection.

```sh
python -m pip install pydantic==2.13.4 .
python -m examples.pydantic_consumer
python -m unittest discover -s tests -p test_string_enum.py -v
```

String enums are not semantic relevance or authorization checks. A valid
state does not imply that a record is authorized or that the source value
is factually correct.
