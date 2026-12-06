"""Confidence calibration beyond lead time, measured against ground truth.

  python evals/calibration.py          (needs evals/cache from `python evals/fetch.py`, and pdftotext)

A. spec_compliance (pipeline mode) on the hand-labelled public documents: for every gold item that the
   system answered, was the status right, and what confidence did the row carry? Reported per status and per
   confidence band. The point is to see whether a "missing" finding with confidence 0.85 is right 85% of the time.
B. delivery_risk walk-forward on the synthetic vendor histories: for each past delivery, predict P(slip > 14
   days) from that vendor's EARLIER deliveries, compare with what happened (Brier score vs a base-rate guess).
Writes evals/calibration.json and prints a summary. Everything here is small samples: read the n.
"""
import json, pathlib, sys
from collections import defaultdict

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import run_eval as R  # noqa: E402
from foreman import delivery_risk, ingest, spec_compliance  # noqa: E402
from foreman.common import parse_date, read_csv_text  # noqa: E402


def spec_rows():
    out = []
    for c in R.GOLD["spec_cases"]:
        spec_t = R.ingest_doc(c["spec"], "spec")["text"]
        dsd = R.ingest_doc(c["datasheet"], "datasheet")
        res = spec_compliance.run(spec_t, dsd["text"], c["spec"], c["datasheet"], canonical=ingest.CANONICAL, list_valued=ingest.LIST_VALUED,
                                  soft=ingest.SOFT, mentioned=ingest.mention_checker(dsd["raw"]))["result"]["requirements"]
        used = set()
        for it in c["items"]:
            if it["label"].startswith("(") or it["gold"] not in ("comply", "deviate", "missing"):
                continue
            for i, r in enumerate(res):
                if i in used:
                    continue
                if (ingest._canon_label(r["requirement"]) == it["label"] or r["requirement"].lower() == it["label"].lower()) \
                        and R.re.search(it["value_re"], r["spec_value"], R.re.I):
                    used.add(i)
                    out.append({"case": c["id"], "split": c["split"], "gold": it["gold"], "status": r["status"], "conf": r["confidence"],
                                "closest": r.get("closest_match_score"), "label": r["requirement"], "value": r["spec_value"]})
                    break
    return out


def band(conf):
    return "<0.5" if conf < 0.5 else "0.5-0.8" if conf < 0.8 else "0.8-0.9" if conf < 0.9 else ">=0.9"


def spec_report(rows):
    rep = {"n_items_answered": len(rows), "by_status": {}, "by_confidence_band": {}, "missing_detail": []}
    for st in ("comply", "deviate", "missing", "unclear"):
        sub = [r for r in rows if r["status"] == st]
        if sub:
            ok = sum(1 for r in sub if r["gold"] == st)
            rep["by_status"][st] = {"n": len(sub), "right": ok, "precision": round(ok / len(sub), 2),
                                    "mean_confidence": round(sum(r["conf"] for r in sub) / len(sub), 2)}
    bands = defaultdict(list)
    for r in rows:
        if r["status"] != "unclear":  # unclear is an explicit hand-off, not a claim
            bands[band(r["conf"])].append(r)
    for b, sub in sorted(bands.items()):
        ok = sum(1 for r in sub if r["gold"] == r["status"])
        rep["by_confidence_band"][b] = {"n": len(sub), "right": ok, "accuracy": round(ok / len(sub), 2),
                                        "mean_confidence": round(sum(r["conf"] for r in sub) / len(sub), 2)}
    for r in rows:
        if r["status"] == "missing":
            rep["missing_detail"].append({"label": r["label"], "gold": r["gold"], "right": r["gold"] == "missing", "conf": r["conf"],
                                          "closest_match_score": r["closest"], "case": r["case"]})
    return rep


def delivery_walk_forward(history_path, threshold_days=14):
    rows = read_csv_text(pathlib.Path(history_path).read_text())
    hdr = ["vendor", "po_id", "promised", "actual"]
    rows.sort(key=lambda r: r["promised"])
    preds = []
    for r in rows:
        p, a = parse_date(r["promised"]), parse_date(r["actual"])
        prior = [x for x in rows if parse_date(x["actual"]) < p and x["vendor"] == r["vendor"]]
        if len(prior) < delivery_risk.MIN_VENDOR_HISTORY:
            continue
        need = p.toordinal() + threshold_days
        sched = "task_id,name,need_on_site,po_id\nT,t,%s,P\n" % parse_date(r["promised"]).fromordinal(need).isoformat()
        pos = "po_id,item,vendor,promised_delivery,status,transit_days,last_update\nP,x,%s,%s,open,0,%s\n" % (r["vendor"], r["promised"], r["promised"])
        hist = ",".join(hdr) + "\n" + "\n".join(",".join(x[h] for h in hdr) for x in prior)
        env = delivery_risk.run(sched, pos, hist, r["promised"])
        item = env["result"]["ranked"][0]
        preds.append((item["probability_late"], 1 if (a - p).days > threshold_days else 0))
    if not preds:
        return None
    base = sum(y for _, y in preds) / len(preds)
    brier = sum((q - y) ** 2 for q, y in preds) / len(preds)
    brier_base = sum((base - y) ** 2 for _, y in preds) / len(preds)
    bins = defaultdict(list)
    for q, y in preds:
        bins["0-0.2" if q < .2 else "0.2-0.5" if q < .5 else "0.5-0.8" if q < .8 else "0.8-1"].append((q, y))
    return {"file": str(history_path), "n": len(preds), "event": f"actual delivery more than {threshold_days} days after promised",
            "base_rate": round(base, 2), "brier": round(brier, 3), "brier_if_always_base_rate": round(brier_base, 3),
            "reliability": {b: {"n": len(v), "mean_predicted": round(sum(q for q, _ in v) / len(v), 2), "observed": round(sum(y for _, y in v) / len(v), 2)} for b, v in sorted(bins.items())}}


def main():
    rows = spec_rows()
    out = {"spec_compliance": spec_report(rows),
           "delivery_risk_walk_forward": [delivery_walk_forward(HERE.parent / "data" / d / "vendor_history.csv") for d in ("alpha", "bravo", "charlie")]}
    (HERE / "calibration.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: v for k, v in out["spec_compliance"].items() if k != "missing_detail"}, indent=1))
    print("missing rows:")
    for m in out["spec_compliance"]["missing_detail"]:
        print("  ", m)
    for d in out["delivery_risk_walk_forward"]:
        print(json.dumps(d))


if __name__ == "__main__":
    main()
