"""Generic requirement-to-datasheet alignment. No product vocabulary.

Reads a spec and a datasheet as free text (PDF text from foreman.ingest, or plain text) and, for each
requirement sentence in the spec, finds the datasheet line that talks about the same thing.

How it decides (all of it is generic):
  * A requirement sentence is cut into: standard codes (UL 891, NEMA PB 2, ASHRAE 15 ...), numeric limits with
    units (minimum 65 kA, not to exceed 75 dBA, 95 kV BIL ...), and content words.
  * Alignment finds the datasheet segment whose distinctive words (IDF weighted) cover the requirement's words,
    with a penalty when the segment has no number of the same physical dimension.
  * Standard codes are looked up anywhere in the datasheet (a code is unambiguous).
  * Numbers are compared after unit conversion. A limit that is met is 'comply'; one that is clearly not is
    'deviate'; a datasheet that lists several models on one line with mixed results is 'unclear'.
  * If alignment confidence is low the item is 'unclear' (a person looks), and if nothing aligns at all it is
    'missing'. A qualitative requirement with no number or code is never called 'comply' unless almost every
    distinctive word is found in one segment.
Every finding cites the spec sentence and the datasheet segment (document, line, quoted text).
"""
from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Tuple

from .common import tokens
from .schema import Timer, finding, make_envelope, source

AGENT = "spec_compliance"

# ------------------------------------------------------------------ units (physical units, not a product vocabulary)
_UNITS = {
    "voltage": {"v": 1, "vac": 1, "vdc": 1, "volt": 1, "volts": 1, "kv": 1000},
    "current": {"a": 1, "amp": 1, "amps": 1, "ampere": 1, "amperes": 1, "ka": 1000, "kaic": 1000},
    "power": {"w": 1, "kw": 1000, "hp": 745.7, "horsepower": 745.7, "kva": 1000, "mw": 1e6, "kwe": 1000, "kwm": 1000},
    "pressure": {"psi": 1, "psig": 1, "kpa": 0.145038, "bar": 14.5038},
    "length": {"in": 1, "inch": 1, "inches": 1, "ft": 12, "feet": 12, "foot": 12, "mm": 0.0393701, "cm": 0.393701, "m": 39.3701},
    "mass": {"lb": 1, "lbs": 1, "pound": 1, "pounds": 1, "kg": 2.20462},
    "flow": {"gpm": 1, "l/s": 15.8503, "lps": 15.8503},
    "speed": {"rpm": 1},
    "frequency": {"hz": 1},
    "sound": {"db": 1, "dba": 1},
    "time": {"year": 365, "years": 365, "yr": 365, "yrs": 365, "month": 30, "months": 30, "day": 1, "days": 1,
             "hour": 1 / 24, "hours": 1 / 24, "hr": 1 / 24, "hrs": 1 / 24},
    "cycles": {"cycle": 1, "cycles": 1},
    "percent": {"percent": 1, "pct": 1},
    "volume": {"gal": 1, "gallon": 1, "gallons": 1, "l": 0.264172, "liters": 0.264172},
    "capacity": {"ton": 1, "tons": 1},
}
_U2D: Dict[str, Tuple[str, float]] = {}
for _d, _m in _UNITS.items():
    for _u, _f in _m.items():
        _U2D[_u] = (_d, _f)
_UNIT_ALT = "|".join(sorted((re.escape(u) for u in _U2D), key=len, reverse=True))
_NUM = r"[-+]?\d[\d,]*(?:\.\d+)?"
_Q_AFTER = re.compile(rf"(?<![\w.])(?P<n>{_NUM})\s*(?:-\s*)?(?P<u>{_UNIT_ALT}|%)(?![A-Za-z])", re.I)
_Q_BEFORE = re.compile(rf"(?<![\w])(?P<u>{_UNIT_ALT})\s{{2,}}(?:[A-Za-z/]+\s{{2,}})?(?P<n>{_NUM})(?![\w.])", re.I)
_GE = re.compile(r"(minimum|min\.?|at least|not less than|no less than|or greater|or more|or higher|greater than)", re.I)
_LE = re.compile(r"(maximum|max\.?|at most|not (?:to )?exceed|not more than|no more than|up to|or less|or lower|less than|below)", re.I)

