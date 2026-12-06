"""Document ingestion: PDF or messy text in, Foreman's plain-text formats out.

The specialists read 'label: value' lines (specs, submittals) and a sectioned bid layout.
Real documents are not written that way: data sheets are tables with wide gaps between
columns, specs are numbered prose, quotes bury exclusions in comment lists. This module
converts them, and it never invents anything:

  * every output line is built from text that is in the source (a label and a value cut
    from the page, or a value clause cut from a sentence);
  * every output entry keeps a pointer to the source page and line plus the quoted source
    line (the "entries" list), so a finding can be traced back to the original page;
  * source lines that could not be converted are returned in "skipped" so a person can see
    what was left out.

Pipeline
  pdf_to_text()      pdftotext -layout when installed, else a small pure-Python reader
                     (Flate streams, simple fonts only; it says so when it cannot read a file)
  strip_boilerplate  drops running headers / footers / page numbers repeated across pages
  to_kv()            table rows, dot leaders, continuation lines, grouped tables, and
                     prose / bullet sentences (via ATTRIBUTES below) -> 'label: value'
  to_bid()           proposal text -> the bid layout bid_leveling reads (items, exclusions,
                     conditions, plus header facts when they are stated)

Command line:  python -m foreman ingest FILE.pdf --kind spec|datasheet|bid [--out DIR]
"""
from __future__ import annotations

import re
import shutil
import subprocess
import zlib
from typing import Any, Dict, List, Optional, Tuple

# ------------------------------------------------------------------ PDF -> text


def _pure_python_pdf_text(data: bytes) -> str:
    """Last-resort reader: inflate content streams and pull text-showing operators.

    Works for PDFs with simple (WinAnsi / standard) fonts. It does not decode CID fonts or
    ToUnicode maps and does not recover table columns, so it is a fallback, not a peer of
    pdftotext. Streams come back separated by form feeds."""
    pages: List[str] = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        raw = m.group(1)
        try:
            body = zlib.decompress(raw)
        except zlib.error:
            body = raw
        if b"BT" not in body or b"ET" not in body:
            continue
        out: List[str] = []
        for bt in re.finditer(rb"BT(.*?)ET", body, re.S):
            chunk = bt.group(1)
            for op in re.finditer(rb"\[(.*?)\]\s*TJ|\(((?:[^()\\]|\\.)*)\)\s*Tj|(T\*|Td|TD|Tm)", chunk, re.S):
                if op.group(3):
                    out.append("\n")
                    continue
                if op.group(1) is not None:
                    txt = ""
                    for lit, num in re.findall(rb"\(((?:[^()\\]|\\.)*)\)|(-?\d+(?:\.\d+)?)", op.group(1)):
                        if num:
                            if float(num) < -200:
                                txt += " "
                        else:
                            txt += lit.decode("latin-1")
                else:
                    txt = op.group(2).decode("latin-1")
                out.append(txt.replace("\\(", "(").replace("\\)", ")").replace("\\\\", "\\"))
            out.append("\n")
        text = "".join(out)
        if re.search(r"[A-Za-z]{3,}", text):
            pages.append(re.sub(r"\n{3,}", "\n\n", text))
    return "\f".join(pages)


def pdf_to_text(path: str, layout: bool = True) -> Tuple[str, str]:
    """-> (text with pages separated by form feed, method used)."""
    exe = shutil.which("pdftotext")
    if exe:
        args = [exe] + (["-layout"] if layout else []) + [path, "-"]
        try:
            r = subprocess.run(args, capture_output=True, timeout=60)
            text = r.stdout.decode("utf-8", "replace")
            if re.search(r"[A-Za-z]{3,}", text):
                return text, "pdftotext -layout" if layout else "pdftotext"
        except (subprocess.SubprocessError, OSError):
            pass
    with open(path, "rb") as fh:
        data = fh.read()
    text = _pure_python_pdf_text(data)
    return text, ("pure-python fallback" if text.strip()
                  else "none (no readable text: scanned image or unsupported font encoding)")


# ------------------------------------------------------------------ cleaning

