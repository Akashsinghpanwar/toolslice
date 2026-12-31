# Shrink a real GitHub release-list tool response

Imagine an AI coding assistant needs the release tag, release state, and
available binary assets. The API also returns release notes, account metadata
and many unrelated URLs. This application-owned contract retains **every release
and nested asset**, without exposing unrelated fields to the model.

The policy is for that specific consumer and is not appropriate if the agent
needs the removed release notes or other metadata.

## Try it without network access

From this checkout, using the [released v0.4.0 CLI](../../README.md#try-v040-in-30-seconds):

```sh
toolslice examples/github_releases/fixture.json examples/github_releases/policy.json --max-bytes 2000 --report
```

The fixture is synthetic (including its URLs and digest). No files are
downloaded. Digests and asset URLs are only preserved as strings; ToolSlice
does not authenticate them or verify asset contents.

## Optional: use a public API page

The following makes **one read-only, unauthenticated** request to the GitHub
CLI project's public repository. It may be rate-limited. The API is described
in [GitHub's list releases documentation](https://docs.github.com/en/rest/releases/releases#list-releases).

```sh
curl --fail --silent --show-error --max-time 30 --max-filesize 2000000 \
  -H 'Accept: application/vnd.github+json' \
  -H 'X-GitHub-Api-Version: 2022-11-28' \
  'https://api.github.com/repos/cli/cli/releases?per_page=3&page=1' > release-page.json

toolslice release-page.json examples/github_releases/policy.json \
  --max-bytes 20000 --report > agent-page.json
```

Only use `agent-page.json` after successful exit. On a contract or budget
failure the CLI exits nonzero and emits no partial output; never fall back to
sending the raw response. The example does not call any model. Do not pass
private API responses to a model unless their access and sharing are authorized.

### Measured once on 31 December 2026

Observed public first page: tags v2.108.0, v2.107.0, v2.106.1, with 22 assets
each. The local response was not added to the repository; results will vary.

| Metric | Original | Projected |
| --- | ---: | ---: |
| Compact UTF-8 JSON bytes | 125,552 | 17,476 |
| Literal JSON tokens (o200k_base, tiktoken 0.14.0) | 38,761 | 6,983 |
| Releases | 3 | 3 |
| Nested asset rows | 66 | 66 |

86.08% fewer compact JSON bytes. All retained fields and array positions were
compared against an independent projection of the raw response. The installed
v0.4.0 CLI passed the exact 17,476-byte limit and refused at 17,475 bytes
with empty stdout. These are local JSON counts, not prompt usage, provider
billing, measured latency, or model accuracy.

The endpoint is paginated: **this is one page, not every release on GitHub**.
ToolSlice validates the supplied JSON, not upstream completeness, pagination,
authorization, integrity of downloaded assets or correctness of the API's data.
The fixed 20,000-byte limit can legitimately refuse a larger future page.
The policy requires the named fields, including a nullable digest and
publication date; incompatible API changes should fail visibly.
For a complete multi-page dataset, establish a suitable independently verified
snapshot and cursor contract first (see [pagination recipe](../PAGINATION.md)).
