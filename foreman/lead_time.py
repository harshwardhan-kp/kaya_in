"""Lead time prediction specialist.

Gives an honest RANGE (p10 / p50 / p90) for how long a category of equipment
takes, from the buyer's own purchase history (CSV: category,vendor,order_date,delivery_date).
Recent orders count more (half-life 540 days). Explains the drivers: vendor effect and
recent trend. With too little history it refuses to give a number and hands off.

Nothing is built in: no history, no prediction.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .common import add_days, iso, parse_date, read_csv_text, weighted_quantile
from .schema import Timer, finding, make_envelope, source

AGENT = "lead_time"
HALF_LIFE_DAYS = 540.0
MIN_RECORDS = 6


def _records(csv_text: str, doc: str) -> List[Dict[str, Any]]:
    out = []
    for i, r in enumerate(read_csv_text(csv_text), start=2):  # header is line 1
        od, dd = parse_date(r.get("order_date")), parse_date(r.get("delivery_date"))
        if not od or not dd or dd < od:
            continue
        out.append({"category": r.get("category", "").lower(), "vendor": r.get("vendor", ""),
                    "order": od, "delivery": dd, "days": (dd - od).days, "row": i,
                    "raw": ",".join(r.values())})
    return out


def _range(recs: List[Dict[str, Any]], as_of) -> Dict[str, float]:
    vals = [r["days"] for r in recs]
    ws = [0.5 ** (max(0, (as_of - r["delivery"]).days) / HALF_LIFE_DAYS) for r in recs]
    return {q: weighted_quantile(vals, ws, p) for q, p in (("p10", 0.1), ("p50", 0.5), ("p90", 0.9))}


def _small_sample(recs: List[Dict[str, Any]], pred: Dict[str, float]) -> Dict[str, float]:
    """With few records the empirical p10..p90 is too narrow (6 points can not show the tails). Widen to a
    Student-t style 80% interval, median +/- t * s * sqrt(1 + 1/n), and keep whichever band is wider."""
    n = len(recs)
    vals = [r["days"] for r in recs]
    m = sum(vals) / n
    sd = (sum((v - m) ** 2 for v in vals) / max(n - 1, 1)) ** 0.5
    t90 = 1.282 + 0.97 / max(n - 1, 1)  # close to the Student-t 90th percentile for n-1 degrees of freedom
    half = t90 * sd * (1 + 1 / n) ** 0.5
    return {"p10": min(pred["p10"], pred["p50"] - half), "p50": pred["p50"], "p90": max(pred["p90"], pred["p50"] + half)}


def _error_calibrated(recs: List[Dict[str, Any]], pred: Dict[str, float], as_of) -> Optional[Dict[str, Any]]:
    """Calibrate the band on this history's own forecast errors (walk-forward, only data known at the time).

    For each past order, predict its lead time from orders delivered before it was placed (same method as
    `_range`), and record error = actual - predicted p50. If errors are consistently positive (lead times
    lengthening, which a backward-looking estimate always under-states) the band is shifted and widened to the
    empirical error quantiles. It is never made narrower than the plain band. Needs 6+ past forecasts."""
    ordered = sorted(recs, key=lambda r: r["order"])
    errs: List[float] = []
    for i, r in enumerate(ordered):
        known = [x for x in ordered if x["delivery"] < r["order"]]
        if len(known) < MIN_RECORDS:
            continue
        errs.append(r["days"] - _range(known, r["order"])["p50"])
    if len(errs) < 6:
        return None
    errs.sort()
    q = lambda p: errs[min(len(errs) - 1, int(round(p * (len(errs) - 1))))]  # noqa: E731
    p10, p50, p90 = pred["p50"] + q(0.1), pred["p50"] + q(0.5), pred["p50"] + q(0.9)
    out = {"p10": min(pred["p10"], p10), "p50": max(pred["p50"], p50), "p90": max(pred["p90"], p90)}
    if all(abs(out[k] - pred[k]) < 1 for k in out):
        return None
    return {"range": out, "n_past_forecasts": len(errs), "median_error_weeks": round(q(0.5) / 7, 1)}


def run(history_csv: str, category: str, as_of: str, order_date: Optional[str] = None,
        vendor: Optional[str] = None, history_name: str = "lead_history.csv") -> Dict[str, Any]:
    t = Timer()
    ao = parse_date(as_of)
    od = parse_date(order_date) if order_date else ao
    recs = [r for r in _records(history_csv, history_name) if r["category"] == category.lower()]
    reasons: List[str] = []
    findings: List[Dict[str, Any]] = []
    result: Dict[str, Any] = {"category": category, "as_of": as_of, "n_records": len(recs), "vendor": vendor}
    if len(recs) < MIN_RECORDS:
        reasons.append(f"only {len(recs)} history record(s) for category '{category}' (need {MIN_RECORDS}); no number given")
        result["prediction"] = None
        return make_envelope(AGENT, result, findings, 0.0, reasons, t)

    overall = _range(recs, ao)
    pred = overall
    basis = "all vendors"
    basis_recs = recs
    vrecs = [r for r in recs if vendor and r["vendor"].lower() == vendor.lower()]
    if vendor and len(vrecs) >= 4:
        pred = _range(vrecs, ao)
        basis = f"vendor {vendor} ({len(vrecs)} orders)"
        basis_recs = vrecs
    elif vendor:
        reasons.append(f"vendor '{vendor}' has {len(vrecs)} order(s) in history (<4): used category-wide history instead")
    pred = _small_sample(basis_recs, pred)
    cal = _error_calibrated(basis_recs, pred, ao)
    cal_note = None
    if cal:
        cal_note = {"unadjusted_weeks": {k: round(v / 7, 1) for k, v in pred.items()}, "n_past_forecasts": cal["n_past_forecasts"],
                    "median_past_error_weeks": cal["median_error_weeks"]}
        pred = cal["range"]
        basis += ", band calibrated on this history's own past forecast errors"
    spread = (pred["p90"] - pred["p10"]) / max(pred["p50"], 1)
    conf = max(0.2, min(0.9, 0.5 + min(len(recs), 30) / 100 - spread * 0.4))

    result["prediction"] = {
        "basis": basis,
        "days": {k: round(v) for k, v in pred.items()},
        "weeks": {k: round(v / 7, 1) for k, v in pred.items()},
        "delivery_dates": {k: iso(add_days(od, v)) for k, v in pred.items()} if od else None,
        "order_date": iso(od),
        "error_calibration": cal_note,
    }
    src_all = [source(history_name, f"row {r['row']}", r["raw"]) for r in sorted(basis_recs, key=lambda r: r["delivery"])[-3:]]  # only rows behind the stated basis
    findings.append(finding("LT-RANGE",
                            f"{category}: typically {result['prediction']['weeks']['p50']:g} weeks (p10 {result['prediction']['weeks']['p10']:g}, p90 {result['prediction']['weeks']['p90']:g}) based on {basis}",
                            src_all, conf, "estimate", {"n": len(basis_recs)}))

    # drivers
    drivers = []
    cutoff = add_days(ao, -365)
    recent = [r for r in recs if r["delivery"] >= cutoff]
    older = [r for r in recs if r["delivery"] < cutoff]
    if len(recent) >= 3 and len(older) >= 3:
        mr = sorted(r["days"] for r in recent)[len(recent) // 2]
        mo = sorted(r["days"] for r in older)[len(older) // 2]
        delta = (mr - mo) / 7
        if abs(delta) >= 2:
            drivers.append({"driver": "recent_trend", "effect_weeks": round(delta, 1),
                            "text": f"orders delivered in the last 12 months took {mr/7:.0f} weeks (median) vs {mo/7:.0f} weeks before"})
            findings.append(finding("LT-TREND", f"Lead times are {'lengthening' if delta > 0 else 'shortening'} by about {abs(delta):.0f} weeks versus older orders",
                                    [source(history_name, f"row {r['row']}", r["raw"]) for r in recent[:2]], 0.7, "driver"))
    if vendor and len(vrecs) >= 4:
        vm = sorted(r["days"] for r in vrecs)[len(vrecs) // 2]
        delta = (vm - sorted(r["days"] for r in recs)[len(recs) // 2]) / 7
        if abs(delta) >= 2:
            drivers.append({"driver": "vendor", "effect_weeks": round(delta, 1),
                            "text": f"{vendor} runs {abs(delta):.0f} weeks {'slower' if delta > 0 else 'faster'} than the category median"})
    result["drivers"] = drivers
    if spread > 0.6:
        reasons.append("history is widely spread; treat the range as indicative and confirm with the vendor")
    return make_envelope(AGENT, result, findings, conf, reasons, t)
