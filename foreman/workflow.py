"""The conductor: runs the specialists as one procurement workflow.

Goal in -> award memo out, with every step logged, state saved to disk, and a human gate
before anything that cannot be undone (the award itself).

Steps, in order:
  prequal    one scorecard per vendor
  compliance one spec check per bid's submittal
  leveling   level bids using the two results above
  lead_time  historical range for the category, checked against the need-by date
  risk       delivery risk for existing POs PLUS the pending award as a hypothetical PO
  discovery  only when the recommended bid is not clean (conditional step)
  memo       combine everything; opens the AWARD gate for a person

Restart safety: each step stores a hash of its inputs. On re-run, a finished step with
the same inputs is skipped, never repeated. `crash_after` simulates a crash to prove it.
"""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import bid_leveling, delivery_risk, discovery, lead_time, llm, prequal, spec_compliance
from .common import add_days, iso, parse_date
from .schema import validate_envelope

STEPS = ["prequal", "compliance", "leveling", "lead_time", "risk", "discovery", "memo"]


class SimulatedCrash(Exception):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _hash(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]


class Run:
    def __init__(self, data_dir: Path, state_dir: Path):
        self.data = Path(data_dir)
        self.dir = Path(state_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.state_path = self.dir / "state.json"
        self.log_path = self.dir / "actions.jsonl"
        self.project = json.loads((self.data / "project.json").read_text())
        self.state = json.loads(self.state_path.read_text()) if self.state_path.exists() else {
            "project": self.project["name"], "goal": self.project["goal"], "steps": {}, "gates": {}, "started": _now()}

    # ---- persistence
    def save(self) -> None:
        self.state_path.write_text(json.dumps(self.state, indent=2, default=str))

    def log(self, event: str, **kw: Any) -> None:
        rec = {"ts": _now(), "event": event, **kw}
        with open(self.log_path, "a") as f:
            f.write(json.dumps(rec, default=str) + "\n")

    def read_log(self) -> List[Dict[str, Any]]:
        if not self.log_path.exists():
            return []
        return [json.loads(l) for l in self.log_path.read_text().splitlines() if l.strip()]

    # ---- helpers
    def txt(self, rel: str) -> str:
        return (self.data / rel).read_text()

    def vendors(self) -> List[str]:
        return sorted(p.stem for p in (self.data / "bids").glob("*.txt"))

    def _step(self, name: str, inputs: Any, fn, crash_after: Optional[str]) -> Any:
        h = _hash(inputs)
        prev = self.state["steps"].get(name)
        if prev and prev.get("status") == "done" and prev.get("input_hash") == h:
            self.log("step_skipped_already_done", step=name, input_hash=h)
            return prev["output"]
        self.log("step_start", step=name, input_hash=h)
        out = fn()
        self.state["steps"][name] = {"status": "done", "input_hash": h, "finished": _now(), "output": out}
        self.save()
        self.log("step_done", step=name)
        if crash_after == name:
            self.log("crash_simulated", after=name)
            raise SimulatedCrash(name)
        return out

    def _call(self, step: str, agent: str, env: Dict[str, Any]) -> Dict[str, Any]:
        errs = validate_envelope(env)
        self.log("specialist_call", step=step, agent=agent, status=env["status"], confidence=env["confidence"],
                 findings=len(env["findings"]), handoff=env["handoff"]["reasons"], schema_errors=errs,
                 latency_ms=env["run"]["latency_ms"])
        return env

    # ---- the workflow
    def execute(self, crash_after: Optional[str] = None) -> Dict[str, Any]:
        P = self.project
        vendors = self.vendors()
        as_of, dec = P["as_of"], P["decision_date"]
        spec_text = self.txt(P["spec"])
        self.log("workflow_start", goal=P["goal"], vendors=vendors)

        def do_prequal():
            return {v: self._call("prequal", "vendor_prequal",
                                  prequal.run(json.loads(self.txt(f"vendors/{v}.json")), as_of)) for v in vendors}
        pq = self._step("prequal", {"v": vendors, "d": [self.txt(f"vendors/{v}.json") for v in vendors], "as_of": as_of},
                        do_prequal, crash_after)

        def do_comp():
            return {v: self._call("compliance", "spec_compliance",
                                  spec_compliance.run(spec_text, self.txt(f"submittals/{v}.txt"), P["spec"], f"submittals/{v}.txt", v))
                    for v in vendors if (self.data / f"submittals/{v}.txt").exists()}
        comp = self._step("compliance", {"spec": spec_text, "s": [self.txt(f"submittals/{v}.txt") for v in vendors if (self.data / f"submittals/{v}.txt").exists()]},
                          do_comp, crash_after)

        bids = [{"vendor": v, "doc": f"bids/{v}.txt", "text": self.txt(f"bids/{v}.txt")} for v in vendors]

        def do_level():
            return self._call("leveling", "bid_leveling",
                              bid_leveling.run(P["scope"], bids, dec, P.get("need_by"), P.get("budget"), comp, pq))
        lev = self._step("leveling", {"b": bids, "scope": P["scope"], "dec": dec, "comp": _hash(comp), "pq": _hash(pq)},
                         do_level, crash_after)
        rec = (lev["result"].get("recommendation") or {}).get("vendor")
        rec_bid = next((b for b in lev["result"]["bids"] if b["vendor"] == rec), None)

        lt = None
        if rec:
            def do_lt():
                return self._call("lead_time", "lead_time",
                                  lead_time.run(self.txt("lead_history.csv"), P["category"], as_of, dec, rec, "lead_history.csv"))
            lt = self._step("lead_time", {"h": self.txt("lead_history.csv"), "c": P["category"], "v": rec, "dec": dec},
                            do_lt, crash_after)

        risk = None
        if rec and rec_bid:
            weeks = rec_bid.get("lead_weeks") or 0
            award_po = {"po_id": P["task_for_award"]["po_id"], "item": f"{P['category']} package (pending award)", "vendor": rec,
                        "promised_delivery": iso(add_days(parse_date(dec), weeks * 7)), "status": "pending",
                        "transit_days": "7", "last_update": dec, "need_on_site": P["task_for_award"]["need_on_site"],
                        "task_id": P["task_for_award"]["task_id"]}

            def do_risk():
                return self._call("risk", "delivery_risk", delivery_risk.run(
                    self.txt("schedule.csv"), self.txt("pos.csv"), self.txt("vendor_history.csv"), as_of, extra_pos=[award_po]))
            risk = self._step("risk", {"s": self.txt("schedule.csv"), "p": self.txt("pos.csv"), "h": self.txt("vendor_history.csv"), "po": award_po},
                              do_risk, crash_after)

        award_risk = next((i for i in (risk or {"result": {"ranked": []}})["result"]["ranked"]
                           if i["po_id"] == P["task_for_award"]["po_id"]), None)
        needs_alt = bool(rec and ((comp.get(rec) and comp[rec]["result"]["verdict"] != "approve") or
                                  (award_risk and award_risk["tier"] == "high")))
        disc = None
        if needs_alt:
            def do_disc():
                return self._call("discovery", "product_discovery",
                                  discovery.run(spec_text, self.txt("catalog.csv"), exclude_manufacturers=vendors, spec_name=P["spec"]))
            disc = self._step("discovery", {"spec": spec_text, "cat": self.txt("catalog.csv"), "ex": vendors}, do_disc, crash_after)
        else:
            self.log("step_not_needed", step="discovery", reason="recommended bid is clean and award delivery risk is not high")

        memo = self._memo(P, lev, rec, rec_bid, lt, risk, award_risk, disc, comp, pq)
        self.state["steps"]["memo"] = {"status": "done", "input_hash": _hash(memo), "finished": _now(), "output": memo}
        gate = self.state["gates"].get("award")
        if not gate or gate.get("memo_hash") != _hash(memo["decision"]):
            self.state["gates"]["award"] = {"status": "pending" if rec else "no_recommendation", "memo_hash": _hash(memo["decision"]),
                                            "opened": _now(), "vendor": rec,
                                            "question": f"Approve awarding to {rec}?" if rec else "No eligible bid. Decide how to proceed."}
            self.log("gate_opened", gate="award", vendor=rec)
        self.state["finished"] = _now()
        self.save()
        self.log("workflow_done", gate=self.state["gates"]["award"]["status"])
        return self.state

    # ---- memo
    def _memo(self, P, lev, rec, rec_bid, lt, risk, award_risk, disc, comp, pq) -> Dict[str, Any]:
        risks: List[Dict[str, Any]] = []
        for f in lev["findings"]:
            if f["status"] in ("risk", "gap") and rec and f["data"].get("vendor") == rec:
                risks.append({"severity": "medium", "text": f["claim"], "sources": f["sources"], "from": "bid_leveling"})
        if rec and comp.get(rec):
            for f in comp[rec]["findings"]:
                if f["status"] in ("deviate", "missing", "unclear"):
                    risks.append({"severity": "high" if f["status"] == "deviate" else "medium", "text": f["claim"],
                                  "sources": f["sources"], "from": "spec_compliance"})
        if rec and pq.get(rec):
            for f in pq[rec]["findings"]:
                if f["status"] in ("flag", "fail", "unknown"):
                    risks.append({"severity": "medium", "text": f["claim"], "sources": f["sources"], "from": "vendor_prequal"})
        lt_check = None
        if lt and lt["result"].get("prediction"):
            pr = lt["result"]["prediction"]
            nb = parse_date(P["need_by"])
            p90 = parse_date(pr["delivery_dates"]["p90"])
            p50 = parse_date(pr["delivery_dates"]["p50"])
            quoted = rec_bid.get("lead_weeks")
            lt_check = {"quoted_weeks": quoted, "history_weeks": pr["weeks"], "p50_date": iso(p50), "p90_date": iso(p90),
                        "need_by": P["need_by"], "p90_after_need_by": bool(p90 and nb and p90 > nb)}
            if lt_check["p90_after_need_by"]:
                risks.append({"severity": "high",
                              "text": f"History says {rec} deliveries run {pr['weeks']['p50']:g} weeks typically and up to {pr['weeks']['p90']:g} (p90): p90 arrival {iso(p90)} is after the need-by date {P['need_by']}, though the quote says {quoted:g} weeks",
                              "sources": lt["findings"][0]["sources"] if lt["findings"] else [], "from": "lead_time"})
        if award_risk:
            if award_risk["tier"] in ("high", "medium"):
                risks.append({"severity": award_risk["tier"], "text": f"Delivery risk for the award itself: {int(award_risk['probability_late']*100)}% chance of arriving after {award_risk['need_on_site']}",
                              "sources": next((f["sources"] for f in risk["findings"] if f["id"] == f"RISK-{award_risk['po_id']}"), []), "from": "delivery_risk"})
        other_risk = [i for i in (risk["result"]["ranked"] if risk else []) if i["po_id"] != P["task_for_award"]["po_id"] and i["tier"] == "high"]
        risks.sort(key=lambda r: {"high": 0, "medium": 1, "low": 2}.get(r["severity"], 3))
        open_q: List[str] = []
        for env in [lev] + list(comp.values()) + list(pq.values()) + ([lt] if lt else []) + ([risk] if risk else []) + ([disc] if disc else []):
            for r in env["handoff"]["reasons"]:
                tag = env["result"].get("vendor") or ""
                open_q.append(f"[{env['agent']}{(' ' + tag) if tag else ''}] {r}")
        decision: Dict[str, Any] = {
            "vendor": rec,
            "leveled_total": rec_bid["leveled_total"] if rec_bid else None,
            "budget": P.get("budget"),
            "within_budget": (rec_bid["leveled_total"] <= P["budget"]) if rec_bid and P.get("budget") else None,
        }
        why = []
        if rec_bid:
            why.append(f"Lowest leveled price among eligible bids: {rec_bid['leveled_total']:,.0f} (quoted base {rec_bid['base_total']:,.0f} plus {rec_bid['leveled_total'] - rec_bid['base_total']:,.0f} to cover scope the bid leaves out)")
            for b in lev["result"]["bids"]:
                if b["vendor"] != rec:
                    why.append(f"{b['vendor']}: leveled {b['leveled_total']:,.0f}" + (f", out because {'; '.join(b['disqualifiers'])}" if b["disqualifiers"] else ""))
        conf = lev["confidence"]
        if lt and lt["confidence"]:
            conf = min(conf, max(lt["confidence"], 0.3) + 0.2)
        high = [r for r in risks if r["severity"] == "high"]
        if high:
            conf = min(conf, 0.6)
        memo = {
            "headline": (f"Recommend {rec} at {rec_bid['leveled_total']:,.0f} leveled" if rec else "No award recommended: a person must decide"),
            "decision": decision, "confidence": round(conf, 2), "why": why, "risks": risks,
            "other_projects_at_risk": [{"po_id": i["po_id"], "item": i["item"], "probability_late": i["probability_late"], "float_days_at_p90": i["float_days_at_p90"]} for i in other_risk],
            "lead_time_check": lt_check,
            "alternates": [c for c in (disc["result"]["candidates"] if disc else []) if c["verdict"] != "not_equivalent"][:4],
            "open_questions": open_q,
            "next_actions": ([{"action": f"Send award notice to {rec}", "status": "waiting_for_human_approval", "irreversible": True},
                              {"action": "Request missing/unclear items from the supplier before order release", "status": "ready_to_draft", "irreversible": False}]
                             if rec else [{"action": "Escalate to buyer", "status": "waiting_for_human_approval", "irreversible": False}]),
            "generated": _now(),
        }
        text, model = llm.narrate(json.dumps({k: memo[k] for k in ("headline", "decision", "why", "risks", "open_questions")}, default=str)[:12000])
        if text:
            memo["narrative"] = {"text": text, "model": model, "note": "written by a language model from the structured memo above; it changes no numbers"}
        return memo

    # ---- human gate
    def decide(self, decision: str, by: str = "human", note: str = "") -> Dict[str, Any]:
        gate = self.state["gates"].get("award")
        if not gate:
            raise RuntimeError("no award gate is open: run the workflow first")
        if decision not in ("approve", "reject"):
            raise ValueError("decision must be approve or reject")
        if gate["status"] not in ("pending", "no_recommendation"):
            raise RuntimeError(f"gate already {gate['status']}")
        gate.update({"status": "approved" if decision == "approve" else "rejected", "decided_by": by, "decided": _now(), "note": note})
        self.log("gate_decision", gate="award", decision=decision, by=by, vendor=gate.get("vendor"))
        if decision == "approve":
            memo = self.state["steps"]["memo"]["output"]
            vendor = gate["vendor"]
            draft = (f"Subject: Award notice, {self.project['name']}\n\nHello {vendor} team,\n\n"
                     f"We intend to award the package to {vendor} at a leveled value of {memo['decision']['leveled_total']:,.0f}, subject to the open items below.\n"
                     + "".join(f"- {q}\n" for q in memo["open_questions"][:6]) + "\nPlease confirm by return.\n")
            self.state["award_notice_draft"] = {"to": vendor, "body": draft, "sent": False,
                                                "note": "Drafted only. Foreman never sends external messages itself."}
            self.log("draft_created", what="award_notice", to=vendor, sent=False)
        self.save()
        return gate
