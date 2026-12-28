# Typed field contracts versus recoverable MCP previews

Two useful approaches to large tool responses solve different problems.
[Atlassian Labs mcp-compressor](https://github.com/atlassian-labs/mcp-compressor)
offers [recoverable response shrinking](https://atlassian-labs.github.io/mcp-compressor/usage/shrinkfit/):
a preview may shorten fields or omit items, with a recovery route when
more information is needed. ToolSlice instead requires an application-owned
field contract and refuses an incomplete or oversized projected result.
Neither approach is universally better.

We compared these approaches using the **actual** mcp-compressor 0.40.5 SDK,
not a hand-written truncation baseline ([upstream release source](https://github.com/atlassian-labs/mcp-compressor/tree/6b12505e23bbbe3b52bb6fa4a9bd3d5630895093)). A read-only local MCP server returns
the same synthetic 20-issue fixture as ToolSlice's CLI. The consumer needs
the exact ID, title and state of every issue in source order plus pagination.
The measured surface is the returned text, not the MCP envelope, tool
definitions, model accuracy or API billing.

## Results on the frozen fixture

| Method / character cap | Literal JSON tokens | Object rows | Unique expected IDs | Rows with all 3 exact fields |
| --- | ---: | ---: | ---: | ---: |
| Original compact JSON | 4,949 | 20 | 20 | 20 |
| ToolSlice, 310-token hard cap | 310 | 20 | 20 | 20 |
| Shrinkfit 1,024 chars | 235 | 1 | 1 | 1 |
| Shrinkfit 1,091 chars | 261 | 1 | 1 | 1 |
| Shrinkfit 1,200 chars | 264 | 20 | 0 | 0 |
| Shrinkfit 1,300 chars | Refused | — | — | — |
| Shrinkfit 1,400 chars | 344 | 20 | 20 | 0 |
| Shrinkfit 1,600 chars | 344 | 20 | 20 | 0 |
| Shrinkfit 2,000 chars | 424 | 20 | 20 | 20 |
| Shrinkfit 4,000 chars | 823 | 20 | 20 | 20 |
| Shrinkfit 8,000 chars | 1,951 | 20 | 20 | 20 |

Counts include the preview's recovery metadata, using local tiktoken
0.14.0 `o200k_base`. Shrinkfit is character-bounded, not token-bounded.
These are sampled presets, not a proof of the minimum possible character
or token budget. On the tested 1,200-character setting, counting rows
alone would miss that IDs and states were omitted. The 1,300-character
setting returned a specific refusal to fit the preview plus recovery
instructions. At 2,000 characters the preview fulfilled the required
fields, order and pagination, with 424 literal tokens versus 310 for
the projection. There is no claim this holds on other data.

Every successful shortened preview recovered the original 4,949-token
payload with `full=True` in the same session; our local backend counter
confirmed one backend call including recovery. The additional model-visible
recovery text would itself contain 4,949 literal tokens if sent to the model;
request framing and retrieval tool costs are excluded. Real cache misses
may re-execute an upstream call, so follow the upstream recovery guidance.

ToolSlice refused a 309-token cap and a missing state on the final row,
with no partial result or raw fallback. Its contract requires known fields
up front; if a later task needs omitted fields, the application must
explicitly retrieve and authorize them. It is not a general recoverable
preview or tool-description compressor.

## Reproduce (optional dependencies)

From this repository in a fresh Python 3.12 environment:

```sh
python -m pip install mcp-compressor==0.40.5 mcp==1.29.0 tiktoken==0.14.0 .
python -m examples.compare_shrinkfit > comparison.json
python -m unittest discover -s tests -p test_shrinkfit_comparison.py -v
```

The [script](compare_shrinkfit.py) invokes the real compressor's SDK against
an isolated local stdio server. The [recorded JSON](shrinkfit-comparison.json)
contains the complete measured sweep, not just selected examples. No model,
remote backend or paid calls. First tokenizer use may fetch the public
vocabulary. We intentionally used text-only MCP output: Shrinkfit leaves
structured content intact and its character cap does not apply to the
whole result envelope. Unrelated compressor features, latency, security
and general semantic usefulness were not evaluated.

Use a recoverable preview for exploratory tasks when omitted information
may be needed later. Use a typed projection when exact fields and complete
row coverage are a known requirement. Both can be useful at different
application boundaries.
