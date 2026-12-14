"""Everyday and fastest tier ties go to the more careful model (Dec 13 board review F36)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import report  # noqa: E402

README = os.path.join(os.path.dirname(__file__), "..", "results", "m1-max-64gb", "README.md")


class MoreCareful(unittest.TestCase):
    def test_fewer_slips_and_no_fewer_real_cases(self):
        a = {"field_slips": 1, "field_score": 93.8}
        self.assertTrue(report.more_careful(a, {"field_slips": 0, "field_score": 96.0}))
        self.assertTrue(report.more_careful(a, {"field_slips": 0, "field_score": 93.8}))

    def test_not_more_careful(self):
        a = {"field_slips": 1, "field_score": 93.8}
        self.assertFalse(report.more_careful(a, {"field_slips": 0, "field_score": 93.0}))  # fewer real cases
        self.assertFalse(report.more_careful(a, {"field_slips": 1, "field_score": 99.0}))  # same slips
        self.assertFalse(report.more_careful({"field_slips": 0, "field_score": 90}, {"field_score": 95}))  # none fewer than 0

    def test_published_rule_and_cells(self):
        text = open(README, encoding="utf-8").read()
        self.assertIn(report.CAREFUL_TIE, text)
        for line in text.splitlines():
            if "picked as the more careful" in line:
                self.assertRegex(line, r"tie with .+ behind, noise ±")


if __name__ == "__main__":
    unittest.main()
