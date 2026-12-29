"""Use a reviewed Pydantic consumer model, not the verbose source schema."""
from enum import Enum
from typing import Literal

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


class Owner(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    login: str


class NullableIssue(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: int
    owner: Owner | None  # required property, but explicitly nullable
    labels: list[str | None]


class NullableIssuePage(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    issues: list[NullableIssue]


def project_nullable_page(raw, *, max_bytes=4096):
    contract = compile_policy(policy_from_schema(NullableIssuePage.model_json_schema()))
    visible = contract.payload(raw, max_bytes=max_bytes)
    return visible, NullableIssuePage.model_validate_json(visible, strict=True)


def nullable_demo():
    raw, _ = load_demo()
    for idx, row in enumerate(raw["issues"]):
        row["owner"] = None if idx % 2 else {"login": "user", "email": "discard"}
        row["labels"] = [None, "bug"]
    visible, parsed = project_nullable_page(raw)
    print(f"{len(visible):,} compact JSON bytes; {len(parsed.issues)} nullable rows; "
          f"{sum(row.owner is None for row in parsed.issues)} null owners")


# String enum, required nullable enum and a string literal are enforced by
# the same imported output contract; the original consumer still validates.
class State(str, Enum):
    open = "open"
    closed = "closed"


class EnumIssue(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: int
    state: State
    previous_state: State | None
    record_type: Literal["issue"]


class EnumPage(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    issues: list[EnumIssue]


def project_enum_page(raw, *, max_bytes=4096):
    contract = compile_policy(policy_from_schema(EnumPage.model_json_schema()))
    visible = contract.payload(raw, max_bytes=max_bytes)
    return visible, EnumPage.model_validate_json(visible, strict=True)


def enum_demo():
    raw, _ = load_demo()
    for i,row in enumerate(raw["issues"]):
        row["previous_state"] = None if i % 2 else "closed"
        row["record_type"] = "issue"
    visible, parsed = project_enum_page(raw)
    print(f"{len(visible):,} compact JSON bytes; {len(parsed.issues)} rows with enum and literal validation")


if __name__ == "__main__":
    main()
    nullable_demo()
    enum_demo()
