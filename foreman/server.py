"""Dashboard + HTTP API (standard library only).

  GET  /                       dashboard
  GET  /api/tools              list specialists
  POST /api/tool/<name>        call one specialist (JSON args in body)
  GET  /api/run/<dataset>      state + memo + action log
  POST /api/run/<dataset>      run or resume ({"fresh": true, "crash_after": "leveling"} optional)
  POST /api/gate/<dataset>     {"decision": "approve" | "reject"}
"""
from __future__ import annotations

import json
import mimetypes
import shutil
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .registry import TOOLS, call
from .workflow import Run, SimulatedCrash

ROOT = Path(__file__).resolve().parent.parent
DATA, RUNS, UI = ROOT / "data", ROOT / "runs", ROOT / "dashboard"
DATASETS = ["alpha", "bravo", "charlie"]


def snapshot(ds: str) -> dict:
    sd = RUNS / ds
    project = json.loads((DATA / ds / "project.json").read_text())
    if not (sd / "state.json").exists():
        return {"dataset": ds, "project": project, "ran": False}
    r = Run(DATA / ds, sd)
    st = r.state
    return {"dataset": ds, "project": project, "ran": "memo" in st["steps"], "steps": {k: {"status": v["status"], "finished": v.get("finished")} for k, v in st["steps"].items()},
            "memo": st["steps"].get("memo", {}).get("output"), "gate": st["gates"].get("award"),
            "agents": {k: v["output"] for k, v in st["steps"].items() if k != "memo"},
            "draft": st.get("award_notice_draft"), "log": r.read_log()}


class H(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj) -> None:
        self._send(code, json.dumps(obj, default=str).encode())

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def log_message(self, *a):  # quiet
        pass

    def do_GET(self):
        p = self.path.split("?")[0]
        try:
            if p in ("/", "/index.html"):
                return self._send(200, (UI / "index.html").read_bytes(), "text/html; charset=utf-8")
            if p.startswith("/static/"):
                f = (UI / p[len("/static/"):]).resolve()
                if UI.resolve() in f.parents and f.is_file():
                    return self._send(200, f.read_bytes(), mimetypes.guess_type(str(f))[0] or "application/octet-stream")
                return self._json(404, {"error": "not found"})
            if p == "/api/tools":
                return self._json(200, [{"name": n, "description": t["description"], "schema": t["schema"]} for n, t in TOOLS.items()])
            if p == "/api/datasets":
                return self._json(200, DATASETS)
            if p.startswith("/api/run/"):
                ds = p.rsplit("/", 1)[1]
                if ds not in DATASETS:
                    return self._json(404, {"error": "unknown dataset"})
                return self._json(200, snapshot(ds))
            return self._json(404, {"error": "not found"})
        except Exception as e:
            traceback.print_exc()
            return self._json(500, {"error": str(e)})

    def do_POST(self):
        p = self.path.split("?")[0]
        try:
            body = self._body()
            if p.startswith("/api/tool/"):
                name = p.rsplit("/", 1)[1]
                try:
                    return self._json(200, call(name, body))
                except (KeyError, ValueError) as e:
                    return self._json(400, {"error": str(e)})
            if p.startswith("/api/run/"):
                ds = p.rsplit("/", 1)[1]
                if ds not in DATASETS:
                    return self._json(404, {"error": "unknown dataset"})
                sd = RUNS / ds
                if body.get("fresh") and sd.exists():
                    shutil.rmtree(sd)
                r = Run(DATA / ds, sd)
                crashed = None
                try:
                    r.execute(crash_after=body.get("crash_after"))
                except SimulatedCrash as e:
                    crashed = str(e)
                snap = snapshot(ds)
                snap["crashed_after"] = crashed
                return self._json(200, snap)
            if p.startswith("/api/gate/"):
                ds = p.rsplit("/", 1)[1]
                r = Run(DATA / ds, RUNS / ds)
                try:
                    r.decide(body.get("decision", ""), by="dashboard user", note=body.get("note", ""))
                except (RuntimeError, ValueError) as e:
                    return self._json(400, {"error": str(e)})
                return self._json(200, snapshot(ds))
            return self._json(404, {"error": "not found"})
        except Exception as e:
            traceback.print_exc()
            return self._json(500, {"error": str(e)})


def serve(port: int = 8765) -> None:
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    print(f"Foreman dashboard on http://127.0.0.1:{port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