_CODE = re.compile(r"\b(UL|NEMA|IEEE|ANSI|ASTM|NFPA|ASME|AHRI|ASHRAE|ISO|IEC|CSA|NSF|FM|NETA|ICC|IBC|CARB|EPA|NEC|AWWA|ASSE|SSPMA|SAE|ABMA|AGMA|DIN|EN|OSHA|CISPR|NSPS|HI)"
                   r"[\s\-]*(?:(?:Standard|Std\.?|No\.?)\s+)?((?:[A-Z]{1,3}[\s\-]?)?\d[\w.]*(?:[\-/]\d[\w.]*)*)", re.I)

_MODAL = re.compile(r"\b(shall|must|not exceeding|up to|only|prohibited|provide[sd]?|furnish\w*|required|requires?|minimum|maximum|not (?:to )?exceed|at least|comply|"
                    r"conform\w*|listed|rated|designed|suitable|capable|equipped|include[sd]?|constructed|accordance)\b", re.I)
_ADMIN = re.compile(r"^(submit|submittals?|shop drawings?|wiring diagrams?|product data|coordinate|revised|delete|edit |verify that|"
                    r"maintain section|note:|part \d|section includes|related (?:documents|sections)|drawings and general|"
                    r"the (?:contractor|designer|electrical engineer)|engineer of record)", re.I)
_SKIP_HEAD = re.compile(r"submittal|delivery|storage|handling|coordination|project conditions|field quality|execution|installation|"
                        r"demonstration|training|closeout|maintenance material|extra material|spare|reference|definition|summary|"
                        r"related|administrative|action|informational|description of work|scope|purpose", re.I)
_PLACEHOLDER = re.compile(r"_{3,}|<\s*insert|\[\s*insert|\[[^\]]{0,40}\]\s*\[|\binsert (?:number|value)\b|\[_+\]", re.I)
_ENUM = re.compile(r"^\s*(?:\(?\d+(?:\.\d+)*[.)]?|\(?[A-Za-z][.)]|[•·\-\*o]|\uf0b7)\s+")
_STOPX = {"provide", "provided", "shall", "must", "include", "included", "required", "requirement", "furnish", "unit", "type", "per",
          "meet", "comply", "conform", "accordance", "equipped", "designed", "manufactured", "standard", "specified", "system", "each"}


def _norm_code(prefix: str, rest: str) -> str:
    return re.sub(r"[^A-Z0-9.]", "", (prefix + rest).upper()).rstrip(".")


def codes_in(text: str) -> List[str]:
    out = []
    for m in _CODE.finditer(text or ""):
        c = _norm_code(m.group(1), m.group(2))
        if re.search(r"\d", c) and len(c) >= 4 and c not in out:
            out.append(c)
    return out


def _to_base(n: float, unit: str) -> Optional[Tuple[str, float]]:
    u = unit.lower().replace(" ", "")
    if u == "%":
        return "percent", n
    if u in _U2D:
        d, f = _U2D[u]
        return d, n * f
    return None


