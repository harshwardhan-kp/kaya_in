"""Measured accuracy of the real-document path.

Reads evals/data/gold.json (hand labels on public documents), runs the documents through
ingestion and then the specialists, and prints precision / recall per specialist and class.

  python evals/fetch.py            # once, downloads the public PDFs (network)
  python evals/run_eval.py         # writes evals/results.json and evals/results.md

Two modes are scored side by side:
  pipeline   PDF -> foreman.ingest -> specialist
  raw        pdftotext output handed straight to the specialist (what the README used to require
             people to avoid), to show what ingestion adds

Split: 'dev' cases were used while the ingestion rules were written and tuned; 'heldout' cases
were labelled first and run once with the rules frozen (see the README section for the history).
"""
import json, pathlib, re, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from foreman import align, bid_leveling, ingest, spec_compliance  # noqa: E402

CACHE = HERE / "cache"
GOLD = json.loads((HERE / "data" / "gold.json").read_text())
MANI = {d["id"]: d for d in json.loads((HERE / "data" / "manifest.json").read_text())["documents"]}


def pdf(doc_id):
    return str(CACHE / MANI[doc_id]["file"])


_cache = {}


def ingest_doc(doc_id, kind, vendor=None):
    k = (doc_id, kind)
    if k not in _cache:
        _cache[k] = ingest.ingest_file(pdf(doc_id), kind, vendor)
    return _cache[k]


def layout_and_reading(doc_id):
    p = pdf(doc_id)
    return [ingest.pdf_to_text(p, layout=True)[0], ingest.pdf_to_text(p, layout=False)[0]]


def raw_text(doc_id):
    return ingest.pdf_to_text(pdf(doc_id), layout=True)[0]


# ------------------------------------------------------------ spec compliance
FLOOD = []  # generic mode: (split, requirement rows, findings surfaced) per pair
CONF = []  # generic mode: (split, gold, system status, uncapped confidence) per matched gold item


def score_spec(mode):
    rows = []  # per gold item: (split, gold, system_status)
    extra = []  # system findings that match no gold item: (split, status)
    for c in GOLD["spec_cases"]:
        if mode == "generic":
            spec_t = raw_text(c["spec"])
            env = align.run(spec_t, layout_and_reading(c["datasheet"]), c["spec"], c["datasheet"])
            res = env["result"]
            FLOOD.append((c["split"], len(res["requirements"]), len(env["findings"])))
            spec_t = ds_t = None
        elif mode == "pipeline":
            spec_t = ingest_doc(c["spec"], "spec")["text"]
            ds_t = ingest_doc(c["datasheet"], "datasheet")["text"]
        else:
            spec_t, ds_t = raw_text(c["spec"]), raw_text(c["datasheet"])
        if mode == "generic":
            pass
        elif mode == "pipeline":
            res = spec_compliance.run(spec_t, ds_t, c["spec"], c["datasheet"], canonical=ingest.CANONICAL,
                                      list_valued=ingest.LIST_VALUED, soft=ingest.SOFT,
                                      mentioned=ingest.mention_checker(ingest_doc(c["datasheet"], "datasheet")["raw"]))["result"]
        else:
            res = spec_compliance.run(spec_t, ds_t, c["spec"], c["datasheet"])["result"]
        reqs = res["requirements"]
        used = set()
        for it in c["items"]:
            sys_status = "not_found"
            if mode == "generic" or not it["label"].startswith("("):
                for i, r in enumerate(reqs):
                    if i in used and mode != "generic":
                        continue
                    lab_ok = mode == "generic" or ingest._canon_label(r["requirement"]) == it["label"] or r["requirement"].lower() == it["label"].lower()
                    if lab_ok and re.search(it["value_re"], r["spec_value"], re.I):
                        sys_status = r["status"]; used.add(i)
                        if mode == "generic":
                            CONF.append((c["split"], it["gold"], r["status"], r["confidence"]))
                        break
            rows.append((c["split"], it["gold"], sys_status, c["id"], it["key"]))
        for i, r in enumerate(reqs):
            if i not in used:
                extra.append((c["split"], r["status"], c["id"], r["requirement"], r["spec_value"]))
    return rows, extra


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    return p, r


