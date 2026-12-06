"""Minimal MCP server over stdio (JSON-RPC 2.0, newline-delimited). No dependencies.

Exposes every specialist as an MCP tool, plus `run_procurement_workflow` for the bundled
sample datasets. Connect it from any MCP client, for example:

  {"mcpServers": {"foreman": {"command": "python", "args": ["-m", "foreman", "mcp"], "cwd": "<repo>"}}}
"""
from __future__ import annotations

import json
import sys
from typing import Any, Dict, Optional

from .registry import TOOLS, call

SUPPORTED = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"]
PROTOCOL = SUPPORTED[0]
SERVER = {"name": "foreman-procurement-specialists", "version": "1.0.0"}

WORKFLOW_TOOL = {
    "name": "run_procurement_workflow",
    "description": "Run the full conductor workflow (prequal, compliance, leveling, lead time, risk, discovery, memo) on a bundled sample dataset. Opens a human approval gate; never sends anything externally.",
    "inputSchema": {"type": "object", "required": ["dataset"], "properties": {"dataset": {"type": "string", "enum": ["alpha", "bravo"]}}},
}


def tool_list() -> list:
    out = [{"name": n, "description": t["description"], "inputSchema": t["schema"],
            "annotations": {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": bool(t.get("network"))}}
           for n, t in TOOLS.items()]
    out.append({**WORKFLOW_TOOL, "annotations": {"readOnlyHint": False, "idempotentHint": True, "openWorldHint": False}})
    return out


def _result(payload: Dict[str, Any], is_error: bool = False) -> Dict[str, Any]:
    return {"content": [{"type": "text", "text": json.dumps(payload, indent=2)}], "structuredContent": payload, "isError": is_error}


def handle(msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if mid is None:  # notification
        return None

    def ok(r):
        return {"jsonrpc": "2.0", "id": mid, "result": r}

    def err(code, text):
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": text}}

    if method == "initialize":
        # Version negotiation: answer with the client's version when we support it, else our latest.
        asked = params.get("protocolVersion")
        return ok({"protocolVersion": asked if asked in SUPPORTED else PROTOCOL, "capabilities": {"tools": {}}, "serverInfo": SERVER})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": tool_list()})
    if method == "tools/call":
        name, args = params.get("name"), params.get("arguments") or {}
        try:
            if name == "run_procurement_workflow":
                from .__main__ import DATA, RUNS
                from .workflow import Run
                ds = args["dataset"]
                if ds not in ("alpha", "bravo"):
                    raise ValueError("dataset must be alpha or bravo")
                r = Run(DATA / ds, RUNS / ds)
                r.execute()
                return ok(_result({"memo": r.state["steps"]["memo"]["output"], "gate": r.state["gates"]["award"]}))
            return ok(_result(call(name, args)))
        except KeyError as e:
            if name not in TOOLS and name != "run_procurement_workflow":
                return err(-32602, f"unknown tool: {name}")  # protocol-level error per the MCP spec
            return ok(_result({"error": f"missing or bad argument: {e}"}, True))
        except ValueError as e:
            return ok(_result({"error": str(e)}, True))
        except Exception as e:  # never crash the server on a bad call
            return ok(_result({"error": f"{type(e).__name__}: {e}"}, True))
    return err(-32601, f"method not found: {method}")


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}) + "\n")
            sys.stdout.flush()
            continue
        resp = handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
    return 0
