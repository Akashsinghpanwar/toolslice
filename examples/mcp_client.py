"""Exercise the example through a real local MCP stdio client."""
import argparse
import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def call_demo(max_bytes: int):
    params = StdioServerParameters(command=sys.executable, args=[
        "-m", "examples.mcp_issue_tool", "--max-bytes", str(max_bytes)])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            result = await session.call_tool("list_issue_summaries", {})
            return tools, result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--max-bytes", type=int, default=2000)
    args = p.parse_args()
    tools, result = asyncio.run(call_demo(args.max_bytes))
    if result.isError:
        print("Tool failed its contract; no raw output.", file=sys.stderr)
        return 1
    print(json.dumps(result.structuredContent, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
