"""Schedule and delivery risk specialist.

Looks at open purchase orders against the dates the schedule needs the equipment on site,
and ranks the items most likely to hold the project up.

Inputs (CSV text):
  schedule:  task_id,name,need_on_site,po_id
  pos:       po_id,item,vendor,promised_delivery,status,transit_days,last_update
  history:   vendor,po_id,promised,actual          (the vendor's past delivery performance)

Method: for each open PO, take the vendor's own past slip (actual minus promised, in days)
as an empirical distribution, add transit time, and measure how often arrival would land
after the need-on-site date. No history for a vendor -> falls back to all vendors and says so.
"""
from __future__ import annotations

from typing import Any, Dict, List

from .common import add_days, iso, parse_date, read_csv_text
from .schema import Timer, finding, make_envelope, source

AGENT = "delivery_risk"
MIN_VENDOR_HISTORY = 4


def _slips(history_csv: str, doc: str):
    by_vendor: Dict[str, List[Dict[str, Any]]] = {}
    for i, r in enumerate(read_csv_text(history_csv), start=2):
        p, a = parse_date(r.get("promised")), parse_date(r.get("actual"))
        if not p or not a:
            continue
        by_vendor.setdefault(r.get("vendor", "").lower(), []).append(
            {"slip": (a - p).days, "row": i, "raw": ",".join(r.values())})
    return by_vendor


def _q(vals: List[int], q: float) -> int:
    s = sorted(vals)
    return s[min(len(s) - 1, int(round(q * (len(s) - 1))))]


def run(schedule_csv: str, pos_csv: str, history_csv: str, as_of: str,
        schedule_name: str = "schedule.csv", pos_name: str = "pos.csv", history_name: str = "vendor_history.csv",
        extra_pos: List[Dict[str, Any]] | None = None) -> Dict[str, Any]:
    """extra_pos: hypothetical POs (for example a pending award) as dicts with the pos.csv columns plus 'note'."""
    t = Timer()
    ao = parse_date(as_of)
    sched = {r["po_id"]: (i, r) for i, r in enumerate(read_csv_text(schedule_csv), start=2) if r.get("po_id")}
    pos = [(i, r, pos_name) for i, r in enumerate(read_csv_text(pos_csv), start=2)]
    for j, e in enumerate(extra_pos or [], start=1):
        pos.append((j, e, "pending_award"))
        if e.get("need_on_site") and e["po_id"] not in sched:
            sched[e["po_id"]] = (0, {"task_id": e.get("task_id", "T-NEW"), "name": e.get("item", ""),
                                     "need_on_site": e["need_on_site"], "po_id": e["po_id"], "_doc": "pending_award"})
    hist = _slips(history_csv, history_name)
    all_slips = [s for v in hist.values() for s in v]
    reasons: List[str] = []
    items: List[Dict[str, Any]] = []
    findings: List[Dict[str, Any]] = []

    for line, po, doc in pos:
        if po.get("status", "").lower() in ("delivered", "closed", "cancelled"):
            continue
        sc = sched.get(po["po_id"])
        if not sc:
            reasons.append(f"{po['po_id']} has no schedule task linked: cannot judge risk")
            continue
        sline, srow = sc
        need = parse_date(srow["need_on_site"])
        promised = parse_date(po.get("promised_delivery"))
        if not need or not promised:
            reasons.append(f"{po['po_id']}: missing need-on-site or promised date")
            continue
        transit = int(float(po.get("transit_days") or 0))
        vh = hist.get(po.get("vendor", "").lower(), [])
        pool, basis = (vh, f"{po.get('vendor')} own history ({len(vh)} deliveries)") if len(vh) >= MIN_VENDOR_HISTORY else (
            all_slips, f"all-vendor history ({len(all_slips)} deliveries): {po.get('vendor')} has only {len(vh)}")
        if not pool:
            reasons.append(f"{po['po_id']}: no delivery history at all")
            continue
        slips = [s["slip"] for s in pool]
        late_days = [(promised - need).days + s + transit for s in slips]  # >0 means arrives after need date
        p_late = sum(1 for d in late_days if d > 0) / len(late_days)
        p50 = add_days(promised, _q(slips, 0.5) + transit)
        p90 = add_days(promised, _q(slips, 0.9) + transit)
        float_days = (need - p90).days
        stale = None
        lu = parse_date(po.get("last_update"))
        if lu and (ao - lu).days > 30 and po.get("status", "").lower() not in ("shipped",):
            stale = (ao - lu).days
        score = p_late + (0.1 if stale else 0.0) + (0.1 if float_days < 0 else 0.0)
        tier = "high" if p_late >= 0.5 or float_days < -14 else ("medium" if p_late >= 0.2 else "low")
        actions = []
        if tier == "high":
            actions.append("Ask vendor for a written ship date this week and price an expedite")
            actions.append("Check if the install task can be resequenced or an alternate source exists")
        elif tier == "medium":
            actions.append("Get a confirmed ship date and re-check weekly")
        if stale:
            actions.append(f"No vendor update for {stale} days: request status")
        conf = min(0.9, 0.35 + len(pool) / 30)
        if len(vh) < MIN_VENDOR_HISTORY:
            conf = min(conf, 0.5)
            reasons.append(f"{po['po_id']}: thin vendor history, used all-vendor slip pattern")
        item = {
            "po_id": po["po_id"], "item": po.get("item"), "vendor": po.get("vendor"), "task": srow.get("name"),
            "need_on_site": iso(need), "promised": iso(promised), "expected_arrival_p50": iso(p50),
            "expected_arrival_p90": iso(p90), "float_days_at_p90": float_days, "probability_late": round(p_late, 2),
            "tier": tier, "basis": basis, "stale_days": stale, "actions": actions, "score": round(score, 3),
        }
        items.append(item)
        po_src = source(doc, f"row {line}" if doc != "pending_award" else "pending award",
                        ",".join(str(v) for v in po.values()))
        sc_src = source(srow.get("_doc", schedule_name), f"row {sline}" if sline else "pending award",
                        ",".join(str(v) for k, v in srow.items() if not k.startswith("_")))
        h_src = [source(history_name, f"row {s['row']}", s["raw"]) for s in pool[:2]]
        findings.append(finding(
            f"RISK-{po['po_id']}",
            f"{po.get('item')} ({po['po_id']}): {int(p_late*100)}% chance of arriving after {iso(need)}; "
            f"p90 arrival {iso(p90)} leaves {float_days} days of float. Tier: {tier}.",
            [po_src, sc_src] + h_src, conf, tier, {"po_id": po["po_id"], "probability_late": round(p_late, 2)}))
    items.sort(key=lambda x: -x["score"])
    order = {i["po_id"]: n for n, i in enumerate(items)}
    findings.sort(key=lambda f: order.get(f["data"].get("po_id"), 99))
    result = {"as_of": as_of, "ranked": items,
              "summary": {"high": sum(1 for i in items if i["tier"] == "high"),
                          "medium": sum(1 for i in items if i["tier"] == "medium"),
                          "low": sum(1 for i in items if i["tier"] == "low")}}
    conf = sum(f["confidence"] for f in findings) / len(findings) if findings else 0.0
    return make_envelope(AGENT, result, findings, conf, reasons, t)