def strip_boilerplate(text: str) -> str:
    """Remove lines that repeat on at least half the pages (running headers/footers) and bare page numbers."""
    pages = text.split("\f")
    if len(pages) >= 3:
        counts: Dict[str, int] = {}
        for p in pages:
            for ln in {re.sub(r"\d+", "#", re.sub(r"\s+", " ", l.strip())) for l in p.splitlines() if l.strip()}:
                counts[ln] = counts.get(ln, 0) + 1
        common = {k for k, c in counts.items() if c >= max(2, len(pages) / 2)}
        pages = ["\n".join(l for l in p.splitlines()
                           if re.sub(r"\d+", "#", re.sub(r"\s+", " ", l.strip())) not in common) for p in pages]
    pages = ["\n".join(l for l in p.splitlines() if not re.fullmatch(r"\s*(?:page\s+)?\d+\s*(?:of\s*\d+)?\s*", l, re.I))
             for p in pages]
    return "\f".join(pages)


# ------------------------------------------------------------------ attribute vocabulary
# (label, pattern for the sentence that mentions it, pattern for the value clause).
# A value clause is cut verbatim from the sentence, never composed from outside text.
_NUM = r"\d[\d,]*(?:\.\d+)?"
_GE = r"(?:not less than|no less than|at least|minimum(?: of)?|min\.?|greater than or equal to)"
_LE = r"(?:not more than|no more than|not to exceed|maximum(?: of)?|max\.?|less than|up to)"