def quantities(text: str, table: bool = False) -> List[Dict[str, Any]]:
    out = []
    prev_end = 0
    for m in _Q_AFTER.finditer(text or ""):
        try:
            n = float(m.group("n").replace(",", ""))
        except ValueError:
            continue
        b = _to_base(n, m.group("u"))
        if b:
            ctx_b = text[max(prev_end, m.start() - 34): m.start()]
            ctx_a = text[m.end(): m.end() + 22]
            prev_end = m.end()
            op = "eq"
            if re.search(r"\b(?:at|@|for|per|of)\s*$", ctx_b, re.I) and out:
                op = "cond"  # 'at 480 V', 'at 10 ft': the condition under which the limit applies, not a limit
            elif _LE.search(ctx_b) or re.match(r"\s*(?:\)|,)?\s*(?:maximum|max|or less|or lower)", ctx_a, re.I):
                op = "le"
            elif _GE.search(ctx_b) or re.match(r"\s*(?:\)|,)?\s*(?:minimum|min|or greater|or more|or higher)", ctx_a, re.I):
                op = "ge"
            out.append({"dim": b[0], "val": b[1], "op": op, "text": m.group(0).strip()})
    if table:
        for m in _Q_BEFORE.finditer(text or ""):
            try:
                n = float(m.group("n").replace(",", ""))
            except ValueError:
                continue
            b = _to_base(n, m.group("u"))
            if b:
                out.append({"dim": b[0], "val": b[1], "op": "eq", "text": m.group(0).strip()})
    return out


# ------------------------------------------------------------------ segmenting
def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("\uf0b7", " ")).strip()


def spec_statements(text: str) -> List[Dict[str, Any]]:
    """Sentences with their first line number. Wrapped lines are joined; list items split."""
    blocks: List[Tuple[int, str]] = []
    cur, start = [], 0
    all_lines = (text or "").splitlines()
    skip = False
    for i, ln in enumerate(all_lines, start=1):
        # CSI-format specs: the contractor's procedure sections (submittals, delivery, execution ...) are not product requirements
        part = re.match(r"\s*PART\s*(\d)\b", ln, re.I)
        if part:
            skip = part.group(1) not in ("1", "2")
            if cur:
                blocks.append((start, " ".join(cur)))
                cur = []
            continue
        hd = re.match(r"^\s*(?:\d+\.\d+\s*[-.]?\s*)?([A-Z][A-Za-z ,&/\-\(\)']{3,60}):?\s*$", ln)
        if hd and (ln.strip().isupper() or re.match(r"^\s*\d+\.\d+", ln)):
            skip = bool(_SKIP_HEAD.search(hd.group(1)))
            if cur:
                blocks.append((start, " ".join(cur)))
                cur = []
            continue
        if skip:
            continue
        if not ln.strip():
            if cur:
                blocks.append((start, " ".join(cur)))
                cur = []
            continue
        if cur and re.search(r"[.;]$", cur[-1]) and re.match(r"\s*[A-Z]", ln) and not _ENUM.match(ln):
            blocks.append((start, " ".join(cur)))  # a finished sentence followed by a new capitalised line is a new statement
            cur = []
        if _ENUM.match(ln) and cur:
            blocks.append((start, " ".join(cur)))
            cur = []
        if not cur:
            start = i
        cur.append(ln.strip())
    if cur:
        blocks.append((start, " ".join(cur)))
    out, seen = [], set()
    for ln, b in blocks:
        b = _clean(_ENUM.sub("", b, count=1))
        for sent in re.split(r"(?<=[a-z0-9\)])\.\s+(?=[A-Z])|;\s+(?=[A-Z])", b):
            s = sent.strip()
            if len(s) < 12 or len(s) > 420 or s in seen:
                continue
            seen.add(s)
            out.append({"line": ln, "text": s})
    return out


def _content_tokens(s: str) -> List[str]:
    return [t for t in tokens(s, canon=False) if t not in _STOPX and not t.isdigit() and len(t) > 1]


def is_requirement(s: str) -> Tuple[bool, str]:
    if _ADMIN.match(s):
        return False, "administrative"
    if re.search(r"\b(page|revised|copyright)\b.*\d{4}|^construction standards|^division \d\d", s, re.I):
        return False, "header or footer"
    if _PLACEHOLDER.search(s):
        return False, "unfilled placeholder in the spec: needs project input"
    labelled = bool(re.match(r"^[A-Z][\w /,&\-\(\)]{2,45}:\s+\S", s))  # 'Label: value' lines are requirements in many specs
    if not (_MODAL.search(s) or quantities(s) or codes_in(s) or labelled):
        return False, "no requirement wording"
    if not (quantities(s) or codes_in(s) or len(_content_tokens(s)) >= 3):
        return False, "nothing checkable"
    return True, ""


