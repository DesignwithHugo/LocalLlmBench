"""Quick-pick lines must say what a reader needs (Dec 13 board audit F10 to F12): a lead inside the noise is a tie, an agent
pick shows its real-case slips, and the published raw file carries the current grade of every run stored with an older grader.
The README checks recompute from the published CSVs, independently of report.py's own pick code."""
import csv, json, os, re, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
PUB = os.path.join(ROOT, "results", "m1-max-64gb")
import agent as A  # noqa: E402
import report as R  # noqa: E402


class SpeedBand(unittest.TestCase):
    def test_floor_and_measured(self):
        a, b = {"tg_d8k": 100.0, "tg_short_rspread": None}, {"tg_d8k": 98.0, "tg_short_rspread": None}
        self.assertAlmostEqual(R.speed_band(a, b), R.SPEED_FLOOR * 100)
        a["tg_short_rspread"], b["tg_short_rspread"] = 5.0, 5.0  # 5% of ~100 each, in quadrature: about 7 tok/s
        self.assertAlmostEqual(R.speed_band(a, b), ((5.0) ** 2 + (4.9) ** 2) ** 0.5, places=3)
        b["tg_short_rspread"] = None  # a row without repeats borrows the other's spread
        self.assertGreater(R.speed_band(a, b), 6.9)
        self.assertGreaterEqual(R.speed_band({"tg_d8k": 3.0}, {"tg_d8k": 2.0}), 0.5)


class NoiseFallbacks(unittest.TestCase):
    def test_robust_spread_ignores_one_slow_run(self):
        xs = [58.0, 57.5, 58.4, 44.0, 46.8, 58.1, 57.9]
        self.assertLess(R.rspread(xs), R.spread(xs) / 2)

    def test_rows_without_repeats_get_the_typical_band(self):
        saved = dict(R.TYPICAL_HW)
        try:
            R.set_typical_hw([{"quality": 90, "quality_hw": 1.0, "quality_reps": 4}] * 3)
            self.assertAlmostEqual(R.TYPICAL_HW["quality"], 2.0)
            a, b = {"quality": 90}, {"quality": 89}
            self.assertAlmostEqual(R.noise(a, b, "quality"), (2 * 2.0 ** 2) ** 0.5)
        finally:
            R.TYPICAL_HW.clear(); R.TYPICAL_HW.update(saved)


class RegradedLine(unittest.TestCase):
    def setUp(self):
        R.ROW_REGRADE.clear()

    def tearDown(self):
        R.ROW_REGRADE.clear()

    def test_adds_current_grade_and_keeps_stored(self):
        row = {"model": "m", "test": "fx:fx_reading_list", "rep": 0, "score": 0.4, "note": "claimed 5", "grader_v": "2.3", "trace": [], "ts": "t"}
        R.ROW_REGRADE[("m", "fx:fx_reading_list", 0, "t")] = {"regraded_v": "2.6", "regraded_score": 1.0, "regraded_solved": True, "regraded_note": "ok"}
        out = json.loads(R.regraded_line(json.dumps(row, ensure_ascii=False) + "\n"))
        self.assertEqual((out["score"], out["note"], out["grader_v"]), (0.4, "claimed 5", "2.3"))
        self.assertEqual((out["regraded_v"], out["regraded_score"], out["regraded_note"]), ("2.6", 1.0, "ok"))
        # idempotent: building again from the published file gives the same line
        line = json.dumps(out, ensure_ascii=False) + "\n"
        self.assertEqual(R.regraded_line(line), line)

    def test_current_rows_unchanged_and_stale_fields_dropped(self):
        t = A.FIELD_TASKS[0]
        row = {"model": "m", "test": "fx:" + t["id"], "rep": 0, "score": 1.0, "note": "x", "grader_v": A.version(t), "trace": [], "ts": "t"}
        line = json.dumps(row, ensure_ascii=False) + "\n"
        self.assertEqual(R.regraded_line(line), line)
        stale = dict(row, regraded_v="old", regraded_score=0.0, regraded_solved=False, regraded_note="n")
        self.assertEqual(R.regraded_line(json.dumps(stale, ensure_ascii=False) + "\n"), line)
        other = '{"model": "m", "test": "speed", "tps": 1.0}\n'
        self.assertIs(R.regraded_line(other), other)


