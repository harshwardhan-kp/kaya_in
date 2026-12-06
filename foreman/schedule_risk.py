"""Schedule-driven delivery risk: which late deliveries actually move the project end date.

`delivery_risk` asks "will this PO miss its own need-on-site date?". This specialist asks the
question a project manager cares about: given the task network (who waits for whom), which
purchase orders drive the finish date, and how likely is the project to miss its deadline?

Inputs (CSV text):
  tasks:    task_id,name,duration_days,predecessors,po_id,start_no_earlier
            predecessors: task ids separated by ';'. po_id: the PO the task waits for (optional).
            start_no_earlier: optional YYYY-MM-DD.
  pos:      po_id,item,vendor,promised_delivery,status,transit_days,last_update
  history:  vendor,po_id,promised,actual           (the vendor's own past slip)
  extra_pos: hypothetical POs (for example a pending award), same columns as pos.

Method (all of it deterministic given the seed):
1. Critical-path forward pass. A task starts at the latest of: its predecessors' finish, its
   PO's arrival, its start_no_earlier, and the as-of date. Project finish = latest task finish.
2. Three fixed scenarios: every PO on its promised date, on its p50 slip, on its p90 slip.
3. Monte Carlo (default 2000 runs, seeded): each PO's arrival = promised + a slip drawn from the
   vendor's own history (all-vendor history when it has fewer than 4 deliveries, and it says so)
   + transit days. Report p10/p50/p90 project finish and P(finish after the deadline).
4. Criticality: in each run, walk back from the last task along whichever constraint set its
   start. A PO's criticality is the share of runs where it sits on that chain.
5. Sensitivity: project delay in days if that one PO alone arrives at its p90 slip and
   everything else arrives on its promised date.

Limits: durations are taken as given (no duration uncertainty), slips are independent across POs
(correlated delays would widen the range), and the empirical history is small. It is a ranking
aid, not a forecast.
"""
from __future__ import annotations

import random
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Tuple

from .common import add_days, iso, parse_date, read_csv_text
from .schema import Timer, finding, make_envelope, source

AGENT = "schedule_risk"
MIN_VENDOR_HISTORY = 4


def _q(vals: List[int], q: float) -> int:
    s = sorted(vals)
    return s[min(len(s) - 1, int(round(q * (len(s) - 1))))]


def _topo(tasks: Dict[str, Dict[str, Any]]) -> Optional[List[str]]:
    order, state = [], {}

    def visit(t: str) -> bool:
        if state.get(t) == 1:
            return False  # cycle
        if state.get(t) == 2:
            return True
        state[t] = 1
        for p in tasks[t]["preds"]:
            if not visit(p):
                return False
        state[t] = 2
        order.append(t)
        return True
    for t in tasks:
        if not visit(t):
            return None
    return order


def _forward(tasks, order, arrival: Dict[str, date], as_of: date):
    """-> (finish per task, binding constraint per task: ('pred', id) | ('po', po) | ('date', None))"""
    start, fin, bind = {}, {}, {}
    for t in order:
        k = tasks[t]
        cands: List[Tuple[date, Tuple[str, Optional[str]]]] = [(as_of, ("date", None))]
        if k["not_before"]:
            cands.append((k["not_before"], ("date", None)))
        if k["po"] and k["po"] in arrival:
            cands.append((arrival[k["po"]], ("po", k["po"])))
        for p in k["preds"]:
            cands.append((fin[p], ("pred", p)))
        s, b = max(cands, key=lambda x: x[0])
        # prefer a real constraint over the as-of floor on ties
        for d, bb in cands:
            if d == s and bb[0] != "date":
                b = bb
                break
        start[t], fin[t], bind[t] = s, s + timedelta(days=k["dur"]), b
    return fin, bind


def _chain(tasks, fin, bind) -> Tuple[List[str], List[str]]:
    """Walk back from the last-finishing task. -> (task ids on the chain, PO ids that set a start on it)."""
    t = max(fin, key=lambda x: (fin[x], x))
    tids, pos = [t], []
    while True:
        kind, ref = bind[t]
        if kind == "po":
            pos.append(ref)
            break
        if kind == "pred":
            t = ref
            tids.append(t)
            continue
        break
    return tids[::-1], pos


