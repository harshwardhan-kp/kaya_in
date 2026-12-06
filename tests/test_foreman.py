import json
import random
import shutil
import tempfile
import unittest
from pathlib import Path

from foreman import (bid_leveling, delivery_risk, discovery, lead_time, mcp_server, prequal,
                     spec_compliance)
from foreman.registry import TOOLS, call
from foreman.schema import finding, make_envelope, source, validate_envelope
from foreman.workflow import Run, SimulatedCrash

DATA = Path(__file__).resolve().parent.parent / "data"


def read(*p):
    return DATA.joinpath(*p).read_text()


class SchemaTests(unittest.TestCase):
    def test_finding_without_source_is_withheld_and_forces_handoff(self):
        env = make_envelope("x", {}, [finding("a", "claim", [], 0.9), finding("b", "ok", [source("d", "l")], 0.9)], 0.9)
        self.assertEqual(env["status"], "needs_human")
        self.assertEqual(len(env["findings"]), 1)
        self.assertEqual(len(env["unsupported"]), 1)
        self.assertEqual(validate_envelope(env), [])

    def test_every_tool_returns_valid_envelope_on_sample_data(self):
        spec, sub = read("alpha", "spec_26_13_00.txt"), read("alpha", "submittals", "Calder.txt")
        env = call("spec_compliance", {"spec_text": spec, "submittal_text": sub})
        self.assertEqual(validate_envelope(env), [])


class ComplianceTests(unittest.TestCase):
    def run_one(self, spec, sub):
        env = spec_compliance.run(spec, sub)
        return {r["requirement"]: r for r in env["result"]["requirements"]}, env

    def test_unit_conversion(self):
        rows, _ = self.run_one("Short-circuit rating: minimum 65 kA", "SCCR: 65000 A")
        self.assertEqual(rows["Short-circuit rating"]["status"], "comply")
        rows, _ = self.run_one("Delivery time: not more than 40 weeks", "Lead time: 11 months")
        self.assertEqual(rows["Delivery time"]["status"], "deviate")

    def test_deviation_cites_both_documents_with_lines(self):
        rows, env = self.run_one("A. Main bus ampacity: minimum 3000 A", "x\nMain bus rating: 2500 A")
        r = rows["Main bus ampacity"]
        self.assertEqual(r["status"], "deviate")
        self.assertEqual({s["doc"] for s in r["sources"]}, {"spec", "submittal"})
        self.assertEqual([s["locator"] for s in r["sources"]], ["line 1", "line 2"])

    def test_missing_is_not_guessed(self):
        rows, env = self.run_one("Warranty: minimum 24 months", "Frequency: 60 Hz")
        self.assertEqual(rows["Warranty"]["status"], "missing")
        self.assertEqual(env["status"], "needs_human")

    def test_unclear_when_unit_dimensions_differ(self):
        rows, _ = self.run_one("Delivery time: not more than 40 weeks", "Lead time: 5 kg")
        self.assertEqual(rows["Delivery time"]["status"], "unclear")

    def test_unknown_unit_compares_same_unit_only(self):
        rows, _ = self.run_one("Sound level: maximum 75 dBA at 7 m", "Sound level: 80 dBA at 7 m")
        self.assertEqual(rows["Sound level"]["status"], "deviate")
        rows, _ = self.run_one("Sound level: maximum 75 dBA at 7 m", "Sound level: 70 dBA at 7 m")
        self.assertEqual(rows["Sound level"]["status"], "comply")

    def test_class_numbers_are_not_compared_as_quantities(self):
        rows, _ = self.run_one("Metering: ANSI C12.20 Class 0.2", "Metering: ANSI C12.20 Class 0.5")
        self.assertEqual(rows["Metering"]["status"], "deviate")

    def test_supplier_exception_is_surfaced(self):
        env = spec_compliance.run("Frequency: 60 Hz", "Frequency: 60 Hz\nException: tested at supplier site only")
        self.assertEqual(env["result"]["verdict"], "review_exceptions")

    def test_no_built_in_answers_random_specs_flip_correctly(self):
        rnd = random.Random(7)
        for _ in range(60):
            need, have = rnd.randint(10, 500), rnd.randint(10, 500)
            env = spec_compliance.run(f"Widget capacity: minimum {need} kW", f"Capacity of widget: {have} kW")
            st = env["result"]["requirements"][0]["status"]
            self.assertEqual(st, "comply" if have >= need else "deviate", (need, have))


