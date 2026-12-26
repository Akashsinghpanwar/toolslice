# Shrink an AI tool's JSON without dropping records

A large tool response can crowd the context of an AI agent. Cutting off the
last N characters or first N rows is risky: the discarded records might
contain the answer. For a known task, field projection is another option.
Decide which fields the consumer needs, preserve the entire collection,
and refuse incomplete output when its contract or budget fails.

Here is a reproducible example using ToolSlice, a small open-source Python
library for this approach.

## 1. Start with a real frozen response

The included historical USGS earthquake catalog fixture has 23 retained
events. The original API query returned 25, but two identified other source
contributors and were excluded **before** measurement so this example uses
USGS-produced public-domain records only. The full provenance and limitations
are in [the fixture notes](README.md). This is not a live hazard feed.

For a read-only catalog-summary tool, choose the event ID, time, location,
magnitude and type, status, last update, coordinates and query metadata.
A different task may require additional scientific fields, so do not use this
policy for risk assessment or seismological analysis.

From a clean Python 3.12 environment, run:

```sh
git clone https://github.com/Akashsinghpanwar/toolslice.git
cd toolslice
git checkout --detach 7c7194ab138ad5b906b543efbf1bae92b1f87a5c
python -m pip install tiktoken==0.14.0 .
toolslice examples/usgs/source.json examples/usgs/policy.json --encoding o200k_base --report > projected.json
```

The [policy](policy.json) is developer-authored. Its nested arrays and objects
select named fields with types instead of heuristically summarizing content.
Every input event is retained. The measurement in this example is:

| Serialized JSON | Original fixture | Projected |
| --- | ---: | ---: |
| UTF-8 bytes | 16,471 | 5,998 |
| Literal JSON tokens (o200k_base) | 5,940 | 1,989 |
| Events | 23 | 23 |

That is 66.52% fewer literal JSON tokens for this particular consumer.
It does not measure model accuracy or API billing, message framing, other
prompt context, or model output. The tokenizer counts JSON locally; its first
use may download a public vocabulary.

## 2. Prove nothing required disappeared

The number of tokens is not the acceptance test. Load the actual projected
output and check event identity, order, and selected values:

```python
import json
from pathlib import Path

raw = json.loads(Path("examples/usgs/source.json").read_text())
small = json.loads(Path("projected.json").read_text())
assert len(raw["features"]) == len(small["features"]) == 23
for original, selected in zip(raw["features"], small["features"]):
    assert original["id"] == selected["id"]
    for key, value in selected["properties"].items():
        assert original["properties"][key] == value
    assert original["geometry"]["coordinates"] == selected["geometry"]["coordinates"]
```

Proving the selected values survive still does not prove that the selected
fields are sufficient for every task. Test the actual agent separately.

## 3. Test the budget and a broken upstream field

With the same fixture and tokenizer, 1,989 is the exact token budget.

```sh
toolslice examples/usgs/source.json examples/usgs/policy.json --encoding o200k_base --max-tokens 1989 > exact.json
toolslice examples/usgs/source.json examples/usgs/policy.json --encoding o200k_base --max-tokens 1988 > refused.json
# The second command exits 1; refused.json is empty.
```

If a required field disappears, returning incomplete output can be worse
than a clear tool error. Reproduce that case without altering the fixture:

```python
import copy
import json
from pathlib import Path
from toolslice import ContractError, project

data = json.loads(Path("examples/usgs/source.json").read_text())
policy = json.loads(Path("examples/usgs/policy.json").read_text())
broken = copy.deepcopy(data)
del broken["features"][0]["properties"]["mag"]
try:
    project(broken, policy)
except ContractError:
    print("Required field missing: projection refused")
else:
    raise AssertionError("Expected the entire projection to fail")
```

The application must handle this failure; do not catch it and return the
unprojected data to the model.

## 4. Treat the output as a versioned consumer contract

Generate a closed output schema with `toolslice --schema examples/usgs/policy.json`.
If you change the policy, use `toolslice --compare old.json new.json` before
deployment. The check is about possible output shapes for a closed consumer,
not whether every task will still work. Even adding an optional field can
break a consumer that rejects unknown properties.

For agent frameworks, keep original data in the authorized application
where appropriate and give the model only the projected content. The
[real LangChain MCPAdapter example](../LANGCHAIN_MCP.md) demonstrates that
separation. Do not assume other clients treat structured artifacts the same
way; logs, tracing, checkpointing, and downstream integrations must be
configured independently. ToolSlice is not an authorization or privacy layer.

The useful rule is: define what the consumer must see, test that every
required field survives, measure the actual serialized size, and fail closed
when the contract cannot be met.

*Source: U.S. Geological Survey; no endorsement implied. AI assistance was
used in the preparation of the tutorial and example; the measurements are
reproducible with the pinned fixture and local tokenizer.*