ATTRIBUTES: List[Tuple[str, str, str]] = [
    ("Short-circuit rating", r"short[- ]?circuit|\bsccr\b|bus bracing|bracing|interrupt|withstand|\bAIC\b|\bkAIC\b|fault current",
     rf"(?:{_GE}\s+)?{_NUM}\s*(?:kAIC|kA)\b(?:\s+(?:at|@)\s+{_NUM}\s*V)?"),
    ("Bus material", r"\bbus(?:bar|sing)?\b|\bbuses\b|\bconductors?\b",
     r"\b(?:copper|aluminum|aluminium)\b"),
    ("Bus plating", r"\bbus(?:bar|sing)?\b|\bbuses\b|plated|plating",
     r"\b(?:silver|tin)[- ]+plated\b|\bbare\b"),
    ("Bus current density", r"current density|per sq", rf"{_NUM}\s*A\s*(?:/|per)\s*(?:sq\.?\s*)?in\w*\.?"),
    ("Main bus ampacity", r"main[- ]bus|bus (?:rating|ampacity)|ampacity|continuous current",
     rf"(?:{_GE}\s+)?{_NUM}\s*A(?:mps?)?\s+(?:to|-)\s+{_NUM}\s*A\b|(?:{_GE}\s+)?{_NUM}\s*A(?:mps?)?\b"),
    ("Enclosure type", r"enclosure|nema(?: type)?\s*(?:1|3R|3|4X?|12)\b|type\s*(?:1|3R)\b",
     r"(?:NEMA\s*)?Type\s*\d{1,2}[A-Z]?\b(?:\s*(?:or|and|/)\s*(?:Type\s*)?\d{1,2}[A-Z]?\b)*|NEMA\s*(?:1|2|3R?|3S|4X?|5|6P?|12K?|13)\b(?:\s*(?:or|and|/)\s*(?:NEMA\s*)?(?:1|2|3R?|3S|4X?|5|6P?|12K?|13)\b)*"),
    ("System voltage", r"(?:system|nominal|rated|operating|supply)\s+voltage|\d{3,4}\s*Y?\s*/\s*\d{3}|three[- ]phase|\d\s*phase|\brated\s+\d{3}\s*V|\d{3}\s*Vac",
     r"\d{3,4}Y?\s*/\s*\d{3}\s*V?(?:ac)?|\b(?:208|240|277|380|400|480|600)\s*(?:V|volts?|Vac)\b"),
    ("Frequency", r"\bhz\b|hertz|frequency", rf"{_NUM}\s*Hz"),
    ("Warranty", r"warrant",
     r"(?:(?:one|two|three|four|five|six|seven|eight|nine|ten)(?:\s*\(\d+\))?|\d+)[- ](?:year|yr|month|mo)s?\b(?:[^.;]{0,60}?(?:Beneficial Occupancy|energization|shipment|installation|start-?up|acceptance|substantial completion))?"),
    ("Sound level", r"sound|noise|\bdBA?\b|decibel", rf"(?:{_LE}\s+)?{_NUM}\s*dBA?(?:\s+or\s+(?:less|lower|below))?"),
    ("Listing / standard", r"\bUL\s*\d|\bNEMA\s*PB|listed|\bANSI\b|\bIEEE\b",
     r"UL\s*\d{2,4}(?![\d.]|\s*k)[A-Z]?|NEMA\s*(?:Standards?\s*(?:Publication\s*)?)?PB[- ]?\s*\d(?:\.\d)?|ANSI\s*C?\d+(?:\.\d+)*|IEEE\s*C?\d+(?:\.\d+)*"),
    ("Engine speed", r"\brpm\b|engine speed", rf"(?:{_LE}\s+)?{_NUM}\s*rpm"),
    ("Fuel", r"\bfuel\b|diesel", r"diesel|natural gas|propane|Grade\s*DF-?\d"),
    ("Emissions", r"\bEPA\b|tier\s*\d|emission", r"EPA\s+Tier\s*\d(?:\s*Final)?|Tier\s*\d(?:\s*Final)?"),
    ("Voltage regulation", r"voltage regulation|steady-state voltage|voltage (?:operational )?band",
     rf"(?:\u00b1|\+/-|plus or minus)\s*{_NUM}\s*%|{_NUM}\s*(?:percent|%)(?:\s+of\s+rated)?"),
    ("Excitation", r"excitation|\bPMG\b|permanent magnet", r"permanent magnet[^.;,]{0,25}|\bPMG\b"),
    ("Power output", r"\bkW\b|power output", rf"{_NUM}\s*kW(?:\s*,?\s*{_NUM}\s*kVA)?"),
    ("Mimic bus", r"mimic", r"mimic bus"),
    ("Communications", r"modbus|bacnet|communicat|ethernet", r"modbus(?:\s*(?:tcp|rtu))?|bacnet(?:/ip)?|ethernet"),
]
# label patterns: a source label that names one of the attributes is rewritten to the canonical label
# (original label kept in entry["source_label"])
LABEL_ALIASES = {
    "Short-circuit rating": r"short[- ]?circuit|sccr|interrupt|\bAIC\b|bracing|withstand",
    "Bus plating": r"plating",
    "Bus material": r"bus(?:bar)?\s*(?:material|conductor)|bus conductors?|^(?:main |phase.{0,12})?bus(?:es)? material|phase.{0,20}bus material",
    "Main bus ampacity": r"main[- ]?bus.{0,20}(?:continuous|rating|ampac|current)|(?:^|\s)amperage|bus ampacity|continuous current|ampere rating|main amperage",
    "Enclosure type": r"^(?:\w+ )?enclosures?(?: type| rating)?$|nema type|enclosure type",
    "System voltage": r"(?:system|rated|nominal|operating).{0,12}voltage|^voltage$",
    "Frequency": r"^frequency",
    "Warranty": r"warrant",
    "Sound level": r"sound|noise",
    "Listing / standard": r"^standards?|listing|listed|certif|compliance",
    "Engine speed": r"engine speed|rated speed|\brpm\b",
    "Fuel": r"^fuel(?: type)?$|^fuel$",
    "Emissions": r"emission|\bEPA\b",
    "Voltage regulation": r"voltage regulation|steady-state voltage|voltage.{0,12}(?:band|stability)",
    "Excitation": r"excitation",
    "Power output": r"power output|standby (?:power )?rating|prime (?:power )?rating|\bkW\b",
    "Mimic bus": r"mimic",
    "Communications": r"communicat|protocol",
}
_LABEL_C = {k: re.compile(v, re.I) for k, v in LABEL_ALIASES.items()}


def _canon_label(label: str) -> Optional[str]:
    for name, rx in _LABEL_C.items():
        if rx.search(label):
            return name
    return None


_NORM_SUBS = [(re.compile(r"NEMA\s*(?:Standards?\s*(?:Publication\s*)?)?PB[- ]?\s*(\d)", re.I), r"NEMA PB \1"),
              (re.compile(r"\bCU\b"), "copper"), (re.compile(r"\bAL\b"), "aluminum"),
              (re.compile(r"silver-\s+plated", re.I), "silver-plated")]


_SLASH_V = re.compile(r"\b(\d{3,4})\s*Y?\s*/\s*(\d{3})\s*(?:V(?:ac|AC)?)?", re.I)


def _norm_value(v: str) -> str:
    for rx, rep in _NORM_SUBS:
        v = rx.sub(rep, v)
    return _SLASH_V.sub(lambda m: f"{m.group(1)}/{m.group(2)} V", v)


