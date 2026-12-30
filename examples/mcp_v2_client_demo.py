"""Offline MCP 2.4.1 client boundary, including an unfinished input request."""
from __future__ import annotations

import argparse
import asyncio
from importlib.metadata import version
import json
import os
from pathlib import Path
import sys

from toolslice import ContractError, encode, project_mcp_batch_payload, project_mcp_payload

HERE = Path(__file__).resolve().parent
SDK = "2.4.1"
TOOL = "list_issues"
NAME = "toolslice-mcp-v2-fixture"


async def serve():
    from mcp import types
    from mcp.server import Server
    from mcp.server.stdio import stdio_server

    if version("mcp") != SDK:
        raise RuntimeError("This fixture requires MCP " + SDK)
    tool = types.Tool(name=TOOL, description="Synthetic issue fixture",
                      inputSchema={"type": "object", "properties": {"mode": {
                          "type": "string", "enum": ["structured", "text", "error", "input-required"]}},
                          "required": ["mode"], "additionalProperties": False})

    async def list_tools(context, params):
        return types.ListToolsResult(tools=[tool])

    async def call_tool(context, params):
        mode = (params.arguments or {}).get("mode")
        if params.name != TOOL or mode == "error":
            return types.CallToolResult(isError=True, content=[
                types.TextContent(type="text", text="Synthetic private error detail")])
        if mode == "input-required":
            # A real protocol-level incomplete result. Do not resolve or retry it.
            return types.InputRequiredResult(requestState="synthetic-private-state")
        if mode not in ("structured", "text"):
            return types.CallToolResult(isError=True, content=[
                types.TextContent(type="text", text="Invalid fixture mode")])
        raw = json.loads((HERE / "issues.json").read_text(encoding="utf-8"))
        blocks = [types.TextContent(type="text", text=encode(raw).decode("utf-8"))]
        if mode == "structured":
            return types.CallToolResult(content=blocks, structuredContent=raw)
        return types.CallToolResult(content=blocks)

    server = Server(NAME, version=SDK, on_list_tools=list_tools, on_call_tool=call_tool)
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


async def fetch_modes(modes):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    if version("mcp") != SDK:
        raise RuntimeError("This fixture requires MCP " + SDK)
    # Keep the fixture's explicit Python package path, when testing isolated
    # target installs. No credentials are passed to the synthetic server.
    env = {"PYTHONPATH": os.environ["PYTHONPATH"]} if "PYTHONPATH" in os.environ else None
    params = StdioServerParameters(command=sys.executable, env=env,
                                  args=["-m", "examples.mcp_v2_client_demo", "--serve"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.discover()
            info = session.server_info
            if session.protocol_version != "2026-07-28" or info is None or info.name != NAME or info.version != SDK:
                raise RuntimeError("Unexpected fixture server or SDK version")
            listed = await session.list_tools()
            if [tool.name for tool in listed.tools] != [TOOL]:
                raise RuntimeError("Unexpected fixture tool")
            results = []
            for mode in modes:
                result = await session.call_tool(TOOL, {"mode": mode}, allow_input_required=True)
                results.append(result.model_dump(by_alias=True, exclude_none=True))
            return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--source", choices=("structured", "text"), default="structured")
    parser.add_argument("--incomplete", action="store_true", help="include an unfinished result")
    parser.add_argument("--batch-format", choices=("generic", "responses", "anthropic", "bedrock"))
    parser.add_argument("--max-bytes", type=int)
    args = parser.parse_args()
    if args.serve:
        asyncio.run(serve())
        return 0
    policy = json.loads((HERE / "policy.json").read_text(encoding="utf-8"))
    modes = ([args.source, "input-required" if args.incomplete else args.source]
             if args.batch_format else ["input-required" if args.incomplete else args.source])
    try:
        results = asyncio.run(fetch_modes(modes))
    except Exception:
        print("MCP fixture request failed; no model output.", file=sys.stderr)
        return 1
    try:
        if args.batch_format:
            # Fixed independent-origin call IDs for the controlled fixture.
            expected = [{"call_id": cid, "tool": TOOL} for cid in ("call-a", "call-b")]
            payload = project_mcp_batch_payload(
                [{**call, "result": result} for call, result in zip(expected, results)],
                {TOOL: policy}, sources={TOOL: args.source}, expected_calls=expected,
                format=args.batch_format, max_bytes=args.max_bytes,
            )
        else:
            payload = project_mcp_payload(results[0], policy, source=args.source,
                                          max_bytes=args.max_bytes)
    except ContractError:
        print("Tool result refused; no raw output.", file=sys.stderr)
        return 1
    sys.stdout.buffer.write(payload + b"\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
