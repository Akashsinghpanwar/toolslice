"""Use a reviewed Pydantic consumer model, not the verbose source schema."""
from pydantic import BaseModel, ConfigDict

from toolslice import compile_policy, policy_from_schema
from toolslice.demo import load_demo


class Issue(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: int
    title: str
    state: str


class IssuePage(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    issues: list[Issue]
    has_more: bool


def project_page(raw, *, max_bytes=1091):
    # Pydantic emits a root $defs Issue and a local reference in array items.
    # ToolSlice accepts only the supported closed, acyclic schema subset.
    contract = compile_policy(policy_from_schema(IssuePage.model_json_schema()))
    visible = contract.payload(raw, max_bytes=max_bytes)
    # The actual consumer validates exactly these visible JSON bytes.
    return visible, IssuePage.model_validate_json(visible, strict=True)


def main():
    raw, _ = load_demo()
    visible, parsed = project_page(raw)
    print(f"{len(visible):,} compact JSON bytes; {len(parsed.issues)} rows")


if __name__ == "__main__":
    main()
