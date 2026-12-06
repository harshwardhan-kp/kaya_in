"""Shared envelope used by every Foreman specialist.

Every specialist returns the same shape so one agent's output can be fed to the
next one (or to Amber) without glue code:

    {
      "schema": "foreman.v1",
      "agent": "bid_leveling",
      "status": "ok" | "needs_human",
      "confidence": 0.0-1.0,
      "result": {...agent specific, structured...},
      "findings": [{"id", "claim", "status", "confidence", "sources": [...], "data": {...}}],
      "handoff": {"required": bool, "reasons": [str]},
      "run": {"latency_ms", "models", "cost_usd"}
    }

Rule enforced here: a finding without at least one source is never returned as
a finding. It is moved to "unsupported" and forces a human handoff.
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

SCHEMA_VERSION = "foreman.v1"


def source(doc: str, locator: str, quote: Optional[str] = None, url: Optional[str] = None) -> Dict[str, Any]:
    """A pointer to where a fact came from: document, page/line/row, and the quoted text."""
    s: Dict[str, Any] = {"doc": doc, "locator": locator}
    if quote is not None:
        s["quote"] = quote.strip()
    if url:
        s["url"] = url
    return s


def finding(fid: str, claim: str, sources: List[Dict[str, Any]], confidence: float,
            status: str = "info", data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {
        "id": fid,
        "claim": claim,
        "status": status,
        "confidence": round(max(0.0, min(1.0, confidence)), 2),
        "sources": sources,
        "data": data or {},
    }


class Timer:
    def __init__(self) -> None:
        self.t0 = time.perf_counter()

    def ms(self) -> int:
        return int((time.perf_counter() - self.t0) * 1000)


def make_envelope(agent: str, result: Dict[str, Any], findings: List[Dict[str, Any]],
                  confidence: float, handoff_reasons: Optional[List[str]] = None,
                  timer: Optional[Timer] = None, models: Optional[List[str]] = None) -> Dict[str, Any]:
    reasons = list(handoff_reasons or [])
    supported, unsupported = [], []
    for f in findings:
        if f.get("sources"):
            supported.append(f)
        else:
            unsupported.append(f)
    if unsupported:
        reasons.append(f"{len(unsupported)} finding(s) had no source and were withheld")
    env: Dict[str, Any] = {
        "schema": SCHEMA_VERSION,
        "agent": agent,
        "status": "needs_human" if reasons else "ok",
        "confidence": round(max(0.0, min(1.0, confidence)), 2),
        "result": result,
        "findings": supported,
        "handoff": {"required": bool(reasons), "reasons": reasons},
        "run": {
            "latency_ms": timer.ms() if timer else 0,
            "models": models or [],
            "cost_usd": 0.0,
        },
    }
    if unsupported:
        env["unsupported"] = unsupported
    return env


def validate_envelope(env: Dict[str, Any]) -> List[str]:
    """Return a list of problems (empty list means the envelope is valid)."""
    errs: List[str] = []
    for k in ("schema", "agent", "status", "confidence", "result", "findings", "handoff", "run"):
        if k not in env:
            errs.append(f"missing key: {k}")
    if env.get("schema") != SCHEMA_VERSION:
        errs.append("wrong schema version")
    if env.get("status") not in ("ok", "needs_human"):
        errs.append("bad status")
    c = env.get("confidence")
    if not isinstance(c, (int, float)) or not 0 <= c <= 1:
        errs.append("confidence out of range")
    for f in env.get("findings", []):
        if not f.get("sources"):
            errs.append(f"finding {f.get('id')} has no sources")
        for s in f.get("sources", []):
            if not s.get("doc") or not s.get("locator"):
                errs.append(f"finding {f.get('id')} has a source without doc/locator")
    if env.get("handoff", {}).get("required") != (env.get("status") == "needs_human"):
        errs.append("handoff.required and status disagree")
    return errs
