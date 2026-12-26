# Contributing to ToolSlice

## Report an issue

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