BID_A = """Vendor: A
Date: 2026-12-01
Validity: 30 days
Delivery: 20 weeks, delivered
SCOPE INCLUDED
- Widget assembly | 1 | 100,000
- Freight to site | 1 | 5,000
EXCLUSIONS
- Training
"""
BID_B = """Vendor: B
Date: 2026-12-01
Validity: 30 days
Delivery: 20 weeks, delivered
SCOPE INCLUDED
- Widget assembly | 1 | 104,000
- Freight to site | 1 | 6,000
- Operator training | 1 | 3,000
"""
SCOPE = [{"id": "1", "description": "Widget assembly"}, {"id": "2", "description": "Freight to site"},
         {"id": "3", "description": "Operator training"}]


class LevelingTests(unittest.TestCase):
    def test_gap_priced_only_from_other_bids(self):
        env = bid_leveling.run(SCOPE, [{"vendor": "A", "text": BID_A}, {"vendor": "B", "text": BID_B}], "2026-12-07")
        A = next(b for b in env["result"]["bids"] if b["vendor"] == "A")
        self.assertEqual(A["gap_adders"][0]["estimate"], 3000.0)
        self.assertEqual(A["leveled_total"], 108000.0)
        self.assertEqual(env["result"]["scope_matrix"]["A"]["3"], "excluded")

    def test_unpriceable_gap_hands_off_instead_of_inventing_a_price(self):
        a = BID_A.replace("EXCLUSIONS\n- Training\n", "EXCLUSIONS\n- Training\n- Freight\n").replace("- Freight to site | 1 | 5,000\n", "")
        b = BID_B.replace("- Operator training | 1 | 3,000\n", "")
        env = bid_leveling.run(SCOPE, [{"vendor": "A", "text": a}, {"vendor": "B", "text": b}], "2026-12-07")
        Bd = next(x for x in env["result"]["bids"] if x["vendor"] == "B")
        self.assertIn("3", Bd["unpriceable"])
        self.assertEqual(env["status"], "needs_human")

    def test_close_call_hands_off(self):
        b2 = BID_B.replace("104,000", "99,500")
        env = bid_leveling.run(SCOPE, [{"vendor": "A", "text": BID_A}, {"vendor": "B", "text": b2}], "2026-12-07", close_call_pct=10)
        self.assertEqual(env["status"], "needs_human")

    def test_expired_validity_disqualifies(self):
        old = BID_A.replace("2026-12-01", "2026-09-01")
        env = bid_leveling.run(SCOPE, [{"vendor": "A", "text": old}, {"vendor": "B", "text": BID_B}], "2026-12-07")
        self.assertEqual(env["result"]["recommendation"]["vendor"], "B")

    def test_sample_story(self):
        D = DATA / "alpha"
        P = json.loads(read("alpha", "project.json"))
        bids = [{"vendor": v, "text": read("alpha", "bids", f"{v}.txt")} for v in ("Voltara", "Northgrid", "Calder")]
        env = bid_leveling.run(P["scope"], bids, P["decision_date"], P["need_by"], P["budget"])
        m = env["result"]["scope_matrix"]
        self.assertEqual(m["Voltara"]["S4"], "excluded")
        self.assertEqual(m["Voltara"]["S5"], "excluded")
        self.assertEqual(m["Voltara"]["S7"], "not_addressed")
        self.assertEqual(env["result"]["recommendation"]["vendor"], "Voltara")
        self.assertTrue(all(f["sources"] for f in env["findings"]))


