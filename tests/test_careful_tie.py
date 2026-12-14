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


class CarefulByRate(unittest.TestCase):
    def test_rate_not_count(self):
        # 2 slips in 30 runs is not safer than 5 in 100 (Dec 14 board review)
        a = {"field_slips": 5, "field_runs": 100, "field_score": 90}
        b = {"field_slips": 2, "field_runs": 30, "field_score": 91}
        self.assertFalse(report.more_careful(a, b))  # b's rate 3/32 is above a's 6/102
        self.assertFalse(report.more_careful(b, a))  # a has fewer real cases


class RerunNote(unittest.TestCase):
    def test_drop_outside_noise_is_named(self):
        m = {"key": "q", "name": "Q", "field_score": 97.4, "field_score_hw": 2.0}
        r = {"key": "q@rt-20261208", "name": "Q rr", "field_score": 91.5, "field_score_hw": 2.0, "engine": "llama.cpp 2.86.1"}
        note = report.rerun_note([m], [m, r])
        self.assertIn("Q (real cases 97.4 to 91.5", note)
        self.assertIn("re-run 20261208 on llama.cpp 2.86.1", note)

    def test_drop_inside_noise_is_not(self):
        m = {"key": "q", "name": "Q", "field_score": 97.4, "field_score_hw": 5.0}
        r = {"key": "q@rt-20261208", "name": "Q rr", "field_score": 95.0, "field_score_hw": 5.0}
        self.assertEqual(report.rerun_note([m], [m, r]), "")
