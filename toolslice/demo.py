"""Installed, offline walkthrough of the synthetic issue projection."""
from importlib.resources import files
import json

from .core import project


def load_demo():
    root = files("toolslice")
    return tuple(json.loads(root.joinpath(name).read_text(encoding="utf-8"))
                 for name in ("demo_issues.json", "demo_policy.json"))


def demo(*, max_bytes=None, encoding=None, max_tokens=None):
    raw, policy = load_demo()
    result = project(raw, policy, max_bytes=max_bytes, encoding=encoding,
                     max_tokens=max_tokens)
    lines = [
        "ToolSlice | Offline synthetic demonstration",
        f"Source compact JSON:    {result.source_bytes:,} bytes",
        f"Projected compact JSON: {result.output_bytes:,} bytes",
        f"Reduction:              {result.reduction_pct:.2f}%",
        f"Issue rows retained:    {len(result.value['issues'])}/{len(raw['issues'])}",
        "Selected fields:        id, title, state; has_more",
    ]
    if result.source_tokens is not None:
        lines += [
            f"Literal JSON tokens:    {result.source_tokens:,} -> {result.output_tokens:,} ({result.encoding})",
            "Not a provider billing or full prompt count.",
        ]
    lines += ["No model or API call. Synthetic fixture; not an accuracy benchmark."]
    return "\n".join(lines)
