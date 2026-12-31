# Release checklist

Release tags are immutable. GitHub v0.4.0 is published at reviewed commit
`4839d22aac9a822d1fa5eb790a9171ed053dab49`. Its wheel, source package and
checksums were downloaded and verified after publication. Main identifies
itself as the next development version. No PyPI upload. Never move an
existing release tag.

## Local preflight (no upload)

Use a clean checkout and a fresh Python virtual environment. From the root:

```sh
python -m pip install build twine
python -m unittest discover -s tests -v
python -m build
python -m twine check --strict dist/*
python tests/verify_distribution.py dist/*.whl dist/*.tar.gz
```

Check the GitHub CI matrix, including the optional tokenizer, MCP 1.x example,
LangChain MCP 2.x adapter and playground jobs. The optional adapter versions
are deliberately tested in separate environments. Review the changelog,
new dependencies, public examples, licensing, and the difference between
projected literal JSON token counts and actual API usage.

Install the wheel in a **different** clean environment and run from outside
the checkout (replace the absolute paths with those of your build):

```sh
python -m pip install --no-deps /absolute/path/to/dist/toolslice-0.3.0-py3-none-any.whl
toolslice --help
python -c 'import toolslice; from importlib.metadata import version; assert toolslice.__version__ == version("toolslice")'
toolslice /absolute/path/to/examples/issues.json /absolute/path/to/examples/policy.json --report
```

With the optional tokenizer installed, independently repeat the USGS example
and verify that the exact budget succeeds and one token less refuses output.
The content gate compares the wheel runtime and sdist tutorials, fixtures,
code and tests byte-for-byte against tracked checkout files, refuses unexpected
files, and checks the optional tokenizer metadata. CI replays the full standard
test suite from the extracted sdist. This is a local preflight, not a guarantee
of signed or reproducible builds; build only from a clean, reviewed checkout.

## Publishing (maintainer approval required)

- Select a release version, update the package metadata and `__version__`
  together, update the changelog, and rerun the checks on that exact commit.
- Confirm that the intended distribution name and account are available and
  that the correct maintainer controls them. A missing public package listing
  does not reserve a name or guarantee that it is available.
- If publishing to PyPI, prefer its GitHub Actions Trusted Publishing flow and
  a scoped protected release environment, rather than committing API tokens.
  Consult [PyPI's official Trusted Publishing documentation](https://docs.pypi.org/trusted-publishers/).
- After maintainer approval, publish from the verified commit and confirm
  package metadata, hashes and a fresh installation from the published index
  before announcing it.
- Do not claim a published package, stable API or production support until
  verified. If installation/documentation changes, preserve exact tagged
  instructions for existing users.

This checklist itself does not create a PyPI project, upload artifacts, enable
a publishing workflow, or publish a new GitHub release.
