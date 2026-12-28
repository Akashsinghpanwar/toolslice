"""Reproduce typed projection versus actual recoverable MCP text shrinking.

The local server emits only the bundled synthetic fixture. No credentials,
remote backend or model calls. The optional comparator uses its real SDK.
"""
import argparse
import asyncio
from copy import deepcopy
from importlib.metadata import version
import json
from pathlib import Path
import sys
import tempfile

from toolslice import BudgetExceeded, ContractError, compile_policy, encode, project
from toolslice.demo import load_demo

CAPS = (1024, 1091, 1200, 1300, 1400, 1600, 2000, 4000, 8000)
FIELDS = ("id", "title", "state")


def fidelity(raw, result):
    expected = {r["id"]: r for r in raw["issues"]}
    items = result.get("issues", [])
    rows = [r for r in items if isinstance(r, dict)]
    ids = [r["id"] for r in rows if type(r.get("id")) is int and r["id"] in expected]
    exact = {r["id"] for r in rows if type(r.get("id")) is int and r["id"] in expected
             and all(type(r.get(f)) is type(expected[r["id"]][f])
                     and r.get(f) == expected[r["id"]][f] for f in FIELDS)}
    return {"object_rows": len(rows), "unique_ids": len(set(ids)),
            "exact_required_rows": len(exact),
            "ordered_complete_ids": ids == list(expected) and len(items) == len(expected),
            "pagination_exact": type(result.get("has_more")) is bool
            and result["has_more"] == raw["has_more"]}


async def serve(counter):
    from mcp import types
    from mcp.server import Server
    from mcp.server.stdio import stdio_server
    raw, _ = load_demo()
    server = Server("synthetic-issue-comparison")

    @server.list_tools()
    async def list_tools():
        return [types.Tool(name="list_issues", description="Read frozen synthetic issues.",
                           inputSchema={"type": "object", "properties": {}, "additionalProperties": False})]

    @server.call_tool()
    async def call_tool(name, arguments):
        with counter.open("a", encoding="utf-8") as stream:
            stream.write("call\n")
        return [types.TextContent(type="text", text=encode(raw).decode("utf-8"))]

    async with stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())


def compare(caps=CAPS):
    from mcp_compressor import CompressorClient
    import tiktoken

    raw, policy = load_demo()
    contract = compile_policy(policy)
    tokenizer = tiktoken.get_encoding("o200k_base")

    def measure(text):
        value = json.loads(text)
        return {"characters": len(text), "bytes": len(text.encode("utf-8")),
                "tokens": len(tokenizer.encode_ordinary(text)), **fidelity(raw, value)}

    projected = project(raw, contract, encoding="o200k_base", max_tokens=310)
    refused = {}
    broken = deepcopy(raw)
    del broken["issues"][-1]["state"]
    for label, payload, cap, error in [
        ("309_token_budget", raw, 309, BudgetExceeded),
        ("missing_required_field", broken, 310, ContractError),
    ]:
        try:
            contract.payload(payload, encoding="o200k_base", max_tokens=cap)
        except error:
            refused[label] = True
        else:
            raise AssertionError(f"{label} unexpectedly returned output")
    previews = []
    with tempfile.TemporaryDirectory() as tmp:
        for cap in caps:
            counter = Path(tmp) / f"calls-{cap}.txt"
            with CompressorClient(servers={"synthetic": {
                "command": sys.executable,
                "args": ["-m", "examples.compare_shrinkfit", "--serve", str(counter)]
            }}, shrinkfit=cap) as proxy:
                try:
                    preview = proxy.invoke("list_issues", {})
                except RuntimeError as exc:
                    # The tested package explicitly refuses an impossible
                    # preview plus recovery notice; do not hide other errors.
                    if "shrinkfit could not fit response and truncation instructions" not in str(exc):
                        raise
                    previews.append({"character_cap": cap, "status": "refused"})
                    continue
                row = {"character_cap": cap, "status": "preview", **measure(preview)}
                if json.loads(preview).get("truncation"):
                    full = proxy.invoke("list_issues", {}, full=True)
                    row["recovery"] = measure(full)
                    row["recovery_exact"] = json.loads(full) == raw
                    row["backend_calls_after_recovery"] = len(counter.read_text().splitlines())
                previews.append(row)
    return {"versions": {"mcp-compressor": version("mcp-compressor"),
                         "mcp": version("mcp"), "tiktoken": version("tiktoken")},
            "encoding": "o200k_base", "raw": measure(encode(raw).decode()),
            "toolslice": measure(encode(projected.value).decode()), "toolslice_refusals": refused,
            "shrinkfit": previews}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.serve is not None:
        asyncio.run(serve(args.serve))
    else:
        print(json.dumps(compare(), indent=2))


if __name__ == "__main__":
    main()