PRESENCE = {"Mimic bus"}
_ATTR_C = [(lab, re.compile(sent, re.I), re.compile(val, re.I)) for lab, sent, val in ATTRIBUTES]

_GE_RE = re.compile(rf"({_GE})\s*(?:of\s+)?$", re.I)
_LE_RE = re.compile(rf"({_LE})\s*(?:of\s+)?$", re.I)


# ------------------------------------------------------------------ helpers

class Line:
    __slots__ = ("page", "num", "raw", "indent")

    def __init__(self, page: int, num: int, raw: str):
        self.page, self.num, self.raw = page, num, raw.rstrip()
        self.indent = len(raw) - len(raw.lstrip(" "))


def _lines(text: str) -> List[Line]:
    out = []
    for pi, page in enumerate(text.split("\f"), start=1):
        for li, raw in enumerate(page.replace("\t", "    ").splitlines(), start=1):
            if raw.strip():
                out.append(Line(pi, li, raw))
    return out


_GAP = re.compile(r"\s{2,}")
_ENUM = re.compile(r"^\s*(?:[A-Z]|\d{1,2}|[a-z])\.\s+|^\s*\d+\.\d+(?:\.\d+)*\s+|^\s*[\u2022\u25cf\u25aa\-\*]\s+")


def _is_label(s: str) -> bool:
    s = s.strip()
    return 2 <= len(s) <= 48 and not s.endswith((".", ",", ";")) and re.match(r"[A-Za-z(]", s) is not None and len(s.split()) <= 7


def _emit(out, label, value, ln: Line, how: str):
    out.append({"label": label.strip(" :-"), "value": re.sub(r"\s+", " ", value).strip(), "page": ln.page,
                "line": ln.num, "quote": ln.raw.strip(), "how": how})


def _all_values(label: str, text: str, vre: re.Pattern) -> Optional[str]:
    """System voltage: every slash-style voltage in the text joined with ' or ' (else the first plain voltage)."""
    if label == "System voltage":
        slash = [_norm_value(m.group(0)) for m in re.finditer(r"\d{3,4}\s*Y?\s*/\s*\d{3}\s*V?(?:ac)?", text, re.I)]
        if slash:
            out = []
            for x in slash:
                if x not in out:
                    out.append(x)
            return " or ".join(out)
    return None


def _prose_value(label: str, sentence: str, vre: re.Pattern) -> Optional[str]:
    multi = _all_values(label, sentence, vre)
    if multi:
        return multi
    """Cut the value clause for one attribute out of a sentence; keep a leading minimum / maximum word."""
    m = vre.search(sentence)
    if not m:
        return None
    val = m.group(0).strip()
    pre = sentence[:m.start()]
    if not re.match(rf"(?:{_GE}|{_LE})\b", val, re.I):
        if _GE_RE.search(pre):
            val = "minimum " + val
        elif _LE_RE.search(pre):
            val = "maximum " + val
    return val


# ------------------------------------------------------------------ to_kv

