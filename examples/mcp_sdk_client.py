"""The same calls through the OFFICIAL MCP Python SDK (pip install mcp). Run from the repo root:

    python examples/mcp_sdk_client.py

Verified against mcp 1.30.0 and mcp 2.3.0 (the 2.x client renamed attributes to snake_case; this script reads either).
"""
import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "data" / "alpha"


def pick(obj, camel, snake):
    return getattr(obj, camel, None) if hasattr(obj, camel) else getattr(obj, snake)


async def main():
    params = StdioServerParameters(command=sys.executable, args=["-m", "foreman", "mcp"], cwd=str(ROOT))
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            init = await s.initialize()
            print("server:", pick(init, "serverInfo", "server_info").name, "| protocol:", pick(init, "protocolVersion", "protocol_version"))
            print("tools:", [t.name for t in (await s.list_tools()).tools])
            res = await s.call_tool("spec_compliance", {"spec_text": (D / "spec_26_13_00.txt").read_text(),
                                                         "submittal_text": (D / "submittals" / "Northgrid.txt").read_text(), "vendor": "Northgrid"})
            sc = pick(res, "structuredContent", "structured_content")
            print("spec_compliance: isError", pick(res, "isError", "is_error"), "| verdict", sc["result"]["verdict"], "| findings", len(sc["findings"]))
            res = await s.call_tool("spec_compliance", {})
            print("missing arguments: isError", pick(res, "isError", "is_error"), "|", pick(res, "structuredContent", "structured_content")["error"])
            try:
                await s.call_tool("no_such_tool", {})
            except Exception as e:  # unknown tool is a JSON-RPC error (-32602) per the MCP spec
                print("unknown tool raised:", type(e).__name__, "-", e)
            res = await s.call_tool("run_procurement_workflow", {"dataset": "bravo"})
            print("workflow:", pick(res, "structuredContent", "structured_content")["memo"]["headline"])

asyncio.run(main())