class LeadTimeRiskTests(unittest.TestCase):
    def test_refuses_with_too_little_history(self):
        csv = "category,vendor,order_date,delivery_date\nx,V,2025-01-01,2025-06-01\nx,V,2025-02-01,2025-07-01\n"
        env = lead_time.run(csv, "x", "2026-12-01")
        self.assertIsNone(env["result"]["prediction"])
        self.assertEqual(env["status"], "needs_human")

    def test_range_is_ordered(self):
        env = lead_time.run(read("alpha", "lead_history.csv"), "switchboard", "2026-12-07")
        w = env["result"]["prediction"]["weeks"]
        self.assertLessEqual(w["p10"], w["p50"])
        self.assertLessEqual(w["p50"], w["p90"])

    def test_risk_uses_vendor_history_and_falls_back_when_thin(self):
        hist = "vendor,po_id,promised,actual\n" + "\n".join(f"Slow,H{i},2026-01-01,2026-03-0{1 + i % 5}" for i in range(8)) + "\nFew,H9,2026-01-01,2026-01-02\n"
        sched = "task_id,name,need_on_site,po_id\nT1,t,2026-06-01,P1\nT2,t,2026-06-01,P2\n"
        pos = ("po_id,item,vendor,promised_delivery,status,transit_days,last_update\n"
               "P1,a,Slow,2026-05-20,open,5,2026-05-01\nP2,b,Few,2026-05-20,open,5,2026-05-01\n")
        env = delivery_risk.run(sched, pos, hist, "2026-05-02")
        by = {i["po_id"]: i for i in env["result"]["ranked"]}
        self.assertEqual(by["P1"]["tier"], "high")
        self.assertIn("all-vendor", by["P2"]["basis"])
        self.assertEqual(env["status"], "needs_human")


class PrequalDiscoveryTests(unittest.TestCase):
    def test_missing_evidence_is_unknown_not_pass(self):
        env = prequal.run({"vendor": "X"}, "2026-12-07")
        self.assertTrue(all(c["status"] == "unknown" for c in env["result"]["criteria"]))
        self.assertNotEqual(env["result"]["overall"], "pass")
        self.assertEqual(env["status"], "needs_human")

    def test_expired_license_fails_and_cites_source(self):
        d = json.loads(read("alpha", "vendors", "Calder.json"))
        d["license"]["value"]["expiry"] = "2026-01-01"
        env = prequal.run(d, "2026-12-07")
        self.assertEqual(env["result"]["overall"], "fail")
        lic = next(f for f in env["findings"] if f["id"] == "LICENSE")
        self.assertEqual(lic["sources"][0]["doc"], "state_license_lookup.pdf")

    def test_evidence_without_source_is_withheld(self):
        d = json.loads(read("alpha", "vendors", "Calder.json"))
        del d["emr"]["source"]
        env = prequal.run(d, "2026-12-07")
        self.assertEqual(env["status"], "needs_human")
        self.assertTrue(any(f["id"] == "SAFETY_EMR" for f in env.get("unsupported", [])))

    def test_discovery_only_returns_catalogue_rows(self):
        env = discovery.run(read("alpha", "spec_26_13_00.txt"), read("alpha", "catalog.csv"))
        names = {c["product"] for c in env["result"]["candidates"]}
        self.assertEqual(names, {"Arcwell AW-3000T", "Brightline BL-S32", "Cobalt Gear CG-3000", "Delmar DM-2500", "Everfield EF-3000S", "Fenwick FW-3000"})
        eq = [c for c in env["result"]["candidates"] if c["verdict"] == "equivalent"]
        self.assertEqual({c["manufacturer"] for c in eq}, {"Arcwell", "Brightline"})


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_restart_skips_finished_steps_and_matches_a_clean_run(self):
        a = Run(DATA / "alpha", self.tmp / "a")
        with self.assertRaises(SimulatedCrash):
            a.execute(crash_after="leveling")
        resumed = Run(DATA / "alpha", self.tmp / "a")
        resumed.execute()
        events = resumed.read_log()
        skipped = [e["step"] for e in events if e["event"] == "step_skipped_already_done"]
        self.assertEqual(skipped, ["prequal", "compliance", "leveling"])
        calls_per_step = {}
        for e in events:
            if e["event"] == "specialist_call":
                calls_per_step[e["step"]] = calls_per_step.get(e["step"], 0) + 1
        self.assertEqual(calls_per_step["prequal"], 3)  # not repeated after restart
        clean = Run(DATA / "alpha", self.tmp / "b")
        clean.execute()
        self.assertEqual(resumed.state["steps"]["memo"]["output"]["decision"], clean.state["steps"]["memo"]["output"]["decision"])

    def test_award_gate_blocks_until_human_approves_and_nothing_is_sent(self):
        r = Run(DATA / "alpha", self.tmp / "g")
        r.execute()
        self.assertEqual(r.state["gates"]["award"]["status"], "pending")
        self.assertNotIn("award_notice_draft", r.state)
        r.decide("approve", by="test")
        self.assertEqual(r.state["gates"]["award"]["status"], "approved")
        self.assertFalse(r.state["award_notice_draft"]["sent"])
        with self.assertRaises(RuntimeError):
            r.decide("reject")
        r2 = Run(DATA / "alpha", self.tmp / "g")
        r2.execute()  # re-running must not reopen an approved gate
        self.assertEqual(r2.state["gates"]["award"]["status"], "approved")

    def test_unseen_dataset_bravo_runs_end_to_end(self):
        r = Run(DATA / "bravo", self.tmp / "bravo")
        r.execute()
        memo = r.state["steps"]["memo"]["output"]
        self.assertEqual(memo["decision"]["vendor"], "Meridian")
        for step, out in r.state["steps"].items():
            if step in ("memo",):
                continue
            outs = out["output"].values() if "agent" not in out["output"] else [out["output"]]
            for env in outs:
                self.assertEqual(validate_envelope(env), [], step)

    def test_every_risk_in_memo_has_a_source(self):
        r = Run(DATA / "alpha", self.tmp / "s")
        r.execute()
        memo = r.state["steps"]["memo"]["output"]
        self.assertTrue(memo["risks"])
        self.assertTrue(all(x["sources"] for x in memo["risks"]))