def to_kv(text: str, kind: str = "datasheet") -> Dict[str, Any]:
    """Convert layout text into 'label: value' lines.

    kind 'spec' only reads sentences that state a requirement (shall / provide / minimum ...).
    Returns {"text", "entries", "skipped", "report"}; entries carry page, line and the quoted source line."""
    if kind == "spec":
        text = re.sub(r"\]\s*\[", " or ", text)                       # guide-spec choices [A] [B]
        text = re.sub(r"\[\s*Note:[^\]]*\]", "", text, flags=re.I)       # drafting notes are not requirements
    lines = _lines(strip_boilerplate(text))
    entries: List[Dict[str, Any]] = []
    consumed = set()
    group = None
    label_col = None
    last_idx = None
    last_val_col = None

    for i, ln in enumerate(lines):
        if i in consumed:
            continue
        s = ln.raw.strip()
        # 1. explicit 'Label: value' (wrapped continuation lines with a deeper indent are part of the value)
        m = re.match(r"^(?:[A-Z]\.\s+|\d+(?:\.\d+)*\.?\s+)?([A-Za-z][A-Za-z0-9 /&()\-,.']{1,60}?)\s*:\s+(\S.*)$", s)
        if m and not re.match(r"^(?:note|e\.g|i\.e)", m.group(1), re.I) and len(m.group(1).split()) <= 8:
            _emit(entries, m.group(1), m.group(2), ln, "label:value")
            j = i + 1
            while j < len(lines) and j <= i + 4 and lines[j].page == ln.page and lines[j].indent > ln.indent \
                    and not _ENUM.match(lines[j].raw) and not re.match(r"^\S[^:]{1,40}:\s", lines[j].raw.strip()):
                entries[-1]["value"] = (entries[-1]["value"] + " " + lines[j].raw.strip()).strip()
                consumed.add(j); j += 1
            consumed.add(i); last_idx = len(entries) - 1; last_val_col = None
            continue
        # 2. dot leader
        m = re.match(r"^(.{3,60}?)\s*\.{3,}\s*(\S.*)$", s)
        if m and _is_label(m.group(1)):
            _emit(entries, m.group(1), m.group(2), ln, "dot-leader")
            consumed.add(i); last_idx = len(entries) - 1; last_val_col = None
            continue
        # 3. column gap
        parts = _GAP.split(s)
        if len(parts) >= 3 and parts[0].isupper() and len(parts[0]) <= 14 and _is_label(parts[1]):
            group = parts[0].title()
            start = ln.indent + len(parts[0])
            label_col = ln.raw.index(parts[1], start)
            _emit(entries, parts[1] if parts[1].lower().startswith(group.lower()) else f"{group} {parts[1]}",
                  " ".join(parts[2:]), ln, "table-grouped")
            consumed.add(i); last_idx = len(entries) - 1
            last_val_col = ln.raw.index(parts[2], label_col)
            continue
        if 2 <= len(parts) <= 4 and _is_label(parts[0]) and not _ENUM.match(s) and all(len(p) < 60 for p in parts[1:]):
            lab = parts[0]
            if group and label_col is not None and abs(ln.indent - label_col) <= 1 and not lab.isupper() \
                    and not lab.lower().startswith(group.lower()):
                lab = f"{group} {lab}"
            else:
                group = None
            _emit(entries, lab, " ".join(parts[1:]), ln, "table-row")
            consumed.add(i); last_idx = len(entries) - 1
            last_val_col = ln.raw.index(parts[1], ln.indent + len(parts[0]))
            continue
        # 4. continuation of the previous table row (a value-column line with no label)
        if (last_idx is not None and last_val_col is not None and len(parts) == 1 and abs(ln.indent - last_val_col) <= 2
                and entries[last_idx]["page"] == ln.page and ln.num - entries[last_idx]["line"] <= 3):
            entries[last_idx]["value"] = (entries[last_idx]["value"] + " " + s).strip()
            entries[last_idx]["how"] += "+continued"
            consumed.add(i)
            continue
        last_idx = None

    # 4b. canonical labels: rewrite a source label that names a known attribute, cut the value clause
    canon_entries: List[Dict[str, Any]] = []
    unchecked: List[Dict[str, Any]] = []
    vre_by = {lab: vre for lab, _s, vre in _ATTR_C}
    for e in entries:
        c = _canon_label(e["label"]) if len(e["label"].split()) <= 4 else None
        if not c:
            (unchecked if kind == "spec" else canon_entries).append(e)
            continue
        val = _norm_value(e["value"])
        if kind == "spec" and re.search(r"<[^>]*>|_{3,}", val):
            unchecked.append(dict(e, why="placeholder in guide spec, not filled in"))
            continue
        m = vre_by[c].search(val) if c in vre_by else None
        if kind == "spec" and not m and c not in PRESENCE:
            unchecked.append(dict(e, why="no checkable value in the requirement text"))
            continue
        clause = "required" if (c in PRESENCE and not m) else (val if not m else _prose_value(c, val, vre_by[c]) or val)
        if c in PRESENCE:
            clause = "required" if kind == "spec" else clause
        if c == "Bus material" and m:
            clause = m.group(0)
        e2 = dict(e, label=c, value=clause, source_label=e["label"])
        canon_entries.append(e2)
        if c == "Bus material":
            pm = vre_by["Bus plating"].search(val)
            if pm:
                canon_entries.append(dict(e, label="Bus plating", value=pm.group(0), source_label=e["label"]))
    entries = canon_entries

    # 5. prose and bullets: join wrapped lines into statements, then cut attribute clauses
    prose: List[Tuple[str, Line]] = []
    buf, first = "", None
    for i, ln in enumerate(lines):
        if i in consumed:
            if buf:
                prose.append((buf, first)); buf, first = "", None
            continue
        s = ln.raw.strip()
        if buf and (_ENUM.match(ln.raw) or buf.rstrip().endswith((".", ":"))):
            prose.append((buf, first)); buf, first = "", None
        if not buf:
            first = ln
        buf = (buf + " " + s).strip()
    if buf:
        prose.append((buf, first))

    seen = set()
    for sent, ln in prose:
        body = _ENUM.sub("", sent, count=1)
        if kind == "spec" and not re.search(r"\b(shall|must|provide|furnish|rated|required|minimum|not less|not more|maximum|comply|acceptable)\b", body, re.I):
            continue
        for sub in re.split(r"(?<=[.;])\s+(?=[A-Z0-9])", body):
            for label, sre, vre in _ATTR_C:
                if not sre.search(sub):
                    continue
                val = _prose_value(label, sub, vre)
                if not val or (label, val.lower()) in seen:
                    continue
                seen.add((label, val.lower()))
                _emit(entries, label, _norm_value(val), ln, "prose-attribute")

    skipped = [l.raw.strip() for i, l in enumerate(lines) if i not in consumed]
    text_out = "\n".join(f"{e['label']}: {e['value']}" for e in entries)
    report = {"kind": kind, "source_lines": len(lines), "entries": len(entries),
              "by_rule": {r: sum(1 for e in entries if e["how"].startswith(r)) for r in
                          ("label:value", "dot-leader", "table-row", "table-grouped", "prose-attribute")}}
    entries = finalize(entries, merge=(kind != "spec"))
    text_out = "\n".join(f"{e['label']}: {e['value']}" for e in entries)
    report["entries"] = len(entries)
    report["not_checkable_spec_lines"] = len(unchecked)
    return {"text": text_out + "\n", "entries": entries, "skipped": skipped, "unchecked": unchecked, "report": report}


