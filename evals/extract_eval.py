"""Measure the optional open-weight extractor on 4 hand-written messy documents (evals/extract_docs/).

  FOREMAN_LLM_URL=http://127.0.0.1:8099/v1 FOREMAN_LLM_MODEL=qwen2.5-0.5b-instruct python evals/extract_eval.py

Ground truth is written by hand below. For each expected fact we check whether an ACCEPTED item has a
label matching the regex and a value containing the expected text. `traps` are facts a careless reader
gets wrong (for example a warranty that is only 24 months at extra cost); an accepted item matching a
trap's wrong value is counted as `wrong`. Items the verbatim-quote check rejected are counted separately.
"""
import json, os, re, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from foreman import extract_llm

D = Path(__file__).resolve().parent / "extract_docs"
# (label regex, text the value must contain)
TRUTH = {
    "switchboard_email.txt": {"facts": [("voltage", "480"), ("bus|ampacity|current", "3,200"), ("short|withstand|sccr", "65"),
                                        ("enclosure", "nema 3r"), ("listing|listed|standard|ul", "891"), ("deliver|lead|ship", "38"),
                                        ("warranty", "12")],
                              "traps": [("warranty", "24"), ("bus.*material|material", "copper")]},
    "chiller_datasheet.txt": {"facts": [("capacity", "450"), ("efficiency|eer", "10.2"), ("sound", "78"), ("voltage", "460"),
                                        ("refrigerant", "134a"), ("lead|deliver", "30"), ("warranty", "24")], "traps": []},
    "laptop_quote.txt": {"facts": [("display|screen", "14"), ("memory|ram", "16"), ("ssd|storage", "512"), ("battery", "11"),
                                   ("weigh", "1.4"), ("deliver|lead", "5"), ("warranty", "36")], "traps": []},
    "transformer_notes.txt": {"facts": [("kva|rating|capacity", "2500"), ("impedance", "5.75"), ("deliver|lead", "52"),
                                        ("oil|fluid", "fr3"), ("loss|doe", "2016")], "traps": [("warranty", "")]},
}


def hit(items, lab, val):
    return any(re.search(lab, i["label"], re.I) and val.lower() in i["value"].lower().replace(" ", "") + " " + i["value"].lower() for i in items)


def main():
    out, tot = [], {"expected": 0, "found": 0, "accepted": 0, "rejected": 0, "wrong": 0, "wall": 0.0, "pt": 0, "ct": 0}
    for name, tr in TRUTH.items():
        text = (D / name).read_text()
        env = extract_llm.run(text, name)
        r = env["result"]
        acc = r["accepted"]
        found = [f for f in tr["facts"] if hit(acc, *f)]
        wrong = [t for t in tr["traps"] if t[1] and hit(acc, *t)]
        mr = r.get("model_run") or {}
        out.append({"doc": name, "expected": len(tr["facts"]), "found": len(found), "missed": [f[0] for f in tr["facts"] if f not in found],
                    "accepted": len(acc), "rejected": len(r["rejected"]), "wrong_trap_values_accepted": [t[0] for t in wrong],
                    "rejected_reasons": [x["reason"] for x in r["rejected"]], "model_run": mr, "accepted_items": acc})
        tot["expected"] += len(tr["facts"]); tot["found"] += len(found); tot["accepted"] += len(acc)
        tot["rejected"] += len(r["rejected"]); tot["wrong"] += len(wrong)
        tot["wall"] += mr.get("wall_seconds") or 0; tot["pt"] += mr.get("prompt_tokens") or 0; tot["ct"] += mr.get("completion_tokens") or 0
        print(f"{name}: found {len(found)}/{len(tr['facts'])}, accepted {len(acc)}, rejected {len(r['rejected'])}, wrong {wrong}, {mr.get('wall_seconds')}s")
    summ = {"model": os.environ.get("FOREMAN_LLM_MODEL"), "docs": len(TRUTH), **tot, "recall": round(tot["found"] / tot["expected"], 2),
            "wall_seconds_per_doc": round(tot["wall"] / len(TRUTH), 1)}
    print(json.dumps(summ))
    Path(__file__).with_name(f"extract_eval_{re.sub(r'[^a-z0-9.]+', '_', (summ['model'] or 'none').lower())}.json").write_text(json.dumps({"summary": summ, "docs": out}, indent=1))


if __name__ == "__main__":
    main()
