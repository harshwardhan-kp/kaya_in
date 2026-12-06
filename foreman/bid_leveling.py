"""Bid leveling specialist.

Bids for one package rarely cover the same things. This agent:
  1. parses each bid proposal (plain text sections: included items, exclusions, qualifications),
  2. maps every bid onto one common scope list,
  3. finds scope that is excluded or silently not addressed (hidden gaps),
  4. prices each gap ONLY from other bids' own prices for that scope item (never invented),
  5. flags risky conditions (escalation, short validity, heavy down payment, freight, ...),
  6. recommends an award with reasons, or hands off when the call is too close or unpriceable.

Bid text format (see data/alpha/bids/*.txt):
    Vendor: Name
    Validity: 30 days
    SCOPE INCLUDED          (lines: description | qty | amount)
    EXCLUSIONS              (one per line)
    QUALIFICATIONS          (one per line)
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from .common import add_days, iso, median, money, parse_date, parse_quantity, token_score, tokens
from .schema import Timer, finding, make_envelope, source

AGENT = "bid_leveling"

_SECTION = [
    ("items", re.compile(r"^(scope included|included scope|scope of supply|price schedule|schedule of values|base bid|items?)\b", re.I)),
    ("exclusions", re.compile(r"^(exclusions?|not included|excluded)\b", re.I)),
    ("conditions", re.compile(r"^(qualifications?|conditions?|clarifications?|terms|assumptions)\b", re.I)),
]


def _heading(line: str) -> Optional[str]:
    s = line.strip().rstrip(":").strip()
    if not s or "|" in s or len(s) > 40:
        return None
    for name, pat in _SECTION:
        if pat.match(s):
            return name
    return None


def parse_bid(text: str, doc: str, vendor_hint: Optional[str] = None) -> Dict[str, Any]:
    bid: Dict[str, Any] = {"doc": doc, "vendor": vendor_hint, "items": [], "exclusions": [], "conditions": [],
                           "stated_total": None, "validity_days": None, "lead_weeks": None, "date": None,
                           "payment_upfront_pct": None, "freight": None}
    section = None
    for i, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        h = _heading(line)
        if h:
            section = h
            continue
        body = re.sub(r"^[-*•]\s*", "", line)
        low = body.lower()
        m = re.match(r"^vendor\s*:\s*(.+)$", body, re.I)
        if m:
            bid["vendor"] = m.group(1).strip()
            continue
        m = re.match(r"^(?:bid |proposal )?date\s*:\s*(.+)$", body, re.I)
        if m:
            bid["date"] = iso(parse_date(m.group(1)))
            continue
        m = re.match(r"^(?:validity|valid for|price validity)\s*:\s*(\d+)\s*days?", body, re.I)
        if m:
            bid["validity_days"] = int(m.group(1))
            bid["validity_src"] = (i, line)
            continue
        m = re.match(r"^(?:total|total bid|total price)\s*:\s*(.+)$", body, re.I)
        if m:
            bid["stated_total"] = money(m.group(1))
            bid["total_src"] = (i, line)
            continue
        m = re.match(r"^(?:delivery|lead time|ship(?:ment)?)\s*:\s*(.+)$", body, re.I)
        if m:
            q = parse_quantity(m.group(1))
            if q and q[2] == "time":
                bid["lead_weeks"] = round(q[3] / 7.0, 1)
                bid["lead_src"] = (i, line)
            if re.search(r"\bFOB\b|ex[- ]works|FCA|EXW", m.group(1), re.I):
                bid["freight"] = "excluded"
                bid["freight_src"] = (i, line)
            elif re.search(r"delivered|DDP|DAP|freight (?:included|prepaid)", m.group(1), re.I):
                bid["freight"] = "included"
            continue
        m = re.match(r"^payment\s*:\s*(.+)$", body, re.I)
        if m:
            pct = re.match(r"\s*(\d+)\s*%", m.group(1))
            bid["payment_upfront_pct"] = int(pct.group(1)) if pct else None
            bid["payment_src"] = (i, line)
            continue
        if section == "items" and "|" in body:
            parts = [p.strip() for p in body.split("|")]
            amount = money(parts[-1]) if len(parts) >= 2 else None
            qty = parts[1] if len(parts) >= 3 else "1"
            bid["items"].append({"description": parts[0], "qty": qty, "amount": amount, "line": i, "raw": line})
        elif section == "exclusions":
            bid["exclusions"].append({"text": body, "line": i, "raw": line})
        elif section == "conditions":
            bid["conditions"].append({"text": body, "line": i, "raw": line})
    bid["base_total"] = round(sum(it["amount"] or 0 for it in bid["items"]), 2)
    return bid


def _scope_tokens(item: Dict[str, Any]) -> List[str]:
    kw = item.get("keywords")
    return tokens(" ".join(kw) if kw else item["description"])


def _covers(scope_tok: List[str], text: str, thr: float = 0.6) -> float:
    tt = set(tokens(text))
    if not scope_tok:
        return 0.0
    hit = sum(1 for t in scope_tok if t in tt) / len(set(scope_tok))
    return hit if hit >= thr else 0.0


def map_scope(scope: List[Dict[str, Any]], bid: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = []
    used = set()
    for sc in scope:
        st = _scope_tokens(sc)
        best, best_s = None, 0.0
        for idx, it in enumerate(bid["items"]):
            s = _covers(st, it["description"])
            if s > best_s and idx not in used:
                best, best_s = idx, s
        if best is not None:
            used.add(best)
            it = bid["items"][best]
            rows.append({"scope_id": sc["id"], "status": "included", "price": it["amount"],
                         "doc": bid["doc"], "line": it["line"], "quote": it["raw"], "match": round(best_s, 2)})
            continue
        ex = None
        if "freight" in st and bid.get("freight") == "excluded":
            ln, raw = bid["freight_src"]
            rows.append({"scope_id": sc["id"], "status": "excluded", "price": None,
                         "doc": bid["doc"], "line": ln, "quote": raw})
            continue
        for e in bid["exclusions"]:
            s = _covers(st, e["text"], 0.5)
            if s > 0:
                ex = e
                break
        if ex:
            rows.append({"scope_id": sc["id"], "status": "excluded", "price": None,
                         "doc": bid["doc"], "line": ex["line"], "quote": ex["raw"]})
        else:
            rows.append({"scope_id": sc["id"], "status": "not_addressed", "price": None,
                         "doc": bid["doc"], "line": None, "quote": None})
    return rows


_CONDITION_RULES = [
    ("escalation", re.compile(r"escalat|price (?:adjust|increase)|subject to (?:market|commodity|material) (?:price|cost)|surcharge", re.I),
     "Price can move after award (escalation or surcharge clause)"),
    ("liquidated_damages", re.compile(r"(?:no|excludes?|not (?:accept|subject to)|waive[sd]?)[^.]*liquidated damages|liquidated damages[^.]*(?:not|excluded|waive)", re.I),
     "Bidder rejects liquidated damages for late delivery"),
    ("lead_time_conditional", re.compile(r"lead time[^.]*(?:starts?|begins?|from)[^.]*(?:approved submittal|approval|release for manufacture)|(?:after|upon)[^.]*(?:approved submittal|approval)", re.I),
     "Lead time clock starts only after submittal approval, so real delivery is later than the quoted weeks"),
    ("subject_to_availability", re.compile(r"subject to (?:availability|allocation)|allocation|capacity", re.I),
     "Delivery depends on factory allocation or availability"),
    ("tax_excluded", re.compile(r"(?:taxes?|gst|duties|duty)[^.]*(?:excluded|extra|not included|by others)|excludes?[^.]*(?:taxes?|gst|duties)", re.I),
     "Taxes or duties are not in the price"),
    ("offsite_storage", re.compile(r"storage[^.]*(?:charge|fee|after)", re.I),
     "Storage charges apply if delivery is delayed by the buyer"),
]


def _condition_findings(bid: Dict[str, Any]) -> List[Dict[str, Any]]:
    out = []
    for c in bid["conditions"] + [{"text": e["text"], "line": e["line"], "raw": e["raw"]} for e in bid["exclusions"]]:
        for code, pat, msg in _CONDITION_RULES:
            if pat.search(c["text"]):
                out.append({"code": code, "message": msg, "doc": bid["doc"], "line": c["line"], "quote": c["raw"]})
    return out


def run(scope: List[Dict[str, Any]], bids: List[Dict[str, Any]], decision_date: str,
        need_by: Optional[str] = None, budget: Optional[float] = None,
        compliance: Optional[Dict[str, Dict[str, Any]]] = None,
        prequal: Optional[Dict[str, Dict[str, Any]]] = None,
        close_call_pct: float = 3.0) -> Dict[str, Any]:
    """bids: [{"vendor": str?, "doc": str, "text": str}]. compliance/prequal: results keyed by vendor name."""
    t = Timer()
    compliance = compliance or {}
    prequal = prequal or {}
    dec = parse_date(decision_date)
    parsed = [parse_bid(b["text"], b.get("doc") or b.get("vendor") or f"bid{i}", b.get("vendor"))
              for i, b in enumerate(bids, start=1)]
    reasons: List[str] = []
    findings: List[Dict[str, Any]] = []
    if len(parsed) < 2:
        reasons.append("fewer than 2 bids: nothing to level against")

    for b in parsed:
        b["coverage"] = map_scope(scope, b)

    # price every gap from the OTHER bids' own prices for that scope item
    leveled = []
    for b in parsed:
        gaps, adders_mid, adders_lo, adders_hi = [], 0.0, 0.0, 0.0
        unpriceable = []
        for row in b["coverage"]:
            if row["status"] == "included":
                continue
            others = [r["price"] for ob in parsed if ob is not b for r in ob["coverage"]
                      if r["scope_id"] == row["scope_id"] and r["status"] == "included" and r["price"]]
            gap = {"scope_id": row["scope_id"], "status": row["status"]}
            if others:
                gap.update({"estimate": round(median(others), 2), "low": min(others), "high": max(others),
                            "basis": f"median of {len(others)} other bid price(s) for this item"})
                adders_mid += gap["estimate"]
                adders_lo += min(others)
                adders_hi += max(others)
            else:
                unpriceable.append(row["scope_id"])
                gap["estimate"] = None
                gap["basis"] = "no other bid priced this item"
            gaps.append(gap)
        conds = _condition_findings(b)
        extra_flags = []
        if b["validity_days"] and b["date"] and dec:
            exp = parse_date(b["date"]) + timedelta(days=b["validity_days"])
            if exp < dec:
                extra_flags.append({"code": "validity_expired", "message": f"Bid validity ended {exp.isoformat()}, before the decision date",
                                    "doc": b["doc"], "line": b["validity_src"][0], "quote": b["validity_src"][1]})
            elif (exp - dec).days < 7:
                extra_flags.append({"code": "validity_short", "message": f"Bid expires {exp.isoformat()}, within 7 days of the decision date",
                                    "doc": b["doc"], "line": b["validity_src"][0], "quote": b["validity_src"][1]})
        if b["payment_upfront_pct"] is not None and b["payment_upfront_pct"] > 30:
            extra_flags.append({"code": "heavy_down_payment", "message": f"{b['payment_upfront_pct']}% payable at order",
                                "doc": b["doc"], "line": b["payment_src"][0], "quote": b["payment_src"][1]})
        if b["freight"] == "excluded":
            extra_flags.append({"code": "freight_excluded", "message": "Freight is not in the price (FOB / ex-works)",
                                "doc": b["doc"], "line": b["freight_src"][0], "quote": b["freight_src"][1]})
        if b["stated_total"] is not None and abs(b["stated_total"] - b["base_total"]) > 1:
            extra_flags.append({"code": "total_mismatch",
                                "message": f"Stated total {b['stated_total']:,.0f} does not equal sum of lines {b['base_total']:,.0f}",
                                "doc": b["doc"], "line": b["total_src"][0], "quote": b["total_src"][1]})
        if need_by and dec and b["lead_weeks"]:
            arrive = add_days(dec, b["lead_weeks"] * 7)
            nb = parse_date(need_by)
            if nb and arrive > nb:
                extra_flags.append({"code": "misses_need_by",
                                    "message": f"Quoted {b['lead_weeks']:g} weeks from {dec.isoformat()} arrives {arrive.isoformat()}, after the need-by date {nb.isoformat()}",
                                    "doc": b["doc"], "line": b["lead_src"][0], "quote": b["lead_src"][1]})
        base = b["base_total"]
        comp = compliance.get(b["vendor"] or "")
        pq = prequal.get(b["vendor"] or "")
        leveled.append({
            "vendor": b["vendor"], "doc": b["doc"], "base_total": base,
            "gap_adders": gaps,
            "leveled_total": round(base + adders_mid, 2),
            "leveled_low": round(base + adders_lo, 2), "leveled_high": round(base + adders_hi, 2),
            "unpriceable": unpriceable, "lead_weeks": b["lead_weeks"],
            "conditions": conds + extra_flags,
            "compliance_verdict": comp["result"]["verdict"] if comp else None,
            "prequal_overall": pq["result"]["overall"] if pq else None,
            "coverage": b["coverage"],
        })

    # disqualify only on hard evidence: spec deviation, failed prequal, expired validity
    for L in leveled:
        dq = []
        if L["compliance_verdict"] == "reject_or_resubmit":
            dq.append("submittal deviates from spec")
        if L["prequal_overall"] == "fail":
            dq.append("failed vendor pre-qualification")
        if any(c["code"] == "validity_expired" for c in L["conditions"]):
            dq.append("bid validity expired")
        if any(c["code"] == "misses_need_by" for c in L["conditions"]):
            dq.append("quoted lead time misses need-by date")
        L["disqualifiers"] = dq

    eligible = [L for L in leveled if not L["disqualifiers"] and not L["unpriceable"]]
    pool = sorted(eligible, key=lambda L: L["leveled_total"])
    rec = pool[0] if pool else None
    conf = 0.0
    if rec:
        conf = 0.9
        if len(pool) > 1:
            margin = (pool[1]["leveled_total"] - rec["leveled_total"]) / rec["leveled_total"] * 100
            if margin < close_call_pct:
                conf = 0.5
                reasons.append(f"Top two leveled bids are within {margin:.1f}% (threshold {close_call_pct:g}%): award is a judgment call")
        else:
            reasons.append("only one bid remains eligible after disqualifiers")
            conf = 0.55
        if rec["gap_adders"]:
            conf -= 0.1
        if any(c["code"] in ("escalation", "liquidated_damages", "lead_time_conditional") for c in rec["conditions"]):
            conf -= 0.1
        if rec["prequal_overall"] in (None, "flag"):
            conf -= 0.05
        if budget and rec["leveled_total"] > budget:
            reasons.append(f"Leveled price {rec['leveled_total']:,.0f} exceeds budget {budget:,.0f}")
    else:
        reasons.append("no bid is both eligible and fully priceable: a person must decide")
    for L in leveled:
        if L["unpriceable"]:
            reasons.append(f"{L['vendor']}: scope item(s) {', '.join(L['unpriceable'])} cannot be priced from other bids")

    sdesc = {sc["id"]: sc.get("description", sc["id"]) for sc in scope}
    # findings with sources
    for L in leveled:
        for row in L["coverage"]:
            if row["status"] == "included":
                continue
            if row["status"] == "excluded":
                src = [source(row["doc"], f"line {row['line']}", row["quote"])]
                findings.append(finding(f"GAP-{L['vendor'][:3].upper()}-{row['scope_id']}",
                                        f"{L['vendor']} excludes {sdesc[row['scope_id']].lower()} ({row['scope_id']})", src, 0.9, "gap",
                                        {"vendor": L["vendor"], "scope_id": row["scope_id"], "kind": "excluded"}))
            else:
                src = [source(row["doc"], "whole document", "no line addresses this scope item")]
                findings.append(finding(f"GAP-{L['vendor'][:3].upper()}-{row['scope_id']}",
                                        f"{L['vendor']} does not address {sdesc[row['scope_id']].lower()} ({row['scope_id']}): hidden gap",
                                        src, 0.75, "gap", {"vendor": L["vendor"], "scope_id": row["scope_id"], "kind": "not_addressed"}))
        for c in L["conditions"]:
            findings.append(finding(f"COND-{L['vendor'][:3].upper()}-{c['code']}", f"{L['vendor']}: {c['message']}",
                                    [source(c["doc"], f"line {c['line']}", c["quote"])], 0.85, "risk",
                                    {"vendor": L["vendor"], "code": c["code"]}))
    if rec:
        why = [f"lowest leveled price {rec['leveled_total']:,.0f}"]
        if len(pool) > 1:
            why.append(f"{(pool[1]['leveled_total'] - rec['leveled_total']):,.0f} below the next eligible bid ({pool[1]['vendor']})")
        if rec["compliance_verdict"]:
            why.append(f"submittal verdict: {rec['compliance_verdict']}")
        if rec["prequal_overall"]:
            why.append(f"pre-qualification: {rec['prequal_overall']}")
        srcs = [source(rec["doc"], f"line {r['line']}", r["quote"]) for r in rec["coverage"] if r["status"] == "included"][:3]
        findings.append(finding("AWARD", f"Recommend {rec['vendor']}: " + "; ".join(why), srcs or [source(rec["doc"], "whole document")],
                                max(conf, 0.05), "recommendation", {"vendor": rec["vendor"]}))
    result = {
        "decision_date": decision_date, "need_by": need_by, "budget": budget,
        "recommendation": {"vendor": rec["vendor"], "leveled_total": rec["leveled_total"]} if rec else None,
        "bids": [{k: v for k, v in L.items() if k != "coverage"} for L in leveled],
        "scope_matrix": {L["vendor"]: {r["scope_id"]: r["status"] for r in L["coverage"]} for L in leveled},
        "scope": scope,
    }
    return make_envelope(AGENT, result, findings, conf, reasons, t)
