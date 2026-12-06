"""Vendor pre-qualification specialist.

Turns a vendor dossier (evidence the buyer collected: licence, safety record, insurance,
financials, litigation, each with its source) into a scorecard: pass / flag / fail per
criterion and overall. A criterion with no evidence is "unknown", never assumed good.
Policy thresholds are an input, so a buyer can tighten or relax them.

Dossier JSON:
{
 "vendor": "Name",
 "license":   {"value": {"number": "...", "expiry": "YYYY-MM-DD"}, "source": {"doc","locator","quote"}},
 "emr":       {"value": 0.92, "year": 2025, "source": {...}},
 "insurance": {"value": {"general_liability_usd": 5000000}, "source": {...}},
 "years_in_business": {"value": 18, "source": {...}},
 "current_ratio": {"value": 1.6, "source": {...}},
 "litigation": {"value": [{"case": "...", "status": "open|closed"}], "source": {...}}
}
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any, Dict, List, Optional

from .common import iso, parse_date
from .schema import Timer, finding, make_envelope, source

AGENT = "vendor_prequal"

DEFAULT_POLICY = {
    "emr_flag": 1.0, "emr_fail": 1.25,
    "min_general_liability_usd": 2_000_000,
    "license_buffer_days": 90,
    "min_years_in_business": 5,
    "current_ratio_flag": 1.2, "current_ratio_fail": 1.0,
    "open_litigation_flag": 1,
}


def _src(field: Dict[str, Any], fallback_doc: str) -> Optional[Dict[str, Any]]:
    s = (field or {}).get("source")
    if not s or not s.get("doc") or not s.get("locator"):
        return None
    return source(s["doc"], s["locator"], s.get("quote"), s.get("url"))


def run(dossier: Dict[str, Any], as_of: str, policy: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    t = Timer()
    P = {**DEFAULT_POLICY, **(policy or {})}
    ao = parse_date(as_of)
    vendor = dossier.get("vendor", "unknown vendor")
    doc = f"dossier:{vendor}"
    crit: List[Dict[str, Any]] = []
    findings: List[Dict[str, Any]] = []

    def add(cid: str, name: str, status: str, text: str, field: Optional[Dict[str, Any]]):
        src = _src(field, doc) if field else None
        crit.append({"id": cid, "criterion": name, "status": status, "detail": text, "source": src})
        if status == "unknown":
            findings.append(finding(cid, f"{name}: no evidence supplied for {vendor}",
                                    [source(doc, "dossier", "field absent")], 0.9, "unknown"))
        elif src:
            findings.append(finding(cid, f"{name}: {text}", [src], 0.9, status))
        else:
            findings.append(finding(cid, f"{name}: {text}", [], 0.0, status))  # withheld by schema, forces handoff

    lic = dossier.get("license")
    if not lic or not lic.get("value"):
        add("LICENSE", "Contractor licence", "unknown", "", None)
    else:
        exp = parse_date(lic["value"].get("expiry"))
        if not exp:
            add("LICENSE", "Contractor licence", "unknown", "expiry date unreadable", lic)
        elif exp < ao:
            add("LICENSE", "Contractor licence", "fail", f"licence {lic['value'].get('number')} expired {iso(exp)}", lic)
        elif exp < ao + timedelta(days=P["license_buffer_days"]):
            add("LICENSE", "Contractor licence", "flag", f"licence expires {iso(exp)}, inside the {P['license_buffer_days']}-day buffer", lic)
        else:
            add("LICENSE", "Contractor licence", "pass", f"valid until {iso(exp)}", lic)

    emr = dossier.get("emr")
    if not emr or emr.get("value") is None:
        add("SAFETY_EMR", "Safety record (EMR)", "unknown", "", None)
    else:
        v = float(emr["value"])
        st = "fail" if v >= P["emr_fail"] else ("flag" if v > P["emr_flag"] else "pass")
        add("SAFETY_EMR", "Safety record (EMR)", st, f"EMR {v:g} ({emr.get('year', 'year not stated')}); flag above {P['emr_flag']:g}, fail at {P['emr_fail']:g}", emr)

    ins = dossier.get("insurance")
    if not ins or not ins.get("value") or ins["value"].get("general_liability_usd") is None:
        add("INSURANCE", "General liability insurance", "unknown", "", None)
    else:
        gl = float(ins["value"]["general_liability_usd"])
        st = "pass" if gl >= P["min_general_liability_usd"] else "fail"
        add("INSURANCE", "General liability insurance", st, f"${gl:,.0f} cover vs required ${P['min_general_liability_usd']:,.0f}", ins)

    yb = dossier.get("years_in_business")
    if not yb or yb.get("value") is None:
        add("TENURE", "Years in business", "unknown", "", None)
    else:
        v = float(yb["value"])
        add("TENURE", "Years in business", "pass" if v >= P["min_years_in_business"] else "flag",
            f"{v:g} years (minimum {P['min_years_in_business']})", yb)

    cr = dossier.get("current_ratio")
    if not cr or cr.get("value") is None:
        add("FINANCIAL", "Financial strength (current ratio)", "unknown", "", None)
    else:
        v = float(cr["value"])
        st = "fail" if v < P["current_ratio_fail"] else ("flag" if v < P["current_ratio_flag"] else "pass")
        add("FINANCIAL", "Financial strength (current ratio)", st, f"current ratio {v:g}", cr)

    lit = dossier.get("litigation")
    if lit is None or lit.get("value") is None:
        add("LITIGATION", "Open litigation", "unknown", "", None)
    else:
        open_cases = [c for c in lit["value"] if str(c.get("status", "")).lower() == "open"]
        st = "flag" if len(open_cases) >= P["open_litigation_flag"] else "pass"
        txt = (f"{len(open_cases)} open case(s): " + "; ".join(c.get("case", "?") for c in open_cases)) if open_cases else "no open cases"
        add("LITIGATION", "Open litigation", st, txt, lit)

    statuses = [c["status"] for c in crit]
    overall = "fail" if "fail" in statuses else ("flag" if ("flag" in statuses or "unknown" in statuses) else "pass")
    reasons = []
    unknown = [c["criterion"] for c in crit if c["status"] == "unknown"]
    if unknown:
        reasons.append(f"{vendor}: no evidence for {', '.join(unknown)}")
    if overall == "fail":
        reasons.append(f"{vendor} fails pre-qualification: a person must confirm before excluding them")
    nosrc = [c["criterion"] for c in crit if c["status"] != "unknown" and not c["source"]]
    result = {"vendor": vendor, "as_of": as_of, "overall": overall, "criteria": crit, "policy": P}
    conf = 0.9 - 0.15 * len(unknown) - (0.3 if nosrc else 0)
    return make_envelope(AGENT, result, findings, max(conf, 0.1), reasons if (unknown or overall == "fail" or nosrc) else [], t)
