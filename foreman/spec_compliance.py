"""Spec and submittal compliance specialist.

Reads a spec (requirement lines) and a supplier submittal / data sheet (value
lines), matches each requirement to a submittal value, and marks it
comply / deviate / missing / unclear. Every finding cites BOTH documents
(document, line number, quoted text). Anything it cannot match with confidence
goes to a human instead of being guessed.

Input format (plain text, one fact per line):
    Short-circuit withstand rating: minimum 65 kA at 480 V
    Enclosure type: NEMA 3R
Numbering prefixes such as "2.1.B." are ignored. Lines without ':' are ignored.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from .common import parse_quantity, token_score, tokens
from .schema import Timer, finding, make_envelope, source

AGENT = "spec_compliance"

_PREFIX = re.compile(r"^\s*(?:\d+(?:\.\d+)*\.?\s+)?(?:[A-Za-z]\.\s+)?(?:\d+\.\s+)?")
_GE = re.compile(r"^(?:minimum|min\.?|at least|not less than|no less than|greater than or equal to|>=|≥)\s*", re.I)
_LE = re.compile(r"^(?:maximum|max\.?|at most|not more than|no more than|not to exceed|not exceeding|up to|<=|≤)\s*", re.I)
_GE_SUFFIX = re.compile(r"\b(?:minimum|min\.?|or greater|or more|or higher)\b", re.I)
_LE_SUFFIX = re.compile(r"\b(?:maximum|max\.?|or less|or lower|or fewer)\b", re.I)


@dataclass
class Entry:
    doc: str
    line: int
    label: str
    value: str
    raw: str


def parse_kv(text: str, doc: str) -> List[Entry]:
    out: List[Entry] = []
    for i, raw in enumerate((text or "").splitlines(), start=1):
        if ":" not in raw:
            continue
        line = _PREFIX.sub("", raw, count=1)
        label, _, value = line.partition(":")
        label, value = label.strip(), value.strip()
        if not label or not value or len(label) > 90:
            continue
        out.append(Entry(doc, i, label, value, raw.strip()))
    return out


def _operator(value: str) -> Tuple[str, str]:
    v = value.strip()
    m = _GE.match(v)
    if m:
        return "ge", v[m.end():]
    m = _LE.match(v)
    if m:
        return "le", v[m.end():]
    if _GE_SUFFIX.search(v):
        return "ge", v
    if _LE_SUFFIX.search(v):
        return "le", v
    return "eq", v


def _match_label(req: Entry, pool: List[Entry]) -> Tuple[Optional[Entry], float, float]:
    """Best submittal entry for a requirement. Returns (entry, score, margin)."""
    rt = tokens(req.label)
    scored = sorted(((token_score(rt, tokens(e.label)), e) for e in pool), key=lambda p: -p[0])
    if not scored:
        return None, 0.0, 0.0
    best = scored[0][0]
    second = scored[1][0] if len(scored) > 1 else 0.0
    return scored[0][1], best, best - second


def _cat_tokens(value: str) -> List[str]:
    return tokens(value, canon=False)


_LOOSE = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s+([A-Za-z]{2,}\w*)")


def _loose(v: str):
    """Number followed by a unit word we have no conversion for (e.g. '75 dBA'). Same-unit comparison only."""
    m = _LOOSE.search(v)
    return (float(m.group(1).replace(",", "")), m.group(2).lower()) if m else None


def _compare(req: Entry, sub: Entry) -> Tuple[str, str]:
    """-> (status, explanation) with status in comply/deviate/unclear."""
    op, req_val = _operator(req.value)
    rq = parse_quantity(req_val)
    sq = parse_quantity(sub.value)
    if rq and sq:
        if rq[2] != sq[2]:
            return "unclear", f"unit mismatch: spec uses {rq[1]} ({rq[2]}), submittal uses {sq[1]} ({sq[2]})"
        r, s = rq[3], sq[3]
        tol = 1e-9 + abs(r) * 1e-9
        if op == "ge":
            ok = s + tol >= r
            return ("comply" if ok else "deviate",
                    f"submittal {sq[0]:g} {sq[1]} {'meets' if ok else 'is below'} minimum {rq[0]:g} {rq[1]}")
        if op == "le":
            ok = s <= r + tol
            return ("comply" if ok else "deviate",
                    f"submittal {sq[0]:g} {sq[1]} {'is within' if ok else 'exceeds'} maximum {rq[0]:g} {rq[1]}")
        ok = abs(s - r) <= max(abs(r) * 0.01, 1e-9)
        return ("comply" if ok else "deviate",
                f"submittal {sq[0]:g} {sq[1]} {'equals' if ok else 'differs from'} required {rq[0]:g} {rq[1]}")
    if rq and not sq:
        return "unclear", "spec gives a number but the submittal value has no readable number and unit"
    if not rq and op in ("ge", "le"):
        rl, sl = _loose(req_val), _loose(sub.value)
        if rl and sl:
            if rl[1] != sl[1]:
                return "unclear", f"units differ or are not understood: spec '{rl[1]}', submittal '{sl[1]}'"
            r, s = rl[0], sl[0]
            if op == "ge":
                ok = s >= r
                return ("comply" if ok else "deviate", f"submittal {s:g} {sl[1]} {'meets' if ok else 'is below'} minimum {r:g} {rl[1]}")
            if op == "le":
                ok = s <= r
                return ("comply" if ok else "deviate", f"submittal {s:g} {sl[1]} {'is within' if ok else 'exceeds'} maximum {r:g} {rl[1]}")
            ok = abs(s - r) <= abs(r) * 0.01
            return ("comply" if ok else "deviate", f"submittal {s:g} {sl[1]} {'equals' if ok else 'differs from'} required {r:g} {rl[1]}")
    # bare numbers with no unit on either side (for example 'Processor cores: minimum 8' vs '10')
    bn = re.compile(r"^\s*([-+]?\d[\d,]*(?:\.\d+)?)\s*$")
    mr, ms = bn.match(req_val), bn.match(sub.value)
    if mr and ms:
        r, sv = float(mr.group(1).replace(",", "")), float(ms.group(1).replace(",", ""))
        if op == "ge":
            return ("comply" if sv >= r else "deviate", f"submittal {sv:g} {'meets' if sv >= r else 'is below'} minimum {r:g}")
        if op == "le":
            return ("comply" if sv <= r else "deviate", f"submittal {sv:g} {'is within' if sv <= r else 'exceeds'} maximum {r:g}")
        ok = abs(sv - r) <= max(abs(r) * 0.01, 1e-9)
        return ("comply" if ok else "deviate", f"submittal {sv:g} {'equals' if ok else 'differs from'} required {r:g}")
    # categorical: every token of at least one alternative must appear in the submittal value
    alts = [a for a in re.split(r"\s+or\s+|;|/", req_val, flags=re.I) if a.strip()]
    sub_tokens = set(_cat_tokens(sub.value))
    best_overlap = 0.0
    for alt in alts:
        at = set(_cat_tokens(alt))
        if not at:
            continue
        if at <= sub_tokens:
            return "comply", f"submittal states '{sub.value}', which satisfies '{alt.strip()}'"
        best_overlap = max(best_overlap, len(at & sub_tokens) / len(at))
    digit = lambda ts: {t for t in ts if any(c.isdigit() for c in t)}
    for alt in alts:
        at = set(_cat_tokens(alt))
        missing, extra = at - sub_tokens, sub_tokens - at
        if at and missing and missing <= digit(at) and digit(extra):
            return "deviate", f"submittal states '{sub.value}', which conflicts with required '{req_val}'"
    if best_overlap == 0:
        return "deviate", f"submittal states '{sub.value}', spec requires '{req_val}'"
    return "unclear", f"submittal '{sub.value}' only partly matches spec '{req_val}'"


def check_entries(reqs: List[Entry], subs: List[Entry], canonical: Optional[set] = None,
                  list_valued: Optional[set] = None, soft: Optional[set] = None,
                  mentioned: Optional[Any] = None) -> List[Dict[str, Any]]:
    """canonical: labels that foreman.ingest wrote from a fixed vocabulary. A requirement with such a label is
    only compared with submittal lines carrying the same label (no fuzzy match onto a different attribute).
    mentioned(label) -> bool: True when the submittal text talks about that attribute somewhere even though no
    value line could be read; a requirement with no line is then 'unclear' instead of 'missing'.
    list_valued: the submittal lists several items under that label, so a value that is not listed is 'missing',
    not a conflict. soft: a value that is not found is 'unclear' (a person decides)."""
    canonical, list_valued, soft = canonical or set(), list_valued or set(), soft or set()
    rows = []
    for i, req in enumerate(reqs, start=1):
        if req.label in canonical:
            pool = [e for e in subs if e.label == req.label]
            match, score, margin = _match_label(req, pool) if len(pool) != 1 else (pool[0], 1.0, 1.0)
            if pool and len(pool) > 1 and score >= 0.99:
                margin = 0.0  # two lines carry the same label: cannot tell which one applies
        else:
            match, score, margin = _match_label(req, subs)
        rid = f"REQ-{i:02d}"
        base = {"req_id": rid, "requirement": req.label, "spec_value": req.value}
        spec_src = source(req.doc, f"line {req.line}", req.raw)
        if (match is None or score < 0.4) and mentioned and req.label in canonical and mentioned(req.label):
            rows.append({**base, "status": "unclear", "confidence": 0.4,
                         "explanation": "the submittal mentions this attribute but no value could be read from it: a person should check",
                         "sources": [spec_src], "submittal_value": None})
            continue
        if match is None or score < 0.4:
            # 0.85 only for labels from the fixed vocabulary (16/18 right on the public gold set, see evals/calibration.py).
            # Free-text labels (generic mode) have no vocabulary to be sure the attribute is really absent rather than
            # worded differently: on that path 'missing' was right in only a few % of rows (evals/results.md), so 0.35.
            rows.append({**base, "status": "missing", "confidence": 0.85 if req.label in canonical else 0.35,
                         "explanation": "the submittal has no line for this requirement",
                         "sources": [spec_src], "submittal_value": None, "closest_match_score": round(score, 2)})
            continue
        sub_src = source(match.doc, f"line {match.line}", match.raw)
        if score < 0.6 or margin < 0.08:
            rows.append({**base, "status": "unclear", "confidence": 0.4,
                         "explanation": f"closest submittal line is '{match.label}' (match score {score:.2f}), not close enough to trust",
                         "sources": [spec_src, sub_src], "submittal_value": match.value})
            continue
        status, why = _compare(req, match)
        if status == "deviate" and req.label in list_valued:
            status, why = "missing", f"the submittal lists '{match.value}', none of which states the required '{req.value}'"
        elif status == "deviate" and req.label in soft:
            status, why = "unclear", f"submittal '{match.value}' does not state the required '{req.value}' in a form that can be compared"
        conf = 0.95 if status in ("comply", "deviate") else 0.4
        conf *= min(1.0, 0.7 + score * 0.3)
        rows.append({**base, "status": status, "confidence": round(conf, 2), "explanation": why,
                     "sources": [spec_src, sub_src], "submittal_value": match.value,
                     "matched_label": match.label})
    return rows


def extract_exceptions(subs: List[Entry]) -> List[Entry]:
    return [e for e in subs if re.match(r"^(exceptions?|deviations?|clarifications?|substitutions?)\b", e.label, re.I)]


def run(spec_text: str, submittal_text: str, spec_name: str = "spec", submittal_name: str = "submittal",
        vendor: Optional[str] = None, canonical: Optional[set] = None, list_valued: Optional[set] = None,
        soft: Optional[set] = None, mentioned: Optional[Any] = None) -> Dict[str, Any]:
    t = Timer()
    reqs = parse_kv(spec_text, spec_name)
    subs_all = parse_kv(submittal_text, submittal_name)
    exc = extract_exceptions(subs_all)
    subs = [e for e in subs_all if e not in exc]
    reasons: List[str] = []
    if not reqs:
        reasons.append("no 'label: value' requirement lines found in the spec")
    if not subs:
        reasons.append("no 'label: value' lines found in the submittal")
    rows = check_entries(reqs, subs, canonical, list_valued, soft, mentioned) if reqs and subs else []
    counts = {k: sum(1 for r in rows if r["status"] == k) for k in ("comply", "deviate", "missing", "unclear")}
    findings = []
    for r in rows:
        findings.append(finding(r["req_id"], f"{r['requirement']}: {r['status']}, {r['explanation']}",
                                r["sources"], r["confidence"], r["status"],
                                {"spec_value": r["spec_value"], "submittal_value": r["submittal_value"]}))
    for j, e in enumerate(exc, start=1):
        findings.append(finding(f"EXC-{j:02d}", f"Supplier-declared {e.label.lower()}: {e.value}",
                                [source(e.doc, f"line {e.line}", e.raw)], 0.9, "deviate",
                                {"declared_by_supplier": True}))
    if counts["unclear"]:
        reasons.append(f"{counts['unclear']} requirement(s) could not be judged with confidence")
    if counts["missing"]:
        reasons.append(f"{counts['missing']} requirement(s) are missing from the submittal (needs supplier follow-up)")
    verdict = "reject_or_resubmit" if counts["deviate"] else ("review_exceptions" if exc else ("incomplete" if counts["missing"] else (
        "review" if counts["unclear"] else "approve")))
    confs = [r["confidence"] for r in rows] or [0.0]
    result = {
        "vendor": vendor,
        "verdict": verdict,
        "counts": counts,
        "requirements": rows,
        "declared_exceptions": [{"label": e.label, "value": e.value, "line": e.line} for e in exc],
        "documents": {"spec": spec_name, "submittal": submittal_name},
    }
    # Missing and unclear items need people, but a clean deviation is a finished answer.
    return make_envelope(AGENT, result, findings, sum(confs) / len(confs), reasons, t)
