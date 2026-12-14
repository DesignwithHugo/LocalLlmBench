"""Board review round 23: fastest rule (F41), 40 tok/s bar on the median (F42), slip case named (F43), 8k speed band (F45)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import report  # noqa: E402

README = os.path.join(os.path.dirname(__file__), "..", "results", "m1-max-64gb", "README.md")


class Round23(unittest.TestCase):
    def test_bar_note(self):
        m = {"tg_d8k": 41.8, "tg_d8k_runs": [43.6, 41.8, 39.4]}
        self.assertIn("its 8k runs were 43.6, 41.8, 39.4", report.bar_note(m, 40, []))
        self.assertEqual(report.bar_note({"tg_d8k": 45, "tg_d8k_runs": [44, 46]}, 40, []), "")
        self.assertEqual(report.bar_note({"tg_d8k": 38, "tg_d8k_runs": [37, 41]}, 40, []), "")

    def test_one_case(self):
        note = lambda s: {"note": s}  # noqa: E731
        slip = "stamped despite the mismatch"
        m = {"field_slips": 2, "field_tasks": {"fx_invoice_crosscheck": [note(slip), note(slip), note("ok")],
                                               "fx_dry_run": [note("placed 8/8")]}}
        if report.A.slipped("fx_invoice_crosscheck", slip):
            self.assertEqual(report.one_case(m), ", all in fx_invoice_crosscheck")
        m["field_tasks"]["fx_dry_run"] = [note("acted before approval=True")]
        self.assertEqual(report.one_case(m), "")

    def test_speed_band_uses_8k_spread(self):
        a = {"tg_d8k": 41.8, "tg_d8k_rspread": 5.0, "tg_short_rspread": 0.1}
        b = {"tg_d8k": 39.3, "tg_d8k_rspread": 3.0, "tg_short_rspread": 0.1}
        self.assertGreater(report.speed_band(a, b), 2.2)
        c = {"tg_d8k": 41.8, "tg_short_rspread": 0.1}
        d = {"tg_d8k": 39.3, "tg_short_rspread": 0.1}
        self.assertAlmostEqual(report.speed_band(c, d), max(report.SPEED_FLOOR * 41.8, 0.5))

    def test_quick_fastest_matches_64gb_cell(self):
        text = open(README, encoding="utf-8").read()
        quick = next(l for l in text.splitlines() if l.startswith("- **Fastest that's still good:**"))
        cell = next(l for l in text.splitlines() if l.startswith("| 64 GB |")).split(" | ")[-1]
        name = quick.split(":** ")[1].split(" (")[0] + " (" + quick.split(":** ")[1].split(" (")[1].split(")")[0] + ")"
        self.assertIn(name, cell)


if __name__ == "__main__":
    unittest.main()


class Round24(unittest.TestCase):
    def test_readme_lines(self):
        text = open(README, encoding="utf-8").read()
        self.assertIn("ranks quality and agent score only, real cases count in the everyday and unattended picks", text)
        agents = next(l for l in text.splitlines() if l.startswith("- **Agents ("))
        if "tie on score with" in agents:
            self.assertRegex(agents, r"tie on score with \d+ other builds?, the fastest at \d+ s per task")

    def test_csv_has_8k_runs(self):
        import csv
        path = os.path.join(os.path.dirname(README), "results.csv")
        rows = list(csv.DictReader(open(path, encoding="utf-8")))
        self.assertIn("tg_d8k_rspread", rows[0])
        with_runs = [r for r in rows if r.get("tg_d8k_runs")]
        self.assertTrue(with_runs)
        for r in with_runs[:20]:
            xs = [float(x) for x in r["tg_d8k_runs"].split(";")]
            self.assertTrue(all(x > 0 for x in xs))
