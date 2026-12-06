"""Optional open-weight extraction: messy document text -> the `label: value` form the specialists read.

The deterministic specialists need one fact per line (`Main bus ampacity: 3200 A`). Real submittals
and quote emails are prose. This module asks a LOCAL open-weight model (any OpenAI-compatible
endpoint: llama.cpp `llama-server`, Ollama, vLLM) to pull the facts out, then does not trust it:

* every item must carry a `quote` and the quote must appear VERBATIM in the source text
  (whitespace differences ignored); otherwise the item is rejected;
* every word and number in the extracted `value` must also appear in that quote, so the model
  cannot paraphrase a number into existence;
* accepted items are located by line number in the source and become findings with that source;
* rejected items are returned with the reason, never silently dropped, never used.

So a model that hallucinates costs recall (facts missed), not correctness. If no model is
configured or the call fails, the result is an empty extraction and a human handoff: nothing is
guessed. The model never touches the later judgement (comply/deviate, leveling, risk): those stay deterministic.

Configure:  FOREMAN_LLM_URL=http://localhost:8080/v1  FOREMAN_LLM_MODEL=qwen2.5-0.5b-instruct
            (Ollama: FOREMAN_LLM_URL=http://localhost:11434/v1  FOREMAN_LLM_MODEL=qwen2.5:7b)
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from .schema import Timer, finding, make_envelope, source

AGENT = "doc_extract"

SYSTEM = (
    "You extract technical facts from a supplier document for a procurement system. "
    "Reply with JSON only: {\"items\": [{\"label\": str, \"value\": str, \"quote\": str}]}. "
    "label: a short property name such as 'Main bus ampacity', 'Warranty', 'Delivery time', 'Voltage', 'Enclosure type', 'Listing'. "
    "value: the value with its unit, using only words and numbers that appear in the quote. "
    "quote: the exact words copied from the document, unchanged, containing the value. "
    "Return one item for EVERY separate fact: ratings, dimensions, weights, times, standards, materials, models. "
    "Never guess, convert or infer. If the document says a value is optional, extra cost or possible, still quote it exactly. "
    "Example document: 'The unit is rated 480 V and weighs 90 kg. Delivery is 12 weeks.' "
    "Example reply: {\"items\": [{\"label\": \"Voltage\", \"value\": \"480 V\", \"quote\": \"The unit is rated 480 V\"}, "
    "{\"label\": \"Weight\", \"value\": \"90 kg\", \"quote\": \"weighs 90 kg\"}, "
    "{\"label\": \"Delivery time\", \"value\": \"12 weeks\", \"quote\": \"Delivery is 12 weeks\"}]}"
)

# Words that make a quoted fact conditional (optional, extra cost, possible). Such facts are kept visible
# but are NOT passed on as the offered value, so a paid upgrade cannot be read as the base offer.
CONDITIONAL = re.compile(r"\b(?:extend\w*|upgrade\w*|optional|option|upcharge|for a fee|extra cost|additional cost|at extra|possible|may be|can be|could|if requested|available as)\b", re.I)


def configured() -> bool:
    return bool(os.environ.get("FOREMAN_LLM_URL"))


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip().lower()


def _words(s: str) -> List[str]:
    return re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", _norm(s).replace(",", ""))


def locate(source_text: str, quote: str) -> Optional[Tuple[int, int]]:
    """Line range (1-based, inclusive) where `quote` occurs verbatim (whitespace-insensitive), else None."""
    nq = _norm(quote)
    if len(nq) < 4:
        return None
    lines = source_text.splitlines()
    # one line first, then windows of up to 3 lines (a quote can wrap)
    for span in (1, 2, 3):
        for i in range(len(lines)):
            chunk = _norm(" ".join(lines[i:i + span]))
            if nq in chunk:
                return i + 1, min(len(lines), i + span)
    return None


def validate(items: Any, source_text: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """-> (accepted, rejected). Pure function, no model involved: this is the trust boundary."""
    accepted: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    seen = set()
    if not isinstance(items, list):
        return [], [{"item": items, "reason": "items is not a list"}]
    for it in items:
        if not isinstance(it, dict):
            rejected.append({"item": it, "reason": "not an object"})
            continue
        label, value, quote = (str(it.get(k) or "").strip() for k in ("label", "value", "quote"))
        if not (label and value and quote):
            rejected.append({"item": it, "reason": "label, value and quote are all required"})
            continue
        loc = locate(source_text, quote)
        if not loc:
            rejected.append({"item": it, "reason": "quote does not appear verbatim in the source"})
            continue
        qw = set(_words(quote))
        missing = [w for w in _words(value) if w not in qw]
        if missing:
            rejected.append({"item": it, "reason": f"value contains words/numbers not in the quote: {missing}"})
            continue
        if not set(_words(label)) or "\n" in label or len(label) > 90:
            rejected.append({"item": it, "reason": "bad label"})
            continue
        key = (_norm(label), _norm(value))
        if key in seen:
            continue
        seen.add(key)
        cond = CONDITIONAL.search(quote)
        accepted.append({"label": label, "value": value, "quote": quote, "lines": list(loc), "conditional": bool(cond)})
    return accepted, rejected


def _call_model(text: str, timeout: int) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    url = os.environ["FOREMAN_LLM_URL"].rstrip("/") + "/chat/completions"
    model = os.environ.get("FOREMAN_LLM_MODEL", "qwen2.5:7b")
    body = {"model": model, "temperature": 0, "max_tokens": 700, "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "DOCUMENT:\n" + text}]}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={
        "Content-Type": "application/json", "Authorization": "Bearer " + os.environ.get("FOREMAN_LLM_KEY", "none")})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.load(r)
    wall = time.perf_counter() - t0
    content = data["choices"][0]["message"]["content"]
    usage = data.get("usage") or {}
    parsed = json.loads(content)
    return parsed, {"model": model, "wall_seconds": round(wall, 2), "prompt_tokens": usage.get("prompt_tokens"),
                    "completion_tokens": usage.get("completion_tokens")}


def run(text: str, doc_name: str = "document", timeout: int = 300, call_model=None) -> Dict[str, Any]:
    """`call_model(text, timeout) -> (parsed_json, run_info)` can be injected (tests use a fake)."""
    t = Timer()
    reasons: List[str] = []
    if call_model is None and not configured():
        return make_envelope(AGENT, {"accepted": [], "rejected": [], "extracted_text": "", "model_run": None}, [], 0.0,
                             ["no local model configured (set FOREMAN_LLM_URL): nothing was extracted, nothing was guessed"], t)
    try:
        parsed, info = (call_model or _call_model)(text, timeout)
    except Exception as e:
        return make_envelope(AGENT, {"accepted": [], "rejected": [], "extracted_text": "", "model_run": None,
                                     "error": f"{type(e).__name__}: {e}"}, [], 0.0,
                             ["the model call failed or returned unusable output: nothing was extracted, nothing was guessed"], t)
    items = parsed.get("items") if isinstance(parsed, dict) else None
    accepted_all, rejected = validate(items, text)
    accepted = [a for a in accepted_all if not a["conditional"]]
    conditional = [a for a in accepted_all if a["conditional"]]
    if conditional:
        reasons.append(f"{len(conditional)} extracted fact(s) are optional or conditional in the source (quote says option, upgrade, extension or similar) and were not used as the offered value")
    if rejected:
        reasons.append(f"{len(rejected)} model item(s) were rejected by the verbatim-quote check and not used")
    if not accepted:
        reasons.append("no verifiable facts were extracted: convert the document by hand or use a larger model")
    reasons.append("model-extracted facts: a person should spot-check them before award decisions rest on them")
    findings = [finding(f"EXT-{i}", f"{a['label']}: {a['value']}",
                        [source(doc_name, f"line {a['lines'][0]}" if a["lines"][0] == a["lines"][1] else f"lines {a['lines'][0]}-{a['lines'][1]}", a["quote"])],
                        0.6, "extracted", {"label": a["label"], "value": a["value"]})
                for i, a in enumerate(accepted, start=1)]
    result = {"doc": doc_name, "accepted": accepted, "conditional_not_used": conditional, "rejected": rejected,
              "extracted_text": "\n".join(f"{a['label']}: {a['value']}" for a in accepted),
              "model_run": {**info, "wall_seconds_incl_validation": round(t.ms() / 1000, 2), "cost_usd": 0.0,
                            "cost_note": "local open-weight model: no per-call fee; the cost is the machine's compute time shown above"}}
    return make_envelope(AGENT, result, findings, 0.6 if accepted else 0.0, reasons, t, models=[info["model"]])
