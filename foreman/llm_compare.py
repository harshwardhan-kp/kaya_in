"""OPT-IN second look at requirements the offline matcher could not judge.

Default Foreman never calls this. When enabled (FOREMAN_LLM_URL set, or a call_model function passed), each row
that foreman.align left `unclear` is sent to an OpenAI-compatible model together with the requirement sentence and
the three closest datasheet lines. The model must answer with a verdict and the exact datasheet words it relied on.

Trust boundary (same idea as foreman.extract_llm):
  * a verdict of comply or deviate needs a `quote`, and the quote must appear VERBATIM in the datasheet text;
  * the quote must come from one of the three lines that were sent;
  * anything else (bad JSON, no quote, quote not in the datasheet, verdict not_stated) is rejected: the row stays
    `unclear` and the rejected answer is reported, never used;
  * the model can turn `unclear` into comply or deviate only. It never creates `missing` and never changes a row the
    offline matcher already judged;
  * accepted rows are capped at confidence 0.5 and say that a model made the call, so a person still reviews them.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import extract_llm
from .schema import source

SYSTEM = (
    "You compare one requirement from a procurement specification with lines from a supplier datasheet. "
    "Reply with JSON only: {\"verdict\": \"comply\" | \"deviate\" | \"not_stated\", \"quote\": str, \"reason\": str}. "
    "comply: a datasheet line clearly meets the requirement. deviate: a datasheet line clearly states something that "
    "conflicts with the requirement (a different material, type, rating or value). not_stated: the lines do not settle it. "
    "quote: the exact words copied from one datasheet line, unchanged. Never guess. If unsure, answer not_stated."
)
LLM_CONF_CAP = 0.5


def _call_model(req_text: str, lines: List[str], timeout: int = 120) -> Dict[str, Any]:
    url = os.environ["FOREMAN_LLM_URL"].rstrip("/") + "/chat/completions"
    model = os.environ.get("FOREMAN_LLM_MODEL", "qwen2.5:7b")
    user = "REQUIREMENT:\n" + req_text + "\n\nDATASHEET LINES:\n" + "\n".join(f"- {l}" for l in lines)
    body = {"model": model, "temperature": 0, "max_tokens": 300, "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={
        "Content-Type": "application/json", "Authorization": "Bearer " + os.environ.get("FOREMAN_LLM_KEY", "none")})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.load(r)
    return json.loads(data["choices"][0]["message"]["content"])


def validate(answer: Any, lines: List[str], ds_text: str) -> Tuple[Optional[Dict[str, str]], Optional[str]]:
    """Pure function: -> (accepted answer, None) or (None, reason it was rejected)."""
    if not isinstance(answer, dict):
        return None, "answer is not a JSON object"
    verdict = str(answer.get("verdict") or "").strip().lower()
    if verdict not in ("comply", "deviate", "not_stated"):
        return None, "unknown verdict"
    if verdict == "not_stated":
        return None, "model said the lines do not settle it"
    quote = str(answer.get("quote") or "").strip()
    if len(quote) < 4:
        return None, "no quote given for a comply/deviate verdict"
    if not extract_llm.locate(ds_text, quote):
        return None, "quote does not appear verbatim in the datasheet"
    nq = extract_llm._norm(quote)
    if not any(nq in extract_llm._norm(l) for l in lines):
        return None, "quote is not from the lines that were sent"
    return {"verdict": verdict, "quote": quote, "reason": str(answer.get("reason") or "")[:300]}, None


def refine(rows: List[Dict[str, Any]], ds_text: str, ds_name: str,
           call_model: Optional[Callable[..., Dict[str, Any]]] = None, conf_cap: Optional[float] = None):
    """-> (rows, info). Rows are copied; only `unclear` rows with candidate lines are sent."""
    info = {"enabled": True, "asked": 0, "accepted": 0, "rejected": [], "error": None}
    if call_model is None:
        if not extract_llm.configured():
            info.update(enabled=False, error="FOREMAN_LLM_URL is not set: no model call was made")
            return rows, info
        call_model = _call_model
    out = []
    for r in rows:
        r = dict(r)
        cands = r.get("candidates") or []
        if r["status"] != "unclear" or not cands:
            out.append(r)
            continue
        lines = [c["text"] for c in cands]
        info["asked"] += 1
        try:
            ans = call_model(r["spec_value"], lines)
        except Exception as e:  # noqa: BLE001
            info["error"] = f"{type(e).__name__}: {e}"
            out.append(r)
            continue
        ok, why = validate(ans, lines, ds_text)
        if not ok:
            info["rejected"].append({"req_id": r["req_id"], "reason": why})
            out.append(r)
            continue
        info["accepted"] += 1
        c = next((c for c in cands if extract_llm._norm(ok["quote"]) in extract_llm._norm(c["text"])), cands[0])
        r.update(status=ok["verdict"], confidence=min(LLM_CONF_CAP, conf_cap if conf_cap is not None else 1.0),
                 explanation=f"model-judged ({ok['verdict']}): {ok['reason']} Quoted datasheet words: \"{ok['quote']}\". A person should confirm.",
                 sources=[r["sources"][0], source(ds_name, f"line {c['line']}", ok["quote"])], submittal_value=c["text"],
                 judged_by="llm_compare")
        out.append(r)
    return out, info
