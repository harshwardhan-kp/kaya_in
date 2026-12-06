"""Calibration check for the lead-time specialist.

Walk forward through each dataset's purchase history: for every order, predict its
lead time using ONLY orders delivered before that order was placed, then see whether
the real lead time fell inside the stated p10..p90 band (nominal coverage 80%).
Runs on the synthetic sample histories, so it checks the method, not real markets.
"""
import json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from foreman import lead_time
from foreman.common import read_csv_text, parse_date

def backtest(path):
    text = pathlib.Path(path).read_text()
    rows = read_csv_text(text)
    hdr = list(rows[0].keys())
    n = hit = below = above = 0
    for r in rows:
        od = parse_date(r["order_date"])
        prior = [x for x in rows if parse_date(x["delivery_date"]) and parse_date(x["delivery_date"]) < od]
        if len(prior) < lead_time.MIN_RECORDS:
            continue
        csv = ",".join(hdr) + "\n" + "\n".join(",".join(x[h] for h in hdr) for x in prior)
        env = lead_time.run(csv, r["category"], r["order_date"], r["order_date"])
        pred = (env["result"] or {}).get("prediction")
        if not pred:
            continue
        actual = (parse_date(r["delivery_date"]) - od).days
        d = pred["days"]; n += 1
        hit += d["p10"] <= actual <= d["p90"]; below += actual < d["p10"]; above += actual > d["p90"]
    return {"file": str(path), "n": n, "inside_p10_p90": round(hit / n, 3) if n else None,
            "below_p10": below, "above_p90": above}

if __name__ == "__main__":
    out = [backtest(p) for p in sys.argv[1:]]
    print(json.dumps(out, indent=1))