class LlmHookTests(unittest.TestCase):
    def test_narrative_is_separate_and_changes_nothing(self):
        import os, threading
        from http.server import BaseHTTPRequestHandler, HTTPServer

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                body = json.dumps({"choices": [{"message": {"content": "Short test summary."}}]}).encode()
                self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

            def log_message(self, *a):
                pass
        srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        tmp = Path(tempfile.mkdtemp())
        try:
            plain = Run(DATA / "alpha", tmp / "p"); plain.execute()
            os.environ["FOREMAN_LLM_URL"] = f"http://127.0.0.1:{srv.server_port}/v1"
            with_llm = Run(DATA / "alpha", tmp / "l"); with_llm.execute()
        finally:
            os.environ.pop("FOREMAN_LLM_URL", None); srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)
        a, b = plain.state["steps"]["memo"]["output"], with_llm.state["steps"]["memo"]["output"]
        self.assertNotIn("narrative", a)
        self.assertEqual(b["narrative"]["text"], "Short test summary.")
        for k in ("decision", "why", "risks", "confidence", "open_questions"):
            self.assertEqual(a[k], b[k])

    def test_unreachable_model_falls_back_silently(self):
        import os
        os.environ["FOREMAN_LLM_URL"] = "http://127.0.0.1:9/v1"
        tmp = Path(tempfile.mkdtemp())
        try:
            r = Run(DATA / "alpha", tmp / "x"); r.execute()
        finally:
            os.environ.pop("FOREMAN_LLM_URL", None); shutil.rmtree(tmp, ignore_errors=True)
        self.assertNotIn("narrative", r.state["steps"]["memo"]["output"])


class McpTests(unittest.TestCase):
    def test_handshake_list_and_call(self):
        r = mcp_server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertIn("tools", r["result"]["capabilities"])
        names = {t["name"] for t in mcp_server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]}
        self.assertEqual(names, set(TOOLS) | {"run_procurement_workflow"})
        out = mcp_server.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                 "params": {"name": "lead_time", "arguments": {"history_csv": read("alpha", "lead_history.csv"), "category": "switchboard", "as_of": "2026-12-07"}}})
        self.assertFalse(out["result"]["isError"])
        self.assertEqual(out["result"]["structuredContent"]["agent"], "lead_time")

    def test_bad_call_is_an_error_not_a_crash(self):
        out = mcp_server.handle({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "bid_leveling", "arguments": {}}})
        self.assertTrue(out["result"]["isError"])


if __name__ == "__main__":
    unittest.main()
