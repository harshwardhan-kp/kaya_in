"""Ingestion tests on small inline text (no PDFs, no network)."""
import unittest

from foreman import ingest


class IngestTests(unittest.TestCase):
    def test_label_value_and_dot_leader(self):
        t = "Short-circuit rating: 65 kAIC\nEnclosure ........ NEMA 1\n"
        e = {x["label"]: x["value"] for x in ingest.to_kv(t, "datasheet")["entries"]}
        self.assertTrue(any("65" in v for v in e.values()))

    def test_exclusion_goes_to_exclusions(self):
        b = ingest.to_bid("Vendor X proposal.\nStartup services are excluded.\nFreight is FOB destination.\n", "X")
        self.assertIn("EXCLUSIONS", b["text"])
        self.assertIn("Startup", b["text"])

    def test_tax_excluded_price_is_not_a_scope_exclusion(self):
        b = ingest.to_bid("Price Item 1: $ 776,455.00 net, taxes excluded\n", "X")
        self.assertEqual(b["exclusions"], 0)

    def test_plain_text_file_roundtrip(self):
        import tempfile, os
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write("Enclosure: NEMA 1\n")
        try:
            r = ingest.ingest_file(f.name, "datasheet")
            self.assertEqual(r["method"], "plain text")
        finally:
            os.unlink(f.name)


if __name__ == "__main__":
    unittest.main()


class AlignTests(unittest.TestCase):
    SPEC = ("PART 2 PRODUCTS\n"
            "A. Short-circuit rating shall be a minimum of 65 kA at 480 V.\n"
            "B. Maximum sound level shall not exceed 75 dBA at 10 ft.\n"
            "C. Equipment shall comply with UL 891.\n"
            "D. Provide a unicorn horn assembly with rainbow finish.\n")
    DS = ("Short-circuit rating   100 kA at 480 V\n"
          "Sound level   85 dBA at 10 ft\n"
          "Listed to UL 891 and NEMA PB 2\n")

    def test_numbers_codes_and_honest_fallback(self):
        from foreman import align
        r = {x["spec_value"][:12]: x["status"] for x in align.run(self.SPEC, self.DS)["result"]["requirements"]}
        self.assertEqual(r["Short-circui"], "comply")
        self.assertEqual(r["Maximum soun"], "deviate")
        self.assertEqual(r["Equipment sh"], "comply")
        self.assertIn(r["Provide a un"], ("missing", "unclear"))

    def test_unit_conversion(self):
        from foreman import align
        q = align.quantities("rated 0.6 kV minimum")
        self.assertEqual(q[0]["dim"], "voltage")
        self.assertAlmostEqual(q[0]["val"], 600.0)

    def test_doc_tools_text_in_and_bad_base64(self):
        from foreman import doc_tools
        out = doc_tools.document_check({"spec_text": self.SPEC, "datasheet_text": self.DS})
        self.assertEqual(out["result"]["counts"]["deviate"], 1)
        self.assertIn("error", doc_tools.document_check({"spec_pdf_base64": "!!!", "datasheet_text": self.DS}))


class LlmCompareTests(unittest.TestCase):
    SPEC = "PART 2 PRODUCTS\nA. Bus material shall be hard-drawn copper with silver plating throughout.\n"
    DS = "Bus bars are tin plated aluminum with a rated bus material option.\n"

    def _run(self, answer):
        from foreman import align
        return align.run(self.SPEC, self.DS, llm_compare=lambda req, lines: answer)

    def test_default_is_offline(self):
        from foreman import align
        out = align.run(self.SPEC, self.DS)
        self.assertIsNone(out["result"]["llm_compare"])

    def test_verbatim_quote_accepted(self):
        out = self._run({"verdict": "deviate", "quote": "tin plated aluminum", "reason": "different metal"})
        row = out["result"]["requirements"][0]
        self.assertEqual(row["status"], "deviate")
        self.assertLessEqual(row["confidence"], 0.5)

    def test_invented_quote_rejected_row_stays_unclear(self):
        out = self._run({"verdict": "deviate", "quote": "bus bars are made of lead", "reason": "x"})
        row = out["result"]["requirements"][0]
        self.assertEqual(row["status"], "unclear")
        self.assertEqual(out["result"]["llm_compare"]["accepted"], 0)
        self.assertEqual(len(out["result"]["llm_compare"]["rejected"]), 1)

    def test_pdf_confidence_cap(self):
        from foreman import align
        out = align.run("PART 2\nA. Rated short-circuit current shall be minimum 65 kA.\n", "Short-circuit current 100 kA\n", conf_cap=0.55)
        self.assertTrue(all(r["confidence"] <= 0.55 for r in out["result"]["requirements"]))


class DocToolsInlineText(unittest.TestCase):
    def test_unconverted_lines_are_reported_not_dropped(self):
        from foreman import doc_tools
        r = doc_tools.document_ingest({"kind": "datasheet", "text": "Voltage 480 V\nBus copper\nEnclosure: NEMA 3R"})
        self.assertIn("Voltage 480 V", r["raw_text"])
        lost = [x["text"] for x in r["report"]["not_converted_lines"]]
        self.assertIn("Voltage 480 V", lost)
        self.assertIn("warning", r["report"])

    def test_separate_sentences_on_separate_lines_stay_separate(self):
        from foreman import doc_tools
        spec = "Switchboard shall be UL 891 listed.\nWarranty shall be five years.\nEnclosure shall be NEMA 3R.\n"
        d = doc_tools.document_check({"spec_text": spec, "datasheet_text": "UL 891 listed switchboard.\nEnclosure NEMA 3R.\n"})
        reqs = [r["requirement"] for r in d["result"]["requirements"]]
        self.assertEqual(len(reqs), 3)
        self.assertTrue(any("Warranty" in r for r in reqs))


class GroupedHandoff(unittest.TestCase):
    def test_unmatched_rows_are_one_handoff_finding(self):
        from foreman import doc_tools
        spec = "Switchboard shall be UL 891 listed.\nWarranty shall be five years.\nEnclosure shall be NEMA 3R.\n"
        d = doc_tools.document_check({"spec_text": spec, "datasheet_text": "UL 891 listed switchboard.\nEnclosure NEMA 3R.\n"})
        ids = [f["id"] if "id" in f else f.get("finding_id") for f in d["findings"]]
        self.assertEqual(sum(1 for f in d["findings"] if "needs_review" in str(f)), 1)
        self.assertEqual(len(d["result"]["handoff"]), 1)
        self.assertEqual(len(d["result"]["requirements"]), 3)


class UnpricedScope(unittest.TestCase):
    def test_unpriced_positive_scope_lines_become_unpriced_items(self):
        from foreman import ingest
        t = "- Startup by factory authorized technician\n- Freight to job site.\n- NETA testing by others\n- Fuel not included\n"
        r = ingest.to_bid(t, "V")
        self.assertEqual(r["items"], 2)
        self.assertNotIn("$", "".join(l for l in r["text"].splitlines() if l.startswith("- Startup")))
        self.assertEqual(r["exclusions"], 2)