def spec_table(rows, extra, split):
    out = {}
    R = [x for x in rows if split == "all" or x[0] == split]
    E = [x for x in extra if split == "all" or x[0] == split]
    for cls in ("deviate", "missing"):
        tp = sum(1 for s, g, y, *_ in R if g == cls and y == cls)
        fn = sum(1 for s, g, y, *_ in R if g == cls and y != cls)
        fp_gold = sum(1 for s, g, y, *_ in R if g != cls and y == cls)
        fp = fp_gold + sum(1 for s, y, *_ in E if y == cls)
        p, r = prf(tp, fp, fn)
        out[cls] = {"tp": tp, "fp": fp, "fn": fn, "precision": p, "recall": r, "precision_gold_only": prf(tp, fp_gold, fn)[0]}
    scored = [x for x in R if x[1] in ("comply", "deviate", "missing")]
    out["status_accuracy"] = {"n": len(scored), "correct": sum(1 for s, g, y, *_ in scored if g == y)}
    out["gold_items"] = len(R)
    out["extra_system_findings"] = len(E)
    return out


# ------------------------------------------------------------ bid leveling
def score_bids(mode):
    bids, gold = [], {}
    for c in GOLD["bid_cases"]:
        if mode == "pipeline":
            text = ingest_doc(c["doc"], "bid", c["vendor"])["text"]
        else:
            text = "Vendor: %s\n" % c["vendor"] + raw_text(c["doc"])
        bids.append({"vendor": c["vendor"], "doc": c["doc"], "text": text})
        gold[c["vendor"]] = c
    env = bid_leveling.run(GOLD["scope"], bids, "2026-12-07")
    matrix = env["result"]["scope_matrix"]
    rows = []
    for v, c in gold.items():
        for sid, g in c["gold"].items():
            rows.append((c["split"], g, matrix[v][sid], v, sid))
    return rows


def bid_table(rows, split):
    R = [x for x in rows if split == "all" or x[0] == split]
    out = {}
    for cls in ("excluded", "not_addressed"):
        tp = sum(1 for s, g, y, *_ in R if g == cls and y == cls)
        fn = sum(1 for s, g, y, *_ in R if g == cls and y != cls)
        fp = sum(1 for s, g, y, *_ in R if g != cls and y == cls)
        p, r = prf(tp, fp, fn)
        out[cls] = {"tp": tp, "fp": fp, "fn": fn, "precision": p, "recall": r}
    out["status_accuracy"] = {"n": len(R), "correct": sum(1 for s, g, y, *_ in R if g == y)}
    out["gold_items"] = len(R)
    return out


def fmt(x):
    return "n/a" if x is None else f"{x:.2f}"


