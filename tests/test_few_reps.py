"""Few-run noise floor (board review F40) and failed summary reads (F39)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import report  # noqa: E402

README = os.path.join(os.path.dirname(__file__), "..", "results", "m1-max-64gb", "README.md")


class FewRepsFloor(unittest.TestCase):
    def setUp(self):
        self.saved = dict(report.TYPICAL_HW)
        report.TYPICAL_HW.clear()
        report.TYPICAL_HW["field_score"] = 6.0

    def tearDown(self):
        report.TYPICAL_HW.clear()
        report.TYPICAL_HW.update(self.saved)

    def test_three_equal_runs_get_the_typical_band(self):
        m = {"field_score_hw": 0.33, "field_reps": 3}
        report.floor_few_reps([m])
        self.assertAlmostEqual(m["field_score_hw"], 6.0 / 3 ** 0.5)
        self.assertEqual(m["field_score_hw_boot"], 0.33)

    def test_wide_measured_band_and_many_runs_untouched(self):
        a = {"field_score_hw": 5.0, "field_reps": 3}
        b = {"field_score_hw": 0.5, "field_reps": 10}
        c = {"field_score_hw": None, "field_reps": 1}
        report.floor_few_reps([a, b, c])
        self.assertEqual((a["field_score_hw"], b["field_score_hw"], c["field_score_hw"]), (5.0, 0.5, None))


class FailedReads(unittest.TestCase):
    def test_published_readme_names_the_left_out_reads(self):
        text = open(README, encoding="utf-8").read()
        self.assertIn("reads left out: the reader's answers named none of the document's questions", text)
        self.assertIn("lfm2.5-24b-a2b on ornith-1.5-35b-a3b max run 0", text)

    def test_failed_read(self):
        qids = {"d1_q1", "d1_q2"}
        self.assertTrue(report.failed_read({"d1_q1": "missing", "_keys": ["q1", "q2", "legibilidad"]}, qids))
        self.assertFalse(report.failed_read({"d1_q1": "correct", "_keys": ["d1_q1", "q9"]}, qids))
        self.assertFalse(report.failed_read({"_keys": ["legibilidad"]}, qids))  # nothing answered: an empty read, not a misfiled one
        self.assertFalse(report.failed_read({"d1_q1": "missing"}, qids))  # older rows without keys stay in

if __name__ == "__main__":
    unittest.main()