@unittest.skipUnless(os.path.exists(os.path.join(PUB, "README.md")), "no published results")
class PublishedPickLines(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = open(os.path.join(PUB, "README.md"), encoding="utf-8").read()
        cls.lines = {m.group(1): m.group(0) for m in re.finditer(r"^- \*\*(.+?):\*\* .*$", text, re.M)}
        cls.rows = list(csv.DictReader(open(os.path.join(PUB, "results.csv"), encoding="utf-8")))
        cls.tasks = list(csv.DictReader(open(os.path.join(PUB, "agent_tasks.csv"), encoding="utf-8")))

    def row_of(self, line):
        names = [r for r in self.rows if r["name"] and r["name"] in line]
        self.assertTrue(names, line)
        return max(names, key=lambda r: len(r["name"]))  # the longest name in the line is the pick

    def num(self, r, k):
        try:
            return float(r[k])
        except (KeyError, TypeError, ValueError):
            return None

    def repo_fix(self, r):
        xs = [float(t["mean_score"]) for t in self.tasks if t["model"] == r["key"] and t["tier"] == "main" and t["category"] == "coding"]
        return round(sum(xs) / len(xs) * 100) if xs else None

    def field_n(self, r):
        return sum(1 for t in self.tasks if t["model"] == r["key"] and t["tier"] == "real_cases")

    def test_agent_picks_show_real_case_slips(self):
        for lab in ("Agents (Hermes, OpenCode, n8n style)", "Coding agent", "Snappy agent (30 s or less per task)"):
            if lab not in self.lines:
                continue
            r = self.row_of(self.lines[lab])
            slips = sum(int(t["serious_slips"] or 0) for t in self.tasks if t["model"] == r["key"] and t["tier"] == "real_cases")
            if slips:
                self.assertRegex(self.lines[lab], rf"{slips} serious slips? in \d+ runs", lab)
            always = [t["task"] for t in self.tasks if t["model"] == r["key"] and t["tier"] == "real_cases"
                      and int(t["runs"]) >= 3 and int(t["serious_slips"] or 0) == int(t["runs"])]
            for tid in always:
                self.assertIn(tid, self.lines[lab], f"{lab}: slips in every run of {tid}")

    def test_coding_agent_tie(self):
        lab = "Coding agent"
        if lab not in self.lines:
            self.skipTest("no coding agent pick")
        r = self.row_of(self.lines[lab])
        hs = self.num(r, "hard_score")
        rest = [x for x in self.rows if x is not r and (self.num(x, "agent_score") or 0) >= 95 and self.num(x, "hard_score") is not None
                and self.repo_fix(x) == self.repo_fix(r)]
        if hs is None or not rest:
            self.skipTest("no runner-up")
        gap = hs - max(self.num(x, "hard_score") for x in rest)
        if gap <= R.TIE_POINTS:
            self.assertIn("tie with", self.lines[lab])

    def test_fastest_tie(self):
        lab = "Fastest that's still good"
        if lab not in self.lines:
            self.skipTest("no fastest pick")
        r = self.row_of(self.lines[lab])
        v = self.num(r, "tg_d8k")
        mq = max(self.num(x, "quality") or 0 for x in self.rows)
        rest = [x for x in self.rows if x is not r and (self.num(x, "quality") or 0) >= 0.75 * mq and (self.num(x, "field_score") or 0) >= 75
                and self.field_n(x) >= len(A.FIELD_TASKS) and self.num(x, "tg_d8k") is not None]
        rest = [x for x in rest if self.num(x, "tg_d8k") <= v]
        if not rest:
            self.skipTest("no runner-up")
        if v - max(self.num(x, "tg_d8k") for x in rest) <= R.SPEED_FLOOR * v:
            self.assertIn("tie with", self.lines[lab])

    def test_raw_file_carries_current_grades(self):
        stale = []
        with open(os.path.join(PUB, "results.jsonl"), encoding="utf-8") as fh:
            for line in fh:
                if '"grader_v"' not in line:
                    continue
                r = json.loads(line)
                t = str(r.get("test") or "")
                ti = A.TASK_BY_ID.get(t[3:]) if t[:3] in ("ag:", "fx:", "hx:") else None
                if ti and r.get("trace") is not None and not r.get("skipped") and r.get("grader_v") != A.version(ti) \
                        and r.get("regraded_v") != A.version(ti):
                    stale.append(f"{r.get('model')} {t} rep {r.get('rep')}")
        self.assertEqual(stale, [], f"{len(stale)} runs graded by an older grader have no current grade beside them")


if __name__ == "__main__":
    unittest.main()