def main():
    results = {"spec_compliance": {}, "bid_leveling": {}}
    detail = {"spec_compliance": [], "bid_leveling": []}
    for mode in ("pipeline", "generic", "raw"):
        rows, extra = score_spec(mode)
        results["spec_compliance"][mode] = {sp: spec_table(rows, extra, sp) for sp in ("dev", "seen", "heldout", "heldout2", "all")}
        results["spec_compliance"][mode]["extra_findings"] = {sp: sum(1 for x in extra if sp == "all" or x[0] == sp) for sp in ("dev", "seen", "heldout", "heldout2")}
        if mode == "generic":
            detail["spec_generic"] = [{"split": s, "case": c, "item": k, "gold": g, "system": y} for s, g, y, c, k in rows]
            continue
        brows = score_bids(mode)
        results["bid_leveling"][mode] = {sp: bid_table(brows, sp) for sp in ("dev", "seen", "heldout", "heldout2", "all")}
        if mode == "pipeline":
            detail["spec_compliance"] = [{"split": s, "case": c, "item": k, "gold": g, "system": y} for s, g, y, c, k in rows] + \
                [{"split": s, "case": c, "item": f"(no gold item) {l}: {v[:60]}", "gold": "-", "system": y} for s, y, c, l, v in extra]
            detail["bid_leveling"] = [{"split": s, "vendor": v, "scope": sid, "gold": g, "system": y} for s, g, y, v, sid in brows]
    results["cases"] = {"spec_pairs": len(GOLD["spec_cases"]), "spec_items": sum(len(c["items"]) for c in GOLD["spec_cases"]),
                        "bids": len(GOLD["bid_cases"]), "bid_items": sum(len(c["gold"]) for c in GOLD["bid_cases"])}
    bins = [(0.0, 0.5), (0.5, 0.7), (0.7, 1.01)]
    cal = {}
    for sp in ("dev", "seen", "heldout", "heldout2"):
        cal[sp] = {}
        for lo, hi in bins:
            R = [x for x in CONF if x[0] == sp and lo <= x[3] < hi]
            cal[sp]["%.1f-%.1f" % (lo, min(hi, 1.0))] = {"n": len(R), "correct": sum(1 for x in R if x[1] == x[2])}
    results["confidence_bins_generic_uncapped"] = cal
    results["confidence_cap"] = {"cap": align.PDF_CONF_CAP, "rows_at_or_above_0.7_uncapped": sum(1 for x in CONF if x[3] >= 0.7),
                                 "rows_at_or_above_0.7_capped": sum(1 for x in CONF if min(x[3], align.PDF_CONF_CAP) >= 0.7)}
    results["findings_flood_generic"] = {sp: {"pairs": sum(1 for x in FLOOD if x[0] == sp), "requirement_rows": sum(x[1] for x in FLOOD if x[0] == sp),
                                              "findings_surfaced_now": sum(x[2] for x in FLOOD if x[0] == sp)} for sp in ("dev", "seen", "heldout", "heldout2")}
    (HERE / "results.json").write_text(json.dumps({"summary": results, "detail": detail}, indent=1))
    md = ["| Specialist | Mode | Split | Gold items | Finding class | Precision (all findings) | Precision (gold items only) | Recall | TP / FP / FN | Status accuracy |", "|---|---|---|---|---|---|---|---|---|---|"]
    for sp_name, key, classes in (("spec_compliance", "spec_compliance", ("deviate", "missing")), ("bid_leveling", "bid_leveling", ("excluded", "not_addressed"))):
        for mode in (("pipeline", "generic", "raw") if key == "spec_compliance" else ("pipeline", "raw")):
            for split in ("dev", "seen", "heldout", "heldout2", "all"):
                t = results[key][mode][split]
                for i, cls in enumerate(classes):
                    c = t[cls]
                    acc = t["status_accuracy"]
                    md.append(f"| {sp_name if i == 0 else ''} | {mode if i == 0 else ''} | {split if i == 0 else ''} | {t['gold_items'] if i == 0 else ''} | {cls} | {fmt(c['precision'])} | {fmt(c.get('precision_gold_only', c['precision']))} | {fmt(c['recall'])} | {c['tp']} / {c['fp']} / {c['fn']} | {(str(acc['correct']) + ' / ' + str(acc['n'])) if i == 0 else ''} |")
    (HERE / "results.md").write_text("\n".join(md) + "\n")
    md += ["", "Generic mode confidence calibration (uncapped confidence of matched gold items, rows correct / rows):", "", "| Split | conf 0.0-0.5 | 0.5-0.7 | 0.7-1.0 |", "|---|---|---|---|"]
    for sp, b in cal.items():
        md.append("| %s | %s |" % (sp, " | ".join("%d / %d" % (v["correct"], v["n"]) for v in b.values())))
    md += ["", "Findings surfaced (generic mode). Before, every requirement row was a finding; now only comply and deviate rows are, and unclear and missing rows are one grouped handoff per pair:", "", "| Split | Pairs | Requirement rows (old findings) | Findings now |", "|---|---|---|---|"]
    for sp, v in results["findings_flood_generic"].items():
        md.append(f"| {sp} | {v['pairs']} | {v['requirement_rows']} | {v['findings_surfaced_now']} |")
    cc = results["confidence_cap"]
    md += ["", f"Cap effect: with the PDF cap ({cc['cap']}), rows at confidence >= 0.7 go from {cc['rows_at_or_above_0.7_uncapped']} to {cc['rows_at_or_above_0.7_capped']}."]
    (HERE / "results.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    print(json.dumps(results["cases"]))


if __name__ == "__main__":
    main()
