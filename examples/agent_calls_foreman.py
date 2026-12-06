"""Another agent calling the Foreman suite over MCP, using only the standard library.

Starts `python -m foreman mcp` as a child process and speaks MCP (JSON-RPC over stdio, one JSON
object per line): initialize, tools/list, then tools/call. Run from the repo root:

    python examples/agent_calls_foreman.py

The same calls work from any MCP client. examples/mcp_sdk_client.py does it with the official SDK.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "alpha"


class McpClient:
    def __init__(self):
        self.p = subprocess.Popen([sys.executable, "-m", "foreman", "mcp"], cwd=ROOT, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True)
        self.n = 0

    def rpc(self, method, params=None, notify=False):
        msg = {"jsonrpc": "2.0", "method": method, **({"params": params} if params is not None else {})}
        if not notify:
            self.n += 1
            msg["id"] = self.n
        self.p.stdin.write(json.dumps(msg) + "\n")
        self.p.stdin.flush()
        return None if notify else json.loads(self.p.stdout.readline())

    def call(self, name, **arguments):
        r = self.rpc("tools/call", {"name": name, "arguments": arguments})
        if "error" in r:
            raise RuntimeError(r["error"]["message"])
        return r["result"]["structuredContent"], r["result"]["isError"]

    def close(self):
        self.p.stdin.close()
        self.p.wait(timeout=10)


def main():
    c = McpClient()
    init = c.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "demo-agent", "version": "0"}})
    c.rpc("notifications/initialized", notify=True)
    print("server:", init["result"]["serverInfo"]["name"], "| protocol:", init["result"]["protocolVersion"])
    print("tools:", [t["name"] for t in c.rpc("tools/list")["result"]["tools"]])

    # 1. check a supplier submittal against the spec
    env, is_error = c.call("spec_compliance", spec_text=(DATA / "spec_26_13_00.txt").read_text(),
                           submittal_text=(DATA / "submittals" / "Northgrid.txt").read_text(), vendor="Northgrid")
    print(f"\nspec_compliance -> verdict {env['result']['verdict']}, status {env['status']}, confidence {env['confidence']}")
    for f in env["findings"]:
        if f["status"] == "deviate":
            print("  DEVIATES:", f["claim"], "| source:", f["sources"][0]["doc"], f["sources"][0]["locator"])

    # 2. hand the result to the next specialist: schedule risk from the task network
    env2, _ = c.call("schedule_risk", tasks_csv=(DATA / "tasks.csv").read_text(), pos_csv=(DATA / "pos.csv").read_text(),
                     history_csv=(DATA / "vendor_history.csv").read_text(), as_of="2026-12-07", deadline="2027-12-15",
                     extra_pos=[{"po_id": "PO-NEW", "item": "switchboard package (pending award)", "vendor": "Voltara",
                                 "promised_delivery": "2027-09-06", "status": "pending", "transit_days": "7"}])
    r = env2["result"]
    print(f"\nschedule_risk -> chance of missing 2027-12-15: {r['probability_late']:.0%}; top PO: {r['ranked_pos'][0]['po_id']}")

    # 3. a bad call comes back as a structured error, not a crash
    env3, is_error = c.call("spec_compliance")
    print("\nbad call ->", env3["error"], "| isError:", is_error)
    c.close()


if __name__ == "__main__":
    main()
