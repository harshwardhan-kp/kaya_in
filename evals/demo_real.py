"""Real-input demo: three public PDF pairs through the switchgear pipeline, shown next to the hand labels.

  python evals/fetch.py && python evals/demo_real.py > docs/real_docs_demo.md

These pairs are DEV data: the vocabulary pipeline was written while reading them, so this shows the path working
on real PDFs, not generalisation (see evals/results.md for held-out numbers).
"""
import re, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import run_eval as E

PAIRS = ["spec_nu_swbd__ds_siemens_rapidsbx", "spec_nu_swbd__ds_noark_mxs", "spec_nu_swbd__ds_modular_ul891"]
print("# Real PDFs through `foreman.ingest` + `spec_compliance` (switchgear vocabulary, dev pairs)\n")
print("Spec: Northwestern University Section 26 2413 Switchboards (public PDF). Hand labels: `evals/data/gold.json`. Only labelled items are shown; the system also reports other lines.\n")
tot = ok = 0
for c in E.GOLD["spec_cases"]:
    if c["id"] not in PAIRS:
        continue
    spec_t = E.ingest_doc(c["spec"], "spec")["text"]
    d = E.ingest_doc(c["datasheet"], "datasheet")
    from foreman import spec_compliance, ingest
    res = spec_compliance.run(spec_t, d["text"], c["spec"], c["datasheet"], canonical=ingest.CANONICAL, list_valued=ingest.LIST_VALUED,
                              soft=ingest.SOFT, mentioned=ingest.mention_checker(d["raw"]))["result"]
    print(f"## {c['datasheet']}\n\n| Requirement | System | Label | Match |\n|---|---|---|---|")
    for it in c["items"]:
        sysst = "not found"
        for r in res["requirements"]:
            if (not it["label"].startswith("(")) and E.ingest._canon_label(r["requirement"]) == it["label"] and re.search(it["value_re"], r["spec_value"], re.I):
                sysst = r["status"]; break
        g = it["gold"]; tot += 1; ok += sysst == g
        print(f"| {it['key']} | {sysst} | {g} | {'yes' if sysst == g else 'no'} |")
    print()
print(f"**{ok} of {tot} labelled items agree with the hand label.** Dev pairs, tuned: not a held-out result.")
