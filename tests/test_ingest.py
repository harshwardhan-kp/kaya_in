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
