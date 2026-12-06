"""Shared helpers: units, tokens, dates, weighted quantiles, CSV."""
from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime, timedelta
from typing import Dict, Iterable, List, Optional, Tuple

# ---------------------------------------------------------------- units
# unit -> (dimension, factor to the base unit of that dimension)
UNITS: Dict[str, Tuple[str, float]] = {
    "a": ("current", 1.0), "ka": ("current", 1000.0), "kaic": ("current", 1000.0),
    "v": ("voltage", 1.0), "kv": ("voltage", 1000.0),
    "va": ("apparent", 1.0), "kva": ("apparent", 1000.0), "mva": ("apparent", 1e6),
    "w": ("power", 1.0), "kw": ("power", 1000.0), "mw": ("power", 1e6),
    "hz": ("frequency", 1.0),
    "%": ("percent", 1.0),
    "day": ("time", 1.0), "days": ("time", 1.0), "d": ("time", 1.0),
    "week": ("time", 7.0), "weeks": ("time", 7.0), "wk": ("time", 7.0), "wks": ("time", 7.0),
    "month": ("time", 30.4375), "months": ("time", 30.4375), "mo": ("time", 30.4375),
    "mm": ("length", 1.0), "cm": ("length", 10.0), "m": ("length", 1000.0),
    "in": ("length", 25.4), "inch": ("length", 25.4), "inches": ("length", 25.4),
    "gb": ("data", 1.0), "tb": ("data", 1000.0),
    "hour": ("time", 1 / 24), "hours": ("time", 1 / 24), "hr": ("time", 1 / 24), "hrs": ("time", 1 / 24),
    "kg": ("mass", 1.0), "lb": ("mass", 0.45359237), "lbs": ("mass", 0.45359237),
}

_UNIT_ALT = "|".join(sorted((re.escape(u) for u in UNITS if u != "%"), key=len, reverse=True))
QTY_RE = re.compile(
    r"(?P<num>[-+]?\d[\d,]*(?:\.\d+)?)\s*(?:(?P<unit>" + _UNIT_ALT + r")(?![A-Za-z])|(?P<pct>%))",
    re.IGNORECASE,
)


def parse_quantity(text: str) -> Optional[Tuple[float, str, str, float]]:
    """First 'number unit' in text -> (value, unit as written, dimension, value in base unit)."""
    first = re.search(r"[-+]?\d[\d,]*(?:\.\d+)?", text or "")
    if not first:
        return None
    m = QTY_RE.match(text, first.start())  # the FIRST number must carry a known unit
    if not m:
        return None
    num = float(m.group("num").replace(",", ""))
    unit = "%" if m.group("pct") else m.group("unit")
    dim, factor = UNITS[unit.lower()]
    return num, unit, dim, num * factor


# ---------------------------------------------------------------- text tokens
_CANON = [
    (r"short[- ]?circuit|\bsccr\b|\bk?aic\b|interrupting|withstand", " shortcircuit "),
    (r"main bus ampacity|main bus rating|main bus|rated continuous current|continuous current|ampacity|ampere rating|rated current|current rating|bus rating", " ampacity "),
    (r"enclosure type|enclosure rating|enclosure|nema type", " enclosure "),
    (r"system voltage|rated voltage|operating voltage|nominal voltage", " voltage "),
    (r"lead[- ]?time|delivery time|shipping time|ship time|delivery", " leadtime "),
    (r"bus material|busbar material|bus bar material|bus conductor|bus bar|busbar", " busmaterial "),
    (r"listings?|listed to|certifications?|standards?|compliance", " listing "),
    (r"metering|meter", " metering "),
    (r"communications?|protocols?|modbus", " comms "),
    (r"\bfreight\b|shipping|transport|delivered", " freight "),
    (r"commissioning|start[- ]?up|energization|field testing", " commissioning "),
    (r"installation|erection|installed|install", " installation "),
    (r"shop drawings?|submittal drawings?|drawings?", " drawings "),
    (r"spare parts|spares", " spares "),
    (r"training", " training "),
    (r"warranty|warrant", " warranty "),
    # end-user computing vocabulary (added for the laptop example, data/charlie)
    (r"system memory|memory|\bram\b", " memory "),
    (r"storage capacity|storage|\bssd\b|hard drive", " storage "),
    (r"display size|screen size|display|screen", " display "),
    (r"processor cores?|cpu cores?|cores?", " cores "),
    (r"operating system|\bos\b", " opsys "),
]
_STOP = {
    "the", "a", "an", "of", "and", "or", "for", "to", "in", "on", "at", "by", "with", "per", "all", "any",
    "rating", "rated", "current", "minimum", "maximum", "type", "value", "requirement", "required",
    "provide", "provided", "include", "included", "including", "supply", "furnish", "furnished", "is", "are",
    "be", "shall", "will", "not", "no", "as", "from", "than", "other", "others", "by", "scope", "site",
}


def canon_text(s: str) -> str:
    t = (s or "").lower().replace("&", " and ")
    for pat, rep in _CANON:
        t = re.sub(pat, rep, t)
    return t


def stem(w: str) -> str:
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and w.endswith("es") and not w.endswith(("ses",)):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    if len(w) > 5 and w.endswith("ing"):
        return w[:-3]
    return w


def tokens(s: str, canon: bool = True, drop_stop: bool = True) -> List[str]:
    t = canon_text(s) if canon else (s or "").lower()
    out = []
    for w in re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", t):
        if drop_stop and w in _STOP:
            continue
        out.append(stem(w))
    return out


def token_score(a: Iterable[str], b: Iterable[str]) -> float:
    A, B = set(a), set(b)
    if not A or not B:
        return 0.0
    inter = len(A & B)
    cont = inter / min(len(A), len(B))
    jac = inter / len(A | B)
    return 0.7 * cont + 0.3 * jac


# ---------------------------------------------------------------- dates
def parse_date(s) -> Optional[date]:
    if isinstance(s, date) and not isinstance(s, datetime):
        return s
    if isinstance(s, datetime):
        return s.date()
    s = (s or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%m/%d/%Y", "%d %b %Y", "%b %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def iso(d: Optional[date]) -> Optional[str]:
    return d.isoformat() if d else None


def add_days(d: date, n: float) -> date:
    return d + timedelta(days=int(round(n)))


# ---------------------------------------------------------------- stats
def weighted_quantile(values: List[float], weights: List[float], q: float) -> float:
    pairs = sorted(zip(values, weights))
    total = sum(w for _, w in pairs)
    if total <= 0:
        raise ValueError("no weight")
    cum = 0.0
    prev_v = pairs[0][0]
    for v, w in pairs:
        cum += w
        if cum / total >= q:
            return v
        prev_v = v
    return prev_v


def median(xs: List[float]) -> float:
    s = sorted(xs)
    n = len(s)
    if n == 0:
        raise ValueError("empty")
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


# ---------------------------------------------------------------- csv
def read_csv_text(text: str) -> List[Dict[str, str]]:
    rows = list(csv.DictReader(io.StringIO(text.strip() + "\n")))
    return [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in rows]


def money(s: str) -> Optional[float]:
    m = re.search(r"\$?\s*([0-9][0-9,]*(?:\.\d+)?)", s or "")
    return float(m.group(1).replace(",", "")) if m else None
