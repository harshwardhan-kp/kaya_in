"""Command line: python -m foreman <command>

  run <dataset> [--fresh] [--crash-after STEP]   run the workflow (resumes if a state dir exists)
  approve <dataset> | reject <dataset>           answer the award gate
  show <dataset>                                 print the memo
  serve [--port 8765]                            dashboard + HTTP API
  mcp                                            MCP server on stdio (for Amber or any MCP client)
  tool <name> <args.json>                        call one specialist directly
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RUNS = ROOT / "runs"


def _run(ds: str, fresh: bool = False, crash_after=None):
    from .workflow import Run, SimulatedCrash
    sd = RUNS / ds
    if fresh and sd.exists():
        shutil.rmtree(sd)
    r = Run(DATA / ds, sd)
    try:
        r.execute(crash_after=crash_after)
    except SimulatedCrash as e:
        print(f"[simulated crash after step '{e}'] state is saved; run again to resume")
        return r
    return r


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd = a[0]
    if cmd == "run":
        ds = a[1]
        crash = a[a.index("--crash-after") + 1] if "--crash-after" in a else None
        r = _run(ds, "--fresh" in a, crash)
        memo = r.state["steps"].get("memo", {}).get("output")
        if memo:
            print(memo["headline"], f"(confidence {memo['confidence']})")
            print("award gate:", r.state["gates"]["award"]["status"])
        return 0
    if cmd in ("approve", "reject"):
        from .workflow import Run
        r = Run(DATA / a[1], RUNS / a[1])
        print(json.dumps(r.decide(cmd), indent=2))
        return 0
    if cmd == "show":
        from .workflow import Run
        r = Run(DATA / a[1], RUNS / a[1])
        print(json.dumps(r.state["steps"]["memo"]["output"], indent=2))
        return 0
    if cmd == "serve":
        from .server import serve
        port = int(a[a.index("--port") + 1]) if "--port" in a else 8765
        serve(port)
        return 0
    if cmd == "mcp":
        from .mcp_server import main as mcp_main
        return mcp_main()
    if cmd == "tool":
        from .registry import call
        args = json.loads(Path(a[2]).read_text()) if len(a) > 2 else {}
        print(json.dumps(call(a[1], args), indent=2))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
