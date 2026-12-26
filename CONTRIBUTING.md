# Contributing to ToolSlice

## Report an issue

Choose a [regression report or use-case form](https://github.com/Akashsinghpanwar/toolslice/issues/new/choose).
Use a minimal synthetic JSON payload and policy, the Python and ToolSlice
version (or tested commit), the exact command, and the expected/resulting
behavior. Never include credentials, employer data, private traces, or
anything you cannot redistribute. If a required field gets lost, show the
smallest complete array or object that reproduces it.

## Development

```sh
git clone https://github.com/Akashsinghpanwar/toolslice.git
cd toolslice
python -m pip install -e .
python -m unittest discover -s tests -v
python -m toolslice examples/issues.json examples/policy.json --report
```

Optional integration checks:

```sh
python -m pip install 'mcp==1.29.0' 'tiktoken==0.14.0'
python -m unittest discover -s tests -v
```

The tokenizer may fetch its public vocabulary on first use, and MCP tests
spawn a local process with synthetic data. Neither needs paid API access.
Add regression tests for behavior changes, especially missing fields,
type mismatches, unsafe fallback, array preservation, and byte/token budget
boundaries. Keep the default runtime dependency-free. Contributions must be
original or redistributable under compatible terms; by contributing you agree
to the repository's MIT license.

## Small, useful first contributions

- Supply a synthetic reproduction involving nested arrays, nullable fields,
  numerical types or a budget boundary.
- Test a documented agent integration using a fresh environment and report
  the precise version and outcome, including failures.
- Contribute a compact, permission-safe policy for a public or synthetic API
  payload, with tests proving required fields and rows survive.
- Improve a misleading error or installation step, with a reproducible check.

For compatibility changes, compare both policies and include an actual
counterexample payload if you found one. For an integration, separate the
model-visible content from application artifacts; avoid claiming that
projection alone is an authorization or secret-detection mechanism. Use the
PR checklist to describe the exact validation, limitations, and any material
AI assistance. Please do not add real private tool traces, even in examples.