def run(tasks_csv: str, pos_csv: str, history_csv: str, as_of: str, deadline: str,
        extra_pos: Optional[List[Dict[str, Any]]] = None, n_sims: int = 2000, seed: int = 7,
        tasks_name: str = "tasks.csv", pos_name: str = "pos.csv", history_name: str = "vendor_history.csv") -> Dict[str, Any]:
    t0 = Timer()
    ao, dl = parse_date(as_of), parse_date(deadline)
    reasons: List[str] = []
    if not ao or not dl:
        return make_envelope(AGENT, {"error": "as_of and deadline must be dates (YYYY-MM-DD)"}, [], 0.0, ["bad dates"], t0)

    trows = read_csv_text(tasks_csv)
    tasks: Dict[str, Dict[str, Any]] = {}
    for i, r in enumerate(trows, start=2):
        tid = r.get("task_id")
        if not tid:
            continue
        try:
            dur = int(float(r.get("duration_days") or 0))
        except ValueError:
            reasons.append(f"{tid}: duration_days is not a number, treated as 0")
            dur = 0
        tasks[tid] = {"id": tid, "name": r.get("name", ""), "dur": dur, "preds": [p.strip() for p in (r.get("predecessors") or "").split(";") if p.strip()],
                      "po": r.get("po_id") or None, "not_before": parse_date(r.get("start_no_earlier")), "row": i,
                      "raw": ",".join(r.values())}
    unknown = sorted({p for k in tasks.values() for p in k["preds"] if p not in tasks})
    if unknown or not tasks:
        return make_envelope(AGENT, {"error": f"unknown predecessor task(s): {unknown}" if unknown else "no tasks"}, [], 0.0,
                             ["the task network is not usable: fix predecessors"], t0)
    order = _topo(tasks)
    if order is None:
        return make_envelope(AGENT, {"error": "the task network has a dependency cycle"}, [], 0.0, ["dependency cycle in tasks"], t0)

    # purchase orders
    pos: Dict[str, Dict[str, Any]] = {}
    for i, r in enumerate(read_csv_text(pos_csv), start=2):
        pos[r["po_id"]] = {**r, "_doc": pos_name, "_loc": f"row {i}"}
    for j, e in enumerate(extra_pos or [], start=1):
        pos[e["po_id"]] = {**{k: str(v) for k, v in e.items()}, "_doc": "pending_award", "_loc": "pending award"}
    slips: Dict[str, List[Tuple[int, int, str]]] = {}
    for i, r in enumerate(read_csv_text(history_csv), start=2):
        p, a = parse_date(r.get("promised")), parse_date(r.get("actual"))
        if p and a:
            slips.setdefault(r.get("vendor", "").lower(), []).append(((a - p).days, i, ",".join(r.values())))
    all_slips = [s for v in slips.values() for s in v]

    po_info: Dict[str, Dict[str, Any]] = {}
    for tid, k in tasks.items():
        po = k["po"]
        if not po:
            continue
        r = pos.get(po)
        if not r:
            reasons.append(f"{tid} waits for {po}, which is not in the PO list: no delivery constraint applied")
            continue
        if r.get("status", "").lower() in ("delivered", "closed"):
            continue
        promised = parse_date(r.get("promised_delivery"))
        if not promised:
            reasons.append(f"{po}: no promised date, no delivery constraint applied")
            continue
        transit = int(float(r.get("transit_days") or 0))
        vh = slips.get(r.get("vendor", "").lower(), [])
        pool, basis = (vh, f"{r.get('vendor')} own history ({len(vh)} deliveries)") if len(vh) >= MIN_VENDOR_HISTORY else (
            all_slips, f"all-vendor history ({len(all_slips)} deliveries): {r.get('vendor')} has only {len(vh)}")
        if not pool:
            reasons.append(f"{po}: no delivery history at all, no slip modelled")
            pool = [(0, 0, "")]
            basis = "no history: promised date used as is"
        if len(vh) < MIN_VENDOR_HISTORY:
            reasons.append(f"{po}: thin vendor history, used the all-vendor slip pattern")
        sl = [x[0] for x in pool]
        po_info[po] = {"po": po, "task": tid, "item": r.get("item"), "vendor": r.get("vendor"), "promised": promised, "transit": transit,
                       "slips": sl, "pool": pool, "basis": basis, "row": r}

    def arrivals(kind: str) -> Dict[str, date]:
        out = {}
        for po, i in po_info.items():
            sl = 0 if kind == "promised" else _q(i["slips"], 0.5 if kind == "p50" else 0.9)
            out[po] = i["promised"] + timedelta(days=sl + i["transit"])
        return out

    def finish_of(arr):
        fin, bind = _forward(tasks, order, arr, ao)
        return max(fin.values()), fin, bind

    f_prom, fin_prom, bind_prom = finish_of(arrivals("promised"))
    f_p50, _, _ = finish_of(arrivals("p50"))
    f_p90, _, _ = finish_of(arrivals("p90"))

    rng = random.Random(seed)
    finishes: List[date] = []
    crit = {po: 0 for po in po_info}
    chain_count: Dict[Tuple[str, ...], int] = {}
    for _ in range(n_sims):
        arr = {po: i["promised"] + timedelta(days=rng.choice(i["slips"]) + i["transit"]) for po, i in po_info.items()}
        fin, bind = _forward(tasks, order, arr, ao)
        finishes.append(max(fin.values()))
        tids, cpos = _chain(tasks, fin, bind)
        for po in cpos:
            crit[po] += 1
        chain_count[tuple(tids)] = chain_count.get(tuple(tids), 0) + 1
    finishes.sort()
    qd = lambda q: finishes[min(len(finishes) - 1, int(round(q * (len(finishes) - 1))))]  # noqa: E731
    p_late = sum(1 for f in finishes if f > dl) / len(finishes)
    last = max(fin_prom, key=lambda x: (fin_prom[x], x))

    sens = {}
    base_arr = arrivals("promised")
    for po, i in po_info.items():
        a = dict(base_arr)
        a[po] = i["promised"] + timedelta(days=_q(i["slips"], 0.9) + i["transit"])
        sens[po] = (finish_of(a)[0] - f_prom).days

    ranked = []
    for po, i in po_info.items():
        ranked.append({"po_id": po, "item": i["item"], "vendor": i["vendor"], "task_id": i["task"], "task": tasks[i["task"]]["name"],
                       "promised": iso(i["promised"]), "criticality": round(crit[po] / n_sims, 3),
                       "project_delay_days_if_p90_slip": sens[po], "basis": i["basis"]})
    ranked.sort(key=lambda x: (-x["criticality"], -x["project_delay_days_if_p90_slip"], x["po_id"]))
    top_chain = max(chain_count.items(), key=lambda kv: kv[1])

    findings: List[Dict[str, Any]] = []
    task_src = lambda tid: source(tasks_name, f"row {tasks[tid]['row']}", tasks[tid]["raw"])  # noqa: E731
    chain_ids = list(top_chain[0])
    findings.append(finding(
        "SCHED-PROJECT",
        f"Project finish: {iso(f_prom)} if every PO arrives as promised, p50 {iso(qd(0.5))}, p90 {iso(qd(0.9))} from {n_sims} runs on each vendor's own slip history. "
        f"Chance of finishing after {iso(dl)}: {round(p_late * 100)}%. Most common critical chain: {' -> '.join(chain_ids)}.",
        [task_src(t) for t in chain_ids[:4]], min(0.8, 0.3 + len(all_slips) / 150),
        "high" if p_late >= 0.5 else "medium" if p_late >= 0.2 else "low",
        {"probability_late": round(p_late, 3), "deadline": iso(dl), "finish_promised": iso(f_prom), "finish_p10": iso(qd(0.1)),
         "finish_p50": iso(qd(0.5)), "finish_p90": iso(qd(0.9)), "scenarios": {"promised": iso(f_prom), "all_p50": iso(f_p50), "all_p90": iso(f_p90)}}))
    for r in ranked:
        if r["criticality"] < 0.2 and r["project_delay_days_if_p90_slip"] <= 0:
            continue
        i = po_info[r["po_id"]]
        findings.append(finding(
            f"SCHED-{r['po_id']}",
            f"{r['item']} ({r['po_id']}, {r['vendor']}) sets the start of '{r['task']}' and sits on the critical chain in {round(r['criticality'] * 100)}% of runs. "
            f"If it alone slips to its p90, the project end moves {r['project_delay_days_if_p90_slip']} days.",
            [source(i["row"]["_doc"], i["row"]["_loc"], ",".join(str(v) for k, v in i["row"].items() if not k.startswith("_"))), task_src(r["task_id"])]
            + [source(history_name, f"row {x[1]}", x[2]) for x in i["pool"][:2] if x[1]],
            min(0.85, 0.35 + len(i["pool"]) / 30), "critical" if r["criticality"] >= 0.5 else "watch",
            {"po_id": r["po_id"], "criticality": r["criticality"]}))
    if p_late >= 0.2:
        reasons.append(f"{round(p_late * 100)}% chance of missing the {iso(dl)} deadline: a person must decide on expedite, resequencing or a date change")
    result = {"as_of": iso(ao), "deadline": iso(dl), "runs": n_sims, "seed": seed, "last_task": last,
              "finish": {"promised": iso(f_prom), "all_p50": iso(f_p50), "all_p90": iso(f_p90),
                         "mc_p10": iso(qd(0.1)), "mc_p50": iso(qd(0.5)), "mc_p90": iso(qd(0.9))},
              "probability_late": round(p_late, 3), "critical_chain": chain_ids,
              "critical_chain_share": round(top_chain[1] / n_sims, 3), "ranked_pos": ranked,
              "tasks": [{"task_id": k["id"], "name": k["name"], "start": iso(fin_prom[k["id"]] - timedelta(days=k["dur"])), "finish": iso(fin_prom[k["id"]]),
                         "waits_for_po": k["po"]} for k in (tasks[t] for t in order)],
              "assumptions": ["task durations are fixed as given", "PO slips are independent", "slip distribution = the vendor's own past (promised vs actual)"]}
    conf = findings[0]["confidence"]
    return make_envelope(AGENT, result, findings, conf, reasons, t0)