def datasheet_segments(texts: List[str], doc: str) -> List[Dict[str, Any]]:
    """Each line, plus each wrapped block, from one or more renderings of the same document."""
    segs, seen = [], set()
    for ti, text in enumerate(texts):
        cur, start = [], 0
        for i, ln in enumerate((text or "").splitlines(), start=1):
            c = _clean(ln)
            if len(c) >= 4 and c.lower() not in seen:
                seen.add(c.lower())
                segs.append({"doc": doc, "line": i, "text": c, "table": bool(re.search(r"\S {2,}\S", ln)), "pass": ti})
            if not ln.strip() or _ENUM.match(ln):
                if len(cur) > 1:
                    j = _clean(" ".join(cur))
                    if j.lower() not in seen:
                        seen.add(j.lower())
                        segs.append({"doc": doc, "line": start, "text": j, "table": False, "pass": ti})
                cur = []
            if ln.strip():
                if not cur:
                    start = i
                cur.append(ln.strip())
    return segs


# ------------------------------------------------------------------ alignment
def _idf_index(segs: List[Dict[str, Any]]):
    df: Dict[str, int] = {}
    inv: Dict[str, List[int]] = {}
    for i, s in enumerate(segs):
        s["tok"] = set(_content_tokens(s["text"]))
        s["q"] = quantities(s["text"], table=s["table"])
        for t in s["tok"]:
            df[t] = df.get(t, 0) + 1
            inv.setdefault(t, []).append(i)
    n = max(1, len(segs))
    idf = {t: math.log(1 + n / c) for t, c in df.items()}
    return idf, inv


_LAST_CANDS: List[Dict[str, Any]] = []


def _best(req_tok: set, req_q: List[Dict[str, Any]], segs, idf, inv):
    if not req_tok:
        return None, 0.0, 0.0
    known = sorted((t for t in req_tok if t in idf), key=lambda t: -idf[t])
    if not known:
        return None, 0.0, 0.0
    absent = 1.0 - len(known) / len(req_tok)
    req_tok = set(known[:5])  # a long sentence is judged by its most distinctive words that the datasheet has at all
    denom = sum(idf[t] for t in req_tok) or 1.0
    cand: Dict[int, float] = {}
    for t in req_tok:
        w = idf.get(t)
        if w is None:
            continue
        for i in inv[t]:
            cand[i] = cand.get(i, 0.0) + w
    if not cand:
        return None, 0.0, 0.0
    dims = {q["dim"] for q in req_q}
    scored = []
    for i, base in cand.items():
        s = segs[i]
        sc = base / denom
        if dims:
            sc *= 1.0 if any(q["dim"] in dims for q in s["q"]) else 0.55
        sc *= 1.0 if len(s["tok"]) <= 14 else 0.9
        scored.append((sc, i))
    scored.sort(reverse=True)
    best = scored[0]
    second = scored[1][0] if len(scored) > 1 else 0.0
    global _LAST_CANDS
    _LAST_CANDS = [segs[i] for _sc, i in scored[:3]]
    return segs[best[1]], best[0] * (1.0 - 0.5 * absent), best[0] - second


