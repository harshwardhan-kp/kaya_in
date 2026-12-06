"""Tests for the MCP wire protocol, web vendor discovery, schedule risk, local-model extraction and the
non-electrical (laptop) example. None of them touches the network or needs a model: search, fetch and the
model are replaced by fakes, so what is tested is the code that decides what may be returned."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from foreman import extract_llm, schedule_risk, vendor_discovery
from foreman.registry import TOOLS
from foreman.schema import validate_envelope
from foreman.workflow import Run

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def read(*p):
    return DATA.joinpath(*p).read_text()


# ------------------------------------------------------------------ MCP over a real stdio process
class McpWireTests(unittest.TestCase):
    def talk(self, msgs):
        inp = "".join(json.dumps(m) + "\n" for m in msgs)
        out = subprocess.run([sys.executable, "-m", "foreman", "mcp"], cwd=ROOT, input=inp, capture_output=True, text=True, timeout=60)
        self.assertEqual(out.stderr, "")
        return [json.loads(l) for l in out.stdout.splitlines()]

    def test_version_negotiation_notifications_and_errors(self):
        r = self.talk([
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": {"protocolVersion": "1999-01-01"}},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "nope", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 5, "method": "bogus/method"},
        ])
        self.assertEqual(len(r), 5)  # the notification got no reply
        self.assertEqual(r[0]["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(r[1]["result"]["protocolVersion"], "2025-11-25")  # unknown version -> server's latest
        tools = {t["name"]: t for t in r[2]["result"]["tools"]}
        self.assertEqual(set(tools), set(TOOLS) | {"run_procurement_workflow"})
        self.assertTrue(tools["spec_compliance"]["annotations"]["readOnlyHint"])
        self.assertTrue(tools["vendor_discovery"]["annotations"]["openWorldHint"])
        self.assertEqual(r[3]["error"]["code"], -32602)
        self.assertEqual(r[4]["error"]["code"], -32601)


class DocToolsMcpTests(unittest.TestCase):
    def call(self, name, args):
        from foreman import mcp_server
        return mcp_server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}})["result"]

    def test_document_tools_are_registered_and_guard_inputs(self):
        self.assertIn("document_ingest", TOOLS)
        self.assertIn("document_check", TOOLS)
        r = self.call("document_ingest", {"kind": "spec", "text": "Warranty: minimum 24 months\nFrequency: 60 Hz"})
        self.assertFalse(r["isError"])
        self.assertIn("text", r["structuredContent"])
        self.assertTrue(self.call("document_ingest", {"kind": "nope", "text": "x"})["isError"])
        self.assertTrue(self.call("document_check", {"spec_pdf_base64": "!!", "datasheet_text": "x"})["isError"])
        import base64
        notpdf = base64.b64encode(b"hello").decode()
        self.assertIn("PDF", self.call("document_check", {"spec_pdf_base64": notpdf, "datasheet_text": "x"})["structuredContent"]["error"])
        big = base64.b64encode(b"%PDF" + b"0" * (12 * 1024 * 1024 + 1)).decode()
        self.assertIn("12 MB", self.call("document_ingest", {"kind": "spec", "pdf_base64": big})["structuredContent"]["error"])

    def test_document_check_returns_envelope(self):
        r = self.call("document_check", {"spec_text": "Warranty: minimum 24 months\nWeight: not more than 1.5 kg",
                                         "datasheet_text": "Warranty: 12 months\nWeight: 1.3 kg", "mode": "switchgear"})
        self.assertFalse(r["isError"])
        self.assertEqual(validate_envelope(r["structuredContent"]), [])
        st = {x["requirement"]: x["status"] for x in r["structuredContent"]["result"]["requirements"]}
        self.assertEqual(st["Warranty"], "deviate")


# ------------------------------------------------------------------ vendor discovery
PAGE = {
    "https://acme-boards.example/ul891": "Acme Boards\nWe build dead-front switchboards listed to UL 891 in Ohio.\nRatings through 4000 A.\n© 2026 Acme Boards, all rights reserved UL 891 switchboard",
    "https://other.example/home": "Other Co\nWe sell office chairs and desks.",
    "https://partial.example/x": "Partial Co\nOur switchboard line is available now.",
}


def fake_fetch(url):
    if url not in PAGE:
        return {"url": url, "error": "HTTPError: 404"}
    t = PAGE[url]
    return {"url": url, "final_url": url, "status": 200, "fetched_at": "2026-12-06T00:00:00+00:00", "text": t,
            "title": t.splitlines()[0], "site_name": "", "sha256": "x"}


def fake_search(q, limit=10):
    return [{"url": u, "title": "", "rank": i + 1, "engine": "fake"} for i, u in enumerate(
        ["https://en.wikipedia.org/wiki/Switchboard", "https://other.example/home", "https://partial.example/x",
         "https://acme-boards.example/ul891", "https://gone.example/404"])]


class VendorDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.env = vendor_discovery.run("q", ["switchboard", "UL 891"], search_fn=fake_search, fetch_fn=fake_fetch)

    def test_only_fetched_pages_and_verbatim_quotes(self):
        self.assertEqual(validate_envelope(self.env), [])
        names = [c["domain"] for c in self.env["result"]["candidates"]]
        self.assertEqual(names, ["acme-boards.example", "partial.example"])  # ranked by evidence, nothing else invented
        for c in self.env["result"]["candidates"]:
            text = PAGE[c["url"]]
            for e in c["evidence"]:
                self.assertIn(e["quote"], text)

    def test_footer_boilerplate_is_not_evidence(self):
        acme = self.env["result"]["candidates"][0]
        self.assertTrue(all("©" not in e["quote"] for e in acme["evidence"]))

    def test_excluded_skipped_and_always_human_review(self):
        r = self.env["result"]
        self.assertEqual(r["excluded"][0]["reason"], "encyclopaedia")
        self.assertEqual({s["url"] for s in r["skipped"]}, {"https://other.example/home", "https://gone.example/404"})
        self.assertEqual(self.env["status"], "needs_human")
        self.assertIn("WEB-SOURCED", self.env["handoff"]["reasons"][0])
        self.assertTrue(all(f["status"] == "web_sourced" and f["confidence"] <= 0.6 for f in self.env["findings"]))
        self.assertTrue(all(s.get("url") for f in self.env["findings"] for s in f["sources"]))

    def test_search_failure_returns_no_vendors(self):
        def boom(q, limit=10):
            raise RuntimeError("blocked")
        env = vendor_discovery.run("q", ["switchboard"], search_fn=boom, fetch_fn=fake_fetch)
        self.assertEqual(env["result"]["candidates"], [])
        self.assertEqual(env["findings"], [])
        self.assertEqual(env["status"], "needs_human")

    def test_html_to_text_and_urls_mode(self):
        t = vendor_discovery.html_to_text("<html><head><title>T</title><script>var x=1</script></head><body><h1>Hi</h1><p>UL&nbsp;891 &amp; more</p></body></html>")
        self.assertIn("UL 891 & more", t["text"])
        self.assertNotIn("var x", t["text"])
        env = vendor_discovery.run("", ["switchboard"], urls=["https://partial.example/x"], fetch_fn=fake_fetch)
        self.assertEqual(len(env["result"]["candidates"]), 1)


# ------------------------------------------------------------------ schedule risk
TASKS = "task_id,name,duration_days,predecessors,po_id,start_no_earlier\nA,Pad,10,,,2027-01-01\nB,Set gear,5,A,PO-1,\nC,Set other,5,A,PO-2,\nD,Commission,10,B;C,,\n"
POS = "po_id,item,vendor,promised_delivery,status,transit_days,last_update\nPO-1,Gear,V1,2027-03-01,open,0,2026-12-01\nPO-2,Other,V2,2027-01-20,open,0,2026-12-01\n"
HIST = "vendor,po_id,promised,actual\n" + "".join(f"V1,h{i},2025-01-01,2025-01-{1 + i * 3:02d}\n" for i in range(8)) + "".join(f"V2,g{i},2025-01-01,2025-01-01\n" for i in range(8))


class ScheduleRiskTests(unittest.TestCase):
    def test_finds_the_po_that_drives_the_finish_date(self):
        env = schedule_risk.run(TASKS, POS, HIST, "2026-12-07", "2027-03-25")
        self.assertEqual(validate_envelope(env), [])
        r = env["result"]
        self.assertEqual(r["critical_chain"], ["B", "D"])
        top = r["ranked_pos"][0]
        self.assertEqual(top["po_id"], "PO-1")
        self.assertEqual(top["criticality"], 1.0)
        self.assertEqual(r["finish"]["promised"], "2027-03-16")  # 03-01 + 5 + 10
        self.assertEqual([x["project_delay_days_if_p90_slip"] for x in r["ranked_pos"] if x["po_id"] == "PO-2"], [0])
        for f in env["findings"]:
            self.assertTrue(f["sources"])

    def test_deterministic_and_bad_networks_refused(self):
        a = schedule_risk.run(TASKS, POS, HIST, "2026-12-07", "2027-03-10")
        b = schedule_risk.run(TASKS, POS, HIST, "2026-12-07", "2027-03-10")
        self.assertEqual(a["result"], b["result"])
        cyc = TASKS.replace("A,Pad,10,,,2027-01-01", "A,Pad,10,D,,2027-01-01")
        self.assertIn("cycle", schedule_risk.run(cyc, POS, HIST, "2026-12-07", "2027-03-10")["result"]["error"])
        bad = TASKS.replace("B;C", "B;ZZ")
        self.assertIn("ZZ", schedule_risk.run(bad, POS, HIST, "2026-12-07", "2027-03-10")["result"]["error"])


# ------------------------------------------------------------------ local-model extraction
SRC = "Hi team.\nThe main bus is 3,200 A and the\nwarranty is 12 months from shipment.\nWe could ship in 38 weeks."


class ExtractTests(unittest.TestCase):
    def test_quote_must_be_verbatim_and_value_must_come_from_quote(self):
        items = [
            {"label": "Main bus ampacity", "value": "3,200 A", "quote": "The main bus is 3,200 A"},
            {"label": "Warranty", "value": "12 months", "quote": "the warranty is 12 months from shipment"},  # wraps lines
            {"label": "Warranty", "value": "24 months", "quote": "warranty is 24 months"},                    # invented quote
            {"label": "Delivery", "value": "40 weeks", "quote": "We could ship in 38 weeks."},                # number not in quote
            {"label": "", "value": "x", "quote": "y"},
        ]
        ok, bad = extract_llm.validate(items, SRC)
        self.assertEqual([a["label"] for a in ok], ["Main bus ampacity", "Warranty"])
        self.assertEqual(ok[1]["lines"], [2, 3])
        self.assertEqual(len(bad), 3)
        self.assertIn("verbatim", bad[0]["reason"])
        self.assertIn("40", bad[1]["reason"])

    def test_fake_model_end_to_end_feeds_the_compliance_agent(self):
        from foreman import spec_compliance
        fake = lambda text, timeout: ({"items": [  # noqa: E731
            {"label": "Main bus ampacity", "value": "3,200 A", "quote": "The main bus is 3,200 A"},
            {"label": "Warranty", "value": "36 months", "quote": "warranty is 36 months"}]}, {"model": "fake", "wall_seconds": 0.1})
        env = extract_llm.run(SRC, "email.txt", call_model=fake)
        self.assertEqual(validate_envelope(env), [])
        self.assertEqual(len(env["findings"]), 1)
        self.assertEqual(env["findings"][0]["sources"][0]["locator"], "line 2")
        comp = spec_compliance.run("Main bus ampacity: minimum 3000 A\nWarranty: minimum 24 months", env["result"]["extracted_text"])
        st = {r["requirement"]: r["status"] for r in comp["result"]["requirements"]}
        self.assertEqual(st, {"Main bus ampacity": "comply", "Warranty": "missing"})  # the rejected fact is missing, not guessed

    def test_no_model_or_broken_model_extracts_nothing(self):
        import os
        os.environ.pop("FOREMAN_LLM_URL", None)
        env = extract_llm.run(SRC)
        self.assertEqual((env["result"]["accepted"], env["status"]), ([], "needs_human"))
        env = extract_llm.run(SRC, call_model=lambda t, to: (_ for _ in ()).throw(ValueError("bad json")))
        self.assertEqual((env["findings"], env["status"]), ([], "needs_human"))


# ------------------------------------------------------------------ an unrelated product category
class LaptopExampleTests(unittest.TestCase):
    def test_laptop_spec_runs_end_to_end(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            r = Run(DATA / "charlie", tmp / "c")
            r.execute()
            st = r.state["steps"]
            comp = {v: {q["requirement"]: q["status"] for q in e["result"]["requirements"]} for v, e in st["compliance"]["output"].items()}
            self.assertEqual(comp["Aster"]["Memory"], "deviate")      # 8 GB vs minimum 16 GB, units GB handled
            self.assertEqual(comp["Aster"]["Warranty"], "deviate")
            self.assertEqual(comp["Corvid"]["Weight"], "deviate")     # 1.6 kg vs max 1.5 kg
            self.assertEqual(comp["Corvid"]["Processor cores"], "comply")  # bare number 10 >= 8
            self.assertTrue(all(s == "comply" for s in comp["Brisa"].values()))
            memo = st["memo"]["output"]
            self.assertEqual(memo["decision"]["vendor"], "Brisa")
            self.assertTrue(any("freight" in x["text"].lower() for x in memo["risks"]))
            self.assertEqual(r.state["gates"]["award"]["status"], "pending")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_bare_number_compliance(self):
        from foreman import spec_compliance
        env = spec_compliance.run("Cores: minimum 8\nPorts: not more than 4", "Cores: 10\nPorts: 6")
        self.assertEqual([r["status"] for r in env["result"]["requirements"]], ["comply", "deviate"])


if __name__ == "__main__":
    unittest.main()
