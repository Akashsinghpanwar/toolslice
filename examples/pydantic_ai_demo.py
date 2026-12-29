"""Exercise ToolSlice at a real Pydantic AI tool-return boundary, locally."""
from __future__ import annotations

import argparse
import json
import os
import sys

# Disable optional SDK banner and version checks for this standalone offline
# example. No provider/model credentials or observability backend are used.
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")

from pydantic_ai import Agent
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart

from toolslice import ContractError, compile_policy, encode
from toolslice.demo import load_demo
from toolslice.tokenizer import count_output_tokens

CALL_ID = "fixture-list-issues"
ERROR = "Tool result failed its projection contract."


def run_demo(raw, policy, *, max_bytes=1091, max_tokens=310):
    """Capture exact model-bound text from two independent local agent runs.

    Raw comparison is illustrative and confined to synthetic fixture data.
    The projected run never emits raw fallback; in production use only that
    path and authorize the source before projection.
    """
    contract = compile_policy(policy)

    def execute(*, projected):
        returned = []

        def model(messages, _info):
            parts = [p for m in messages for p in m.parts if isinstance(p, ToolReturnPart)]
            if not parts:
                return ModelResponse(parts=[ToolCallPart("list_issues", {}, tool_call_id=CALL_ID)])
            if len(parts) != 1 or parts[0].tool_call_id != CALL_ID:
                raise RuntimeError("unexpected tool-return identity")
            returned.append(parts[0])
            return ModelResponse(parts=[TextPart("Fixture completed")])

        agent = Agent(FunctionModel(model))

        @agent.tool_plain
        def list_issues() -> str:
            """Return the authorized synthetic issue list."""
            if not projected:
                return encode(raw).decode("utf-8")
            try:
                return contract.payload(raw, max_bytes=max_bytes, encoding="o200k_base",
                                        max_tokens=max_tokens).decode("utf-8")
            except ContractError:
                # A static error, not validation details or raw payload, exits
                # the agent run before another model-facing request.
                raise ContractError(ERROR) from None

        agent.run_sync("List the issues in the synthetic fixture.")
        if len(returned) != 1:
            raise RuntimeError("expected one completed tool return")
        part = returned[0]
        # Use the SDK's own model-text representation, not a re-encoding of
        # the original raw data or an estimated serialization.
        return {"call_id": part.tool_call_id, "text": part.model_response_str()}

    # Run the protected path first; a refusal never runs the raw comparator.
    after = execute(projected=True)
    before = execute(projected=False)
    return {
        "before": before, "after": after,
        "source_bytes": len(before["text"].encode("utf-8")),
        "output_bytes": len(after["text"].encode("utf-8")),
        "source_tokens": count_output_tokens(before["text"].encode("utf-8"), "o200k_base"),
        "output_tokens": count_output_tokens(after["text"].encode("utf-8"), "o200k_base"),
        "source_rows": len(json.loads(before["text"])["issues"]),
        "output_rows": len(json.loads(after["text"])["issues"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-bytes", type=int, default=1091)
    parser.add_argument("--max-tokens", type=int, default=310)
    args = parser.parse_args()
    try:
        result = run_demo(*load_demo(), max_bytes=args.max_bytes, max_tokens=args.max_tokens)
    except ContractError:
        print(ERROR, file=sys.stderr)
        return 1
    # Avoid printing even the synthetic full source in the default output.
    print(json.dumps({k:v for k,v in result.items() if k not in ("before","after")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
