"""Product discovery specialist: find true equivalents.

When a specified product is late or unavailable, search a catalogue for products that meet
the SAME spec. The catalogue is a CSV the buyer supplies (columns: manufacturer, model,
then one column per attribute named like the spec labels). Equivalence is judged with
the same engine as the compliance agent, so every claim cites the spec line and the
catalogue row. Only products in the catalogue are ever returned: nothing is invented.
"""
from __future__ import annotations

from typing import Any, Dict, List

from .common import read_csv_text
from .schema import Timer, finding, make_envelope, source
from .spec_compliance import Entry, check_entries, parse_kv

AGENT = "product_discovery"
SKIP_COLS = {"manufacturer", "model", "source_url", "notes"}


def run(spec_text: str, catalog_csv: str, exclude_manufacturers: List[str] | None = None,
        spec_name: str = "spec", catalog_name: str = "catalog.csv") -> Dict[str, Any]:
    t = Timer()
    reqs = parse_kv(spec_text, spec_name)
    rows = read_csv_text(catalog_csv)
    excl = {m.lower() for m in (exclude_manufacturers or [])}
    reasons: List[str] = []
    cands: List[Dict[str, Any]] = []
    findings: List[Dict[str, Any]] = []
    if not reqs:
        reasons.append("no requirement lines in the spec")
    for idx, r in enumerate(rows, start=2):
        if r.get("manufacturer", "").lower() in excl:
            continue
        entries = [Entry(catalog_name, idx, k, v, f"{k}={v}") for k, v in r.items()
                   if k.lower() not in SKIP_COLS and v]
        checks = check_entries(reqs, entries) if reqs else []
        c = {k: sum(1 for x in checks if x["status"] == k) for k in ("comply", "deviate", "missing", "unclear")}
        label = f"{r.get('manufacturer', '?')} {r.get('model', '?')}"
        verdict = ("equivalent" if c["deviate"] == 0 and c["missing"] == 0 and c["unclear"] == 0
                   else "near_match" if c["deviate"] + c["missing"] + c["unclear"] <= 2 and c["deviate"] <= 1
                   else "not_equivalent")
        cands.append({"product": label, "manufacturer": r.get("manufacturer"), "model": r.get("model"),
                      "catalog_row": idx, "verdict": verdict, "counts": c,
                      "falls_short": [{"requirement": x["requirement"], "status": x["status"], "why": x["explanation"]}
                                      for x in checks if x["status"] != "comply"],
                      "source_url": r.get("source_url") or None})
        if verdict != "not_equivalent":
            row_src = source(catalog_name, f"row {idx}", ",".join(f"{k}={v}" for k, v in r.items()))
            shortfalls = "; ".join(f"{x['requirement']} ({x['status']})" for x in checks if x["status"] != "comply")
            findings.append(finding(f"ALT-{idx}", f"{label}: {verdict.replace('_', ' ')}" + (f". Falls short on: {shortfalls}" if shortfalls else ". Meets every requirement in the spec"),
                                    [row_src] + [s for x in checks[:1] for s in x["sources"][:1]],
                                    0.85 if verdict == "equivalent" else 0.55, verdict,
                                    {"catalog_row": idx}))
    order = {"equivalent": 0, "near_match": 1, "not_equivalent": 2}
    cands.sort(key=lambda c: (order[c["verdict"]], c["counts"]["deviate"], c["counts"]["missing"]))
    if not any(c["verdict"] == "equivalent" for c in cands):
        reasons.append("no catalogue product meets every requirement: widen the catalogue or relax the spec with an engineer's sign-off")
    if any(c["verdict"] == "near_match" for c in cands):
        reasons.append("near matches need an engineer to accept the stated shortfalls")
    result = {"searched": len(rows), "excluded_manufacturers": sorted(excl), "candidates": cands}
    conf = 0.85 if any(c["verdict"] == "equivalent" for c in cands) else 0.4
    return make_envelope(AGENT, result, findings, conf, reasons, t)
