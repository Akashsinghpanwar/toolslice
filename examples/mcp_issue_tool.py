"""Read-only local MCP demonstration using the Python SDK 1.29.0.

Run with python -m examples.mcp_issue_tool after installing mcp==1.29.0.
The source is the repository's synthetic issue list, not an external API.
"""
import argparse
import asyncio
import json
from pathlib import Path

from mcp import types
from mcp.server import Server
from mcp.server.stdio import stdio_server

from toolslice import BudgetExceeded, ContractError, compile_policy, encode

HERE = Path(__file__).resolve().parent
TOOL_NAME = "list_issue_summaries"


def create_server(max_bytes: int = 2000):
    contract = compile_policy(json.loads((HERE / "policy.json").read_text(encoding="utf-8")))
    server = Server("toolslice-issue-demo", version="0.1.0")

    @server.list_tools()
    async def list_tools():
        return [types.Tool(
            name=TOOL_NAME,
            description="List synthetic issue titles, IDs, states and pagination flag.",
            inputSchema={"type": "object", "properties": {}, "additionalProperties": False},
            outputSchema=contract.output_schema(),
        )]

    @server.call_tool()
    async def call_tool(name, arguments):
        if name != TOOL_NAME or arguments:
            return types.CallToolResult(isError=True, content=[
                types.TextContent(type="text", text="Unknown tool or unexpected arguments.")])
        try:
            raw = json.loads((HERE / "issues.json").read_text(encoding="utf-8"))
            projection = contract.project(raw, max_bytes=max_bytes)
        except (BudgetExceeded, ContractError, OSError, ValueError):
            # No upstream content or fallback to the raw response on error.
            return types.CallToolResult(isError=True, content=[
                types.TextContent(type="text", text="The tool result did not satisfy its contract.")])
        # Both the legacy text content and structured content are projections.
        # The SDK validates structured content against the advertised schema.
        return ([types.TextContent(type="text", text=encode(projection.value).decode("utf-8"))],
                projection.value)

    return server


async def run(max_bytes: int):
    server = create_server(max_bytes)
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--max-bytes", type=int, default=2000)
    args = p.parse_args()
    asyncio.run(run(args.max_bytes))


if __name__ == "__main__":
    main()