# ------------------------------------------------------------------ pairing for spec_compliance

CANONICAL = {lab for lab, _s, _v in ATTRIBUTES}
LIST_VALUED = {"Listing / standard", "Communications"}  # a sheet lists several; absence means 'not stated'
SOFT = {"System voltage"}                              # ranges and ratings: a person decides when it is not an exact match
_MERGE = LIST_VALUED | SOFT


def _tok_key(v: str) -> frozenset:
    return frozenset(t for t in re.findall(r"\d+(?:\.\d+)?|[a-z]+", v.lower().replace("kaic", "ka")) if t not in
                     {"nema", "type", "and", "or", "the", "v", "vac", "a"})


def finalize(entries: List[Dict[str, Any]], merge: bool) -> List[Dict[str, Any]]:
    """Drop repeats (same label, same words after unit clean-up). For a datasheet, merge the list-valued labels
    into one line so 'UL 891' and 'NEMA PB 2' sit together as the sheet's list of standards."""
    out: List[Dict[str, Any]] = []
    for e in entries:
        if e["label"] not in CANONICAL:
            out.append(e)
            continue
        dup = next((o for o in out if o["label"] == e["label"] and _tok_key(o["value"]) == _tok_key(e["value"])), None)
        if dup:
            continue
        if merge and e["label"] in _MERGE:
            tgt = next((o for o in out if o["label"] == e["label"]), None)
            if tgt:
                tgt["value"] += "; " + e["value"]
                tgt["quote"] += " | " + e["quote"]
                continue
        out.append(dict(e))
    return out