def _cmp(req_q: Dict[str, Any], ds_q: List[Dict[str, Any]]) -> Tuple[str, str]:
    vals = [q for q in ds_q if q["dim"] == req_q["dim"] and q["op"] != "cond"]
    if not vals:
        return "none", "the aligned datasheet line has no number of the same kind"
    r = req_q["val"]
    tol = 1e-9 + abs(r) * 0.005
    if req_q["op"] == "ge":
        ok = [v for v in vals if v["val"] >= r - tol]
    elif req_q["op"] == "le":
        ok = [v for v in vals if v["val"] <= r + tol]
    else:
        ok = [v for v in vals if abs(v["val"] - r) <= tol]
    shown = ", ".join(v["text"] for v in vals[:5])
    if len(ok) == len(vals):
        return "comply", f"datasheet {shown} meets {req_q['text']}"
    if not ok:
        if req_q["op"] == "eq" and len(vals) > 1:
            return "unclear", f"datasheet lists {shown}; none equals {req_q['text']}"
        return "deviate", f"datasheet {shown} does not meet {req_q['text']}"
    return "unclear", f"datasheet lists several values ({shown}), only some meet {req_q['text']}"


T_STRONG = 0.62   # alignment good enough to trust a number comparison
T_NUM = T_STRONG  # tried 0.45 on dev: it produced wrong deviates from mis-aligned lines, so it was reverted
T_QUAL = 0.80     # qualitative statement: almost every distinctive word must be on one line
T_WEAK = 0.22     # below this nothing on the datasheet talks about it (only then do we say missing)


def check(spec_text: str, ds_texts: List[str], spec_name: str, ds_name: str, conf_cap: Optional[float] = None) -> List[Dict[str, Any]]:
    segs = datasheet_segments(ds_texts, ds_name)
    idf, inv = _idf_index(segs)
    ds_norm = re.sub(r"[^A-Z0-9.]", "", "\n".join(ds_texts).upper())
    ds_codes = {c for t in ds_texts for c in codes_in(t)}
    rows, k = [], 0
    for st in spec_statements(spec_text):
        ok, _why = is_requirement(st["text"])
        if not ok:
            continue
        k += 1
        s = st["text"]
        rq, rc = quantities(s), codes_in(s)
        rt = set(_content_tokens(s))
        for c in rc:
            rt -= set(tokens(c, canon=False))
        label = " ".join(s.split()[:9])
        base = {"req_id": f"REQ-{k:02d}", "requirement": label, "spec_value": s}
        spec_src = source(spec_name, f"line {st['line']}", s[:220])
        seg, score, margin = _best(rt, rq, segs, idf, inv)
        cands = [dict(c) for c in _LAST_CANDS] if seg is not None else []
        miss = [c for c in rc if c not in ds_codes and c not in ds_norm]
        hit = [c for c in rc if c in ds_codes or c in ds_norm]
        results = []
        if rq:
            if seg is None or score < T_WEAK:
                results.append(("missing", "no datasheet line talks about this"))
            elif score < (T_NUM if any(q['dim'] in {x['dim'] for x in rq} for q in seg['q']) else T_STRONG) or margin < 0.0:
                results.append(("unclear", f"closest datasheet line is only a partial match (score {score:.2f})"))
            else:
                for q in [x for x in rq if x["op"] != "cond"] or rq:
                    r = _cmp(q, seg["q"])
                    results.append(("unclear", r[1]) if r[0] == "none" else r)
        elif not rc:
            if seg is None or score < T_WEAK:
                results.append(("missing", "no datasheet line talks about this"))
            elif score >= T_QUAL:
                results.append(("comply", f"datasheet line covers the requirement's wording (score {score:.2f})"))
            else:
                results.append(("unclear", f"closest datasheet line shares some words (score {score:.2f}); a person decides"))
        if hit and not miss:
            results.append(("comply", f"datasheet cites {', '.join(hit)}"))
        elif miss:
            results.append(("missing", f"the datasheet does not cite {', '.join(miss)}"))
        status, expl = "unclear", ""
        for o in ("deviate", "missing", "unclear", "comply"):
            pick = [r for r in results if r[0] == o]
            if pick:
                status, expl = o, "; ".join(p[1] for p in pick)
                break
        if status == "missing" and any(r[0] == "comply" for r in results):
            status = "unclear"
        srcs = [spec_src] + ([source(ds_name, f"line {seg['line']}", seg["text"][:220])] if seg and status != "missing" else [])
        conf = {"comply": 0.8, "deviate": 0.8, "missing": 0.6, "unclear": 0.35}[status]
        conf = round(conf * (0.75 + 0.25 * min(1.0, score)), 2)
        if conf_cap is not None:
            conf = min(conf, conf_cap)  # text read from a PDF layout: never claim more than this
        rows.append({**base, "status": status, "confidence": conf,
                     "explanation": expl, "sources": srcs, "submittal_value": seg["text"] if seg and status != "missing" else None,
                     "align_score": round(score, 2),
                     "candidates": [{"line": c["line"], "text": c["text"][:300]} for c in cands]})
    return rows


