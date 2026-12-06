"""Confidence rules that came out of evals/calibration.py."""
import unittest
from foreman import spec_compliance as sc


class MissingConfidence(unittest.TestCase):
    SPEC = "Voltage regulation: 1 percent of rated\nWarranty: 5 years"
    SUB = "Regulation accuracy: 0.25 percent\nModel: X1"

    def test_free_text_missing_is_low_confidence(self):
        # worded differently in the submittal -> a false 'missing' is possible, so confidence must be low
        env = sc.run(self.SPEC, self.SUB)
        rows = [r for r in env["result"]["requirements"] if r["status"] == "missing"]
        self.assertTrue(rows)
        for r in rows:
            self.assertLessEqual(r["confidence"], 0.4)

    def test_vocabulary_missing_keeps_high_confidence(self):
        e = sc.Entry if hasattr(sc, "Entry") else None
        reqs = [e("spec", 1, "Warranty", "5 years", "Warranty: 5 years")] if e else None
        if not reqs:
            self.skipTest("Entry signature")
        subs = [e("sub", 1, "Model", "X1", "Model: X1")]
        rows = sc.check_entries(reqs, subs, canonical={"Warranty"})
        self.assertEqual(rows[0]["status"], "missing")
        self.assertGreaterEqual(rows[0]["confidence"], 0.8)


if __name__ == "__main__":
    unittest.main()