def _read_text(p: str) -> str:
    with open(p, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def check_documents_generic(spec_path: str, datasheet_path: str, vendor: Optional[str] = None, llm_compare: Any = None) -> Dict[str, Any]:
    """Any product category: no vocabulary. Sentence-level alignment with numeric-with-units comparison (foreman.align)."""
    from . import align
    sp = ingest_file(spec_path, "spec")
    ds_raw = [pdf_to_text(datasheet_path, layout=True)[0], pdf_to_text(datasheet_path, layout=False)[0]] \
        if datasheet_path.lower().endswith(".pdf") else [_read_text(datasheet_path)]
    spec_raw = sp.get("raw", "")
    pdf_in = spec_path.lower().endswith('.pdf') or datasheet_path.lower().endswith('.pdf')
    env = align.run(spec_raw, ds_raw, spec_path, datasheet_path, vendor, conf_cap=align.PDF_CONF_CAP if pdf_in else None, llm_compare=llm_compare)
    env["ingest"] = {"spec": {"method": sp.get("method")}, "datasheet": {"method": "pdftotext layout + reading order"}}
    return env


def check_documents(spec_path: str, datasheet_path: str, vendor: Optional[str] = None) -> Dict[str, Any]:
    """PDF/text spec + PDF/text datasheet -> a normal spec_compliance envelope, plus the ingestion reports.
    Requirements whose label comes from the fixed vocabulary are compared only with datasheet lines of the same label."""
    from . import spec_compliance
    sp = ingest_file(spec_path, "spec")
    ds = ingest_file(datasheet_path, "datasheet")
    env = spec_compliance.run(sp["text"], ds["text"], spec_path, datasheet_path, vendor,
                              canonical=CANONICAL, list_valued=LIST_VALUED, soft=SOFT,
                              mentioned=mention_checker(ds.get("raw", "")))
    env["ingest"] = {"spec": {"method": sp.get("method"), **sp.get("report", {})},
                     "datasheet": {"method": ds.get("method"), **ds.get("report", {})}}
    return env


# ------------------------------------------------------------------ bids

_EXCL = re.compile(r"\bexclu\w+|\bnot (?:include[ds]?|provided)\b|\bdoes not (?:include|cover)\b|\bdo not include\b|"
                   r"\bby others\b|\bby (?:the )?(?:owner|customer|buyer)\b|\bresponsib\w+ of (?:the )?(?:customer|owner|buyer)\b", re.I)
_COND = re.compile(r"escalat|surcharge|subject to change|valid|liquidated|back ?charge|cancell?ation|lead time|shipment|"
                   r"allocation|storage|retention|\btax|freight|\bF\.?O\.?B\b|warrant|payment|net \d+|commodity|spot price|"
                   r"after (?:receipt|approval|submittal)|\bARO\b|\bADA\b", re.I)


# Unpriced scope statements ("Freight to job site", "Startup by factory technician"). A priced line is not the only way a quote
# says something is included. Used only when the statement has no negation and is not an exclusion; nothing gets a price.
_POS_SCOPE = re.compile(r"\bfreight\b[^.]{0,40}\b(?:job ?site|site|destination)\b|\bdeliver\w*\b[^.]{0,30}\b(?:job ?site|site)\b|"
                        r"\boff-?load\w*|\bcrane\b|\brigging\b|\binstall(?:ation|ing|ed)?\b|\bstart-?\s?up\b|\bcommissioning\b|"
                        r"\btraining\b|\bpermits?\b", re.I)
_NEG = re.compile(r"\b(?:not|no|nor|without|excl\w*|others?|except|unless|additional|extra|if required|optional|cost)\b", re.I)


def _statements(text: str) -> List[Tuple[str, Line]]:
    out: List[Tuple[str, Line]] = []
    buf, first = "", None
    for ln in _lines(strip_boilerplate(text)):
        s = ln.raw.strip()
        new = bool(re.match(r"^(?:\d+[.)]\s+|[a-z][.)]\s+|[\u2022\u25cf\u25aa\-\*]\s+|[A-Z][A-Za-z /]{2,30}:\s)", s)) \
            or (ln.indent >= 0 and len(_GAP.split(s)) >= 2 and len(s.split()) <= 14)
        if buf and (new or buf.endswith((".", ":"))):
            out.append((buf, first)); buf, first = "", None
        if not buf:
            first = ln
        buf = (buf + " " + s).strip()
    if buf:
        out.append((buf, first))
    return out


def to_bid(text: str, vendor: Optional[str] = None, unpriced: bool = True) -> Dict[str, Any]:
    """Proposal text -> the bid layout bid_leveling.parse_bid reads.

    Exclusions: any statement that says excluded / not included / by others / does not include.
    Qualifications: statements about validity, payment, escalation, freight, taxes, warranty, lead time.
    Items: statements that carry a dollar amount and are not totals or tax. Nothing is summed or inferred."""
    items, exclusions, conditions, seen = [], [], [], set()
    for stmt, ln in _statements(text):
        s = re.sub(r"\s+", " ", _ENUM.sub("", stmt, count=1)).strip()
        if len(s) < 8 or s in seen:
            continue
        seen.add(s)
        # a price line that says "taxes excluded" is a pricing basis, not a scope exclusion
        s_chk = re.sub(r"\b(?:sales )?tax(?:es)?\s+(?:are\s+)?(?:excluded|not included)|(?:excluding|excludes?|exclusive of)\s+(?:sales )?tax(?:es)?",
                       "", s, flags=re.I)
        if _EXCL.search(s_chk):
            exclusions.append(f"- {s}")
        elif _COND.search(s):
            conditions.append(f"- {s}")
        m = re.match(r"^(?:(\d+)\s+)?(.{4,70}?)[\s:]+\$\s*([0-9][0-9,]*(?:\.\d+)?)\b", s)
        if m and not re.search(r"total|tax|sub-?total|escalat", s, re.I):
            items.append(f"- {m.group(2).strip(' .:')} | {m.group(1) or 1} | ${m.group(3)}")
        elif unpriced and not _EXCL.search(s_chk) and not _NEG.search(s) and _POS_SCOPE.search(s) and len(s) <= 160:
            items.append(f"- {s.strip(' .:')} | 1 |")
    head = []
    if vendor:
        head.append(f"Vendor: {vendor}")
    m = re.search(r"valid(?:ity)?\s*(?:for|of|:)?\s*(\d+)\s*days?|valid for (\d+) days", text, re.I)
    if m:
        head.append(f"Validity: {m.group(1) or m.group(2)} days")
    out = ["PROPOSAL (ingested from document text)"] + head
    if items:
        out += ["", "SCOPE INCLUDED"] + items
    if exclusions:
        out += ["", "EXCLUSIONS"] + exclusions
    if conditions:
        out += ["", "QUALIFICATIONS"] + conditions
    return {"text": "\n".join(out) + "\n", "exclusions": len(exclusions), "conditions": len(conditions), "items": len(items)}


# ------------------------------------------------------------------ top level

def ingest_file(path: str, kind: str = "datasheet", vendor: Optional[str] = None) -> Dict[str, Any]:
    """PDF or text file -> normalised text plus a report. kind: spec | datasheet | bid."""
    if path.lower().endswith(".pdf"):
        raw, method = pdf_to_text(path, layout=True)
    else:
        with open(path, encoding="utf-8", errors="replace") as fh:
            raw, method = fh.read(), "plain text"
    if not raw.strip():
        return {"text": "", "method": method, "kind": kind,
                "report": {"warning": "no text could be extracted (scanned or unsupported PDF); hand to a person"}}
    if kind == "bid":
        res = to_bid(raw, vendor)
        res["report"] = {"kind": "bid", "exclusions": res["exclusions"], "conditions": res["conditions"], "items": res["items"]}
    else:
        res = to_kv(raw, kind)
        if kind == "datasheet" and path.lower().endswith(".pdf"):
            # two-column feature lists scramble in layout mode: read the same file in reading order
            # and add only the attribute clauses cut from its sentences
            raw2, _ = pdf_to_text(path, layout=False)
            have = {(e["label"], e["value"].lower()) for e in res["entries"]}
            for e in to_kv(raw2, "datasheet")["entries"]:
                if e["how"].startswith("prose") and (e["label"], e["value"].lower()) not in have:
                    e = dict(e, how="prose-attribute (reading order)")
                    res["entries"].append(e)
            res["entries"] = finalize(res["entries"], merge=True)
            res["text"] = "\n".join(f"{e['label']}: {e['value']}" for e in res["entries"]) + "\n"
    res["method"] = method
    res["kind"] = kind
    res["raw"] = raw
    if kind != "bid" and not path.lower().endswith(".pdf"):
        # the vocabulary path drops lines it cannot turn into 'label: value'; say which ones instead of hiding them
        have = res.get("text", "").lower()
        lost = []
        for i, t in enumerate(raw.splitlines(), start=1):
            toks = re.findall(r"\d+(?:\.\d+)?|[A-Za-z]{4,}", t.lower())
            if t.strip() and toks and not all(w in have for w in toks):
                lost.append({"line": i, "text": t.strip()})
        res.setdefault("report", {})["not_converted_lines"] = lost[:50]
        if lost:
            res["report"]["warning"] = f"{len(lost)} line(s) were not converted to 'label: value' and are not in `text`; see raw_text"
    return res


def mention_checker(raw_text: str):
    """mentioned(label): does the raw document text talk about this attribute anywhere?"""
    sre = {lab: rx for lab, rx, _v in _ATTR_C}

    def mentioned(label: str) -> bool:
        rx = sre.get(label)
        return bool(rx and rx.search(raw_text))
    return mentioned
