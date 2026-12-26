"""Generate a standalone offline playground from real projections and counts."""
import argparse
from importlib.metadata import version
import json
from pathlib import Path

from toolslice import project

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ENCODING = "o200k_base"


def load(path):
    return json.loads((HERE / path).read_text(encoding="utf-8"))


def datasets():
    records = []
    for key, label, source, policy, row_key, attribution in (
        ("issues", "Synthetic issue list", "issues.json", "policy.json", "issues",
         "20 synthetic issue records; intentionally verbose metadata."),
        ("usgs", "USGS historical earthquakes", "usgs/source.json", "usgs/policy.json",
         "features", "23 curated USGS-only events, Jan 1–4, 2024. Credit: U.S. Geological Survey. Not a live catalog or hazard assessment."),
    ):
        raw, contract = load(source), load(policy)
        result = project(raw, contract, encoding=ENCODING)
        records.append({"key": key, "label": label, "attribution": attribution,
                        "raw": raw, "policy": contract, "output": result.value,
                        "metrics": result.report(),
                        "source_rows": len(raw[row_key]),
                        "output_rows": len(result.value[row_key])})
    return {"tokenizer": f"tiktoken {version('tiktoken')}, {ENCODING}",
            "datasets": records}


def build():
    # Protect the HTML script element even if fixture text includes markup.
    payload = json.dumps(datasets(), ensure_ascii=True, allow_nan=False,
                         separators=(",", ":")).replace("<", "\\u003c")
    template = (HERE / "playground_template.html").read_text(encoding="utf-8")
    return template.replace("__PLAYGROUND_DATA__", payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    target = ROOT / "docs" / "index.html"
    generated = build()
    if args.check:
        if not target.exists() or target.read_text(encoding="utf-8") != generated:
            parser.exit(1, "Playground is stale; regenerate it.\n")
    else:
        target.write_text(generated, encoding="utf-8")


if __name__ == "__main__":
    main()