PDF_CONF_CAP = 0.55


def run(spec_text: str, ds_texts: Any, spec_name: str = "spec", ds_name: str = "datasheet",
        vendor: Optional[str] = None, conf_cap: Optional[float] = None, llm_compare: Any = None) -> Dict[str, Any]:
    """conf_cap: ceiling on every row's confidence (callers pass PDF_CONF_CAP when the text came from a PDF).
    llm_compare: None (default, offline), True (use FOREMAN_LLM_URL) or a call_model function; see foreman.llm_compare."""
    t = Timer()
    ds_texts = [ds_texts] if isinstance(ds_texts, str) else list(ds_texts)
    rows = check(spec_text, ds_texts, spec_name, ds_name, conf_cap)
    llm_info = None
    if llm_compare:
        from . import llm_compare as lc
        rows, llm_info = lc.refine(rows, "\n".join(ds_texts), ds_name, None if llm_compare is True else llm_compare, conf_cap)
    counts = {k: sum(1 for r in rows if r["status"] == k) for k in ("comply", "deviate", "missing", "unclear")}
    # Only matched rows (comply / deviate) are individual findings. Unclear and missing rows are one grouped handoff:
    # a word-overlap matcher says "missing" far too often to list each one as a finding (see evals/results.md).
    shown = [r for r in rows if r["status"] in ("comply", "deviate")]
    handoff = [r for r in rows if r["status"] in ("unclear", "missing")]
    findings = [finding(r["req_id"], f"{r['requirement']}: {r['status']}, {r['explanation']}", r["sources"], r["confidence"],
                        r["status"], {"spec_value": r["spec_value"], "submittal_value": r["submittal_value"]}) for r in shown]
    if handoff:
        src = [s for r in handoff[:3] for s in r["sources"][:1]]
        findings.append(finding("handoff", f"{len(handoff)} requirement(s) not matched with confidence ({sum(1 for r in handoff if r['status'] == 'missing')} "
                                f"nothing found, {sum(1 for r in handoff if r['status'] == 'unclear')} unclear): a person checks them, see result.handoff",
                                src, min(r["confidence"] for r in handoff), "needs_review",
                                {"req_ids": [r["req_id"] for r in handoff]}))
    reasons = []
    if not rows:
        reasons.append("no requirement sentences found in the spec")
    if counts["unclear"]:
        reasons.append(f"{counts['unclear']} requirement(s) could not be aligned with confidence: a person should check")
    if counts["missing"]:
        reasons.append(f"{counts['missing']} requirement(s) found nothing in the datasheet (needs supplier follow-up)")
    verdict = "reject_or_resubmit" if counts["deviate"] else ("incomplete" if counts["missing"] else ("review" if counts["unclear"] else "approve"))
    confs = [r["confidence"] for r in rows] or [0.0]
    result = {"vendor": vendor, "verdict": verdict, "counts": counts, "requirements": rows,
              "declared_exceptions": [], "documents": {"spec": spec_name, "submittal": ds_name}, "method": "generic alignment",
              "confidence_cap": conf_cap, "llm_compare": llm_info,
              "handoff": [{"req_id": r["req_id"], "requirement": r["requirement"], "status": r["status"]} for r in handoff]}
    return make_envelope(AGENT, result, findings, sum(confs) / len(confs), reasons, t)
