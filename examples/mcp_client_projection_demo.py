"""Project a verbose existing MCP server response at the client, offline."""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import sys

from toolslice import ContractError, encode, project_mcp_payload

HERE = Path(__file__).resolve().parent


async def serve():
    from mcp import types
    from mcp.server import Server
    from mcp.server.stdio import stdio_server

    server = Server("verbose-local-fixture", version="0.1.0")

    @server.list_tools()
    async def list_tools():
        return [types.Tool(name="list_issues", description="Synthetic fixture",
                           inputSchema={"type":"object","properties":{
                               "mode":{"type":"string","enum":["structured","text","error"]}},
                               "required":["mode"],"additionalProperties":False})]

    @server.call_tool()
    async def call_tool(name, arguments):
        if name != "list_issues" or arguments.get("mode") == "error":
            return types.CallToolResult(isError=True, content=[
                types.TextContent(type="text", text="Synthetic private exception detail.")])
        raw = json.loads((HERE / "issues.json").read_text())
        blocks = [types.TextContent(type="text",text=encode(raw).decode())]
        if arguments["mode"] == "structured":
            return types.CallToolResult(content=blocks, structuredContent=raw)
        return types.CallToolResult(content=blocks)

    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


async def fetch(mode):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=sys.executable,
                                  args=["-m","examples.mcp_client_projection_demo","--serve"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool("list_issues", {"mode":mode})
            return result.model_dump(by_alias=True, exclude_none=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve",action="store_true",help=argparse.SUPPRESS)
    parser.add_argument("--source",choices=("structured","text"),default="structured")
    parser.add_argument("--max-bytes",type=int,default=1091)
    args=parser.parse_args()
    if args.serve:
        asyncio.run(serve())
        return 0
    policy=json.loads((HERE/"policy.json").read_text())
    result=asyncio.run(fetch(args.source))
    try:
        payload=project_mcp_payload(result,policy,source=args.source,max_bytes=args.max_bytes)
    except ContractError:
        print("Tool result refused; no raw output.",file=sys.stderr)
        return 1
    sys.stdout.buffer.write(payload+b"\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
