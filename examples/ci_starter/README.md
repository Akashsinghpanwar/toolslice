# Add a tool-output contract gate to your own repo

ToolSlice v0.3.0 lets you test a proposed JSON projection before deploying
it to agents. A consumer with a closed schema may reject a newly added
optional field, while removing an old optional field may be safe in
one direction. Compatibility alone cannot establish that a particular
payload retains the values or fields needed by your application.

This copyable starter combines a conservative compatibility gate with an
independent expected projection and hard-byte-budget checks. It uses the
published v0.3.0 release, not moving main. The older [v0.2.0 starter](https://github.com/Akashsinghpanwar/toolslice/tree/v0.2.0/examples/ci_starter) is still available. No model, API key or external
tool calls.

## Run locally

Download or copy this starter directory to your
own project, and run the commands from the copied directory:

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/toolslice/releases/download/v0.3.0/toolslice-0.3.0-py3-none-any.whl#sha256=870f465f47e907097a715fd54aae01c19b27c6e8f98d7b42f6735eda48821339'
toolslice --compare old-policy.json candidate-policy.json
# Exit 0: existing consumer accepts every proposed output shape.
toolslice --compare old-policy.json bad-policy.json
# Exit 1: adding a diagnostic field can break the existing closed consumer.
python verify_projection.py
# PASS: all three rows, exact selected fields, hard-byte gate, failure cases.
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

## Put it in CI

1. Copy the five JSON files and `verify_projection.py` into
   `tool-contract/` in your repository.
2. Copy [workflow.yml](workflow.yml) to
   `.github/workflows/tool-contract.yml`.
3. Replace the synthetic source with authorized, non-sensitive representative
   test fixtures. Keep the approved consumer policy and independent expected
   values under review. Apply the proposed projection and check the old
   consumer's compatibility **before deployment**.
4. Commit. The workflow fails if the proposed output shape breaks the
   previous closed consumer or a fixture fails exact value, type, order or
   budget checks.

ToolSlice is not an authorization or automatic secret-removal layer. Do not
commit real sensitive data to public repos. Compatibility means strict
projected output-shape inclusion, not semantic equivalence, upstream input
compatibility, model accuracy, or provider token/billing usage.
