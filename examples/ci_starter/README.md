# Add a tool-output contract gate to your own repo

ToolSlice v0.3.0 lets you test a proposed JSON projection before deploying
it to agents. A consumer with a closed schema may reject a newly added
optional field, while removing an old optional field may be safe in
one direction. Compatibility alone cannot establish that a particular
payload retains the values or fields needed by your application.

This copyable starter combines a conservative compatibility gate with an
independent expected projection, parallel-call coverage and hard-byte-budget checks. It uses the
published v0.3.0 release, not moving main. The older [v0.2.0 starter](https://github.com/Akashsinghpanwar/toolslice/tree/v0.2.0/examples/ci_starter) is still available. No model, API key or external
tool calls.

## Get the starter files

The parallel-call starter files were added **after** the v0.3.0 tag. The
released wheel supports all four adapters, but the v0.3.0 source archive
contains the earlier v0.2.0-era compatibility starter and not
`verify_batch.py`.

No Git client? [Download the tested starter source ZIP](https://github.com/Akashsinghpanwar/toolslice/archive/f4f9fa09c81ad532b472037d2adbb9e2d1d67390.zip)
from its pinned commit, extract it, and open
`toolslice-f4f9fa09c81ad532b472037d2adbb9e2d1d67390/examples/ci_starter/`.
Copy the files below into an empty directory. Install the released v0.3.0
wheel using the command in the next section, **not** the development
package in the ZIP.

| Files | Purpose |
| --- | --- |
| `old-policy.json`, `candidate-policy.json`, `bad-policy.json` | Compare independently approved output contracts |
| `payload.json`, `expected.json` | Representative source and independent expected output |
| `verify_projection.py`, `verify_batch.py` | Exact bytes, coverage and refusal checks |
| `workflow.yml` | Optional GitHub Actions configuration |

[Browse the same pinned directory](https://github.com/Akashsinghpanwar/toolslice/tree/f4f9fa09c81ad532b472037d2adbb9e2d1d67390/examples/ci_starter)
if you prefer individual files. The snapshot was verified with the
released wheel, without a Git checkout.

## Run locally

In a fresh Python environment, run the commands from the copied directory:

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/toolslice/releases/download/v0.3.0/toolslice-0.3.0-py3-none-any.whl#sha256=870f465f47e907097a715fd54aae01c19b27c6e8f98d7b42f6735eda48821339'
toolslice --compare old-policy.json candidate-policy.json
# Exit 0: existing consumer accepts every proposed output shape.
toolslice --compare old-policy.json bad-policy.json
# Exit 1: adding a diagnostic field can break the existing closed consumer.
python verify_projection.py
# PASS: all three rows, exact selected fields, hard-byte gate, failure cases.
python verify_batch.py
# PASS: exact wire bytes and complete originating calls across four formats.
```

The candidate removes an old optional note field; this lets the existing
consumer accept the proposed shape. The reverse direction is intentionally
not guaranteed. The bad policy introduces an optional diagnostic field;
even an optional extra field can appear in a closed object's output.

The synthetic example retains all three rows, including a non-ASCII status.
The independent expected JSON is used to check the exact compact bytes, not
merely the number of rows. The test refuses a missing field in the last row,
an output budget one byte below the measured result, and duplicate keys
inside an omitted field. The fixed maximum is independent of the candidate.
A changed fixture or required field must be a conscious test update.

## Cover a complete parallel tool turn

The second script, [verify_batch.py](verify_batch.py), uses an independent
list of two originating calls and two completed results that arrive in
reverse order. It tests the same three issue rows and a service-status
result across four literal JSON formats:

| Adapter | Compact bytes | Complete calls / issue rows |
| --- | ---: | ---: |
| Generic JSON | 237 | 2 / 3 |
| OpenAI Responses | 280 | 2 / 3 |
| Bedrock Converse | 276 | 2 / 3 |
| Anthropic Messages | 298 | 2 / 3 |

The expected payload is built independently from the approved fixture and
wire shape. Every format must fit a fixed 512-byte application cap, accept
the exact payload size, and refuse one byte less. Each also refuses missing,
extra, duplicate or tool-name-mismatched results, and duplicate raw JSON
keys hidden inside omitted fields. The script tests literal serialized
payloads, not provider calls, total context tokens, or billing. Use your
provider's corresponding adapter; do not send the generic envelope directly
to a provider requiring a different message format.

Keep the expected call list from the original authorized assistant turn;
never rebuild it from completed results. In production, no partial batch
or raw fallback should be submitted when validation fails.

## Put it in CI

1. Copy the five JSON files and both verification scripts into
   `tool-contract/` in your repository.
2. Copy [workflow.yml](workflow.yml) to
   `.github/workflows/tool-contract.yml`.
3. Replace the synthetic source with authorized, non-sensitive representative
   test fixtures. Keep the approved consumer policy and independent expected
   values under review. Update the originating call fixture, expected wire shape, and fixed cap for your application. Apply the proposed projection and check the old
   consumer's compatibility **before deployment**.
4. Commit. The workflow fails if the proposed output shape breaks the
   previous closed consumer or a fixture fails exact value, type, order or
   budget checks, or an incomplete batch is accepted.

ToolSlice is not an authorization or automatic secret-removal layer. Do not
commit real sensitive data to public repos. Compatibility means strict
projected output-shape inclusion, not semantic equivalence, upstream input
compatibility, model accuracy, or provider token/billing usage.
