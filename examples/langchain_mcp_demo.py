"""Local FastMCP -> LangChain MCPAdapter: projected text, full public artifact."""
import argparse
import asyncio
import copy
import json
from pathlib import Path
import sys

from fastmcp import FastMCP, settings
from fastmcp.exceptions import ToolError
from fastmcp.tools import ToolResult
from jsonschema import Draft202012Validator, ValidationError
from langchain.mcp import MCPAdapter
from langchain_core.messages import ToolMessage
from langsmith import tracing_context
from mcp.types import TextContent

from toolslice import BudgetExceeded, ContractError, compile_policy, encode

HERE = Path(__file__).resolve().parent / "usgs"
TOOL_NAME = "historical_earthquakes"
ERROR_TEXT = "Earthquake result failed its projection contract."
ARTIFACT_SCHEMA = {
    "type": "object",
    "required": ["type", "metadata", "features"],
    "properties": {
        "type": {"const": "FeatureCollection"},
        "metadata": {"type": "object"},
        "features": {"type": "array", "items": {"type": "object",
                                               "required": ["id", "type", "properties", "geometry"]}},
    },
}


def load_fixture():
    return tuple(json.loads((HERE / name).read_text(encoding="utf-8"))
                 for name in ("source.json", "policy.json"))


def create_server(raw, policy, *, max_tokens=1989):
    """Only use this full-artifact pattern for data the client may retain."""
    raw = copy.deepcopy(raw)
    contract = compile_policy(policy)
    server = FastMCP("toolslice-historical-usgs")

    @server.tool(name=TOOL_NAME, output_schema=ARTIFACT_SCHEMA)
    def historical_earthquakes() -> ToolResult:
        """Read the frozen historical USGS catalog subset."""
        try:
            Draft202012Validator(ARTIFACT_SCHEMA).validate(raw)
            result = contract.project(raw, encoding="o200k_base", max_tokens=max_tokens)
        except (BudgetExceeded, ContractError, ValidationError):
            # Do not put upstream records or field values in error text/artifact.
            raise ToolError(ERROR_TEXT) from None
        return ToolResult(
            content=[TextContent(type="text", text=encode(result.value).decode("utf-8"))],
            structured_content=raw,
        )

    return server


async def invoke(raw, policy, *, max_tokens=1989):
    server = create_server(raw, policy, max_tokens=max_tokens)
    # No model calls. Turn off optional tracing during this local invocation.
    with tracing_context(enabled=False):
        async with MCPAdapter(server) as adapter:
            tools = await adapter.list_tools()
            tool = next(t for t in tools if t.name == TOOL_NAME)
            message = await tool.ainvoke({"type": "tool_call", "name": TOOL_NAME,
                                          "args": {}, "id": "usgs-example"})
    if not isinstance(message, ToolMessage):
        raise RuntimeError("Expected a LangChain ToolMessage")
    return message


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--max-tokens", type=int, default=1989)
    args = p.parse_args()
    # FastMCP tracing mode is disabled for this standalone demo.
    settings.telemetry_mode = "off"
    message = asyncio.run(invoke(*load_fixture(), max_tokens=args.max_tokens))
    if message.status != "success":
        print(ERROR_TEXT, file=sys.stderr)
        return 1
    blocks = message.content_blocks
    if len(blocks) != 1 or blocks[0]["type"] != "text":
        raise RuntimeError("Expected one text block")
    print(blocks[0]["text"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
