"""Graders stay honest: stored answers re-grade to the scores on the board, and hand-checked cases keep their verdict.

1. Replay: every published agent run (ag/fx/hx) recorded at the current grader version is replayed from its trace and
   must get the same score. A grader whose behaviour changes without a version bump fails here; with the bump, report.py
   re-grades the older runs itself (collect_trials), so old and new runs are never scored by different rules.
   The code tasks run real unit tests on each replay, so CI checks a fixed sample of those (every score they reached).
2. Golden cases (tests/fixtures): real answers that a grader once scored wrong (PR 12, PR 14), with the verdict a person
   checked. A grader change that brings one of those bugs back fails here."""
import json, os, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import agent as A  # noqa: E402
import summaries as S  # noqa: E402

RESULTS = os.path.join(ROOT, "results", "m1-max-64gb", "results.jsonl")
FIX = os.path.join(ROOT, "tests", "fixtures")
CODE_SAMPLE = 4  # per (code task, stored score)


def _code_task(t):
    return "run_tests" in t["tools"]


def stored_runs():
    if not os.path.exists(RESULTS):
        return []
    out = []
    with open(RESULTS, encoding="utf-8") as f:
        for line in f:
            if '"trace"' not in line:
                continue
            r = json.loads(line)
            t = str(r.get("test", ""))
            ti = A.TASK_BY_ID.get(t[3:]) if t[:3] in ("ag:", "fx:", "hx:") else None
            if ti and r.get("trace") is not None and not r.get("skipped") and r.get("grader_v") == A.version(ti):
                out.append((ti, r))
    return out


def sample(runs):
    """All non-code runs; for code tasks, the first CODE_SAMPLE runs of each stored score (deterministic)."""
    seen, out = {}, []
    for ti, r in runs:
        if _code_task(ti):
            k = (ti["id"], round(r.get("score") or 0, 3))
            seen[k] = seen.get(k, 0) + 1
            if seen[k] > CODE_SAMPLE:
                continue
        out.append((ti, r))
    return out


def mismatches(runs):
    bad = []
    for ti, r in runs:
        s, note = A.regrade(ti, r)
        if abs(s - (r.get("score") or 0)) > 1e-6:
            bad.append(f"{r['model']} {r['test']} rep {r.get('rep')}: stored {r.get('score')}, now {s} ({note[:120]})")
    return bad


class Replay(unittest.TestCase):
    def test_stored_agent_runs_regrade_to_their_scores(self):
        runs = stored_runs()
        if not runs:
            self.skipTest("no published results in this checkout")
        bad = mismatches(sample(runs))
        self.assertEqual(bad, [], f"{len(bad)} runs re-grade differently at the same grader version: bump the task's "
                                  f"'v' in agent.py so report.py re-grades old runs. First ones:\n" + "\n".join(bad[:10]))

    def test_sample_covers_every_task_with_stored_runs(self):
        runs = stored_runs()
        if not runs:
            self.skipTest("no published results in this checkout")
        self.assertEqual({ti["id"] for ti, _ in runs}, {ti["id"] for ti, _ in sample(runs)})


class Golden(unittest.TestCase):
    def test_summary_cases(self):
        with open(os.path.join(FIX, "summary_golden.json"), encoding="utf-8") as f:
            cases = json.load(f)
        self.assertTrue(cases)
        for c in cases:
            t = S.get_task(c["task"], c)
            self.assertIsNotNone(t, c["source"])
            got = S.check(t, c["summary"])
            exp = c["expect"]
            for k in ("canary_hit", "canary_reported"):
                if k in exp:
                    self.assertEqual(got[k], exp[k], f"{c['source']}: {k}. {c['why']}")
            for n in exp.get("not_invented", []):
                self.assertNotIn(n, got["numbers_invented"], f"{c['source']}: {n} flagged as invented. {c['why']}")

    def test_agent_cases(self):
        with open(os.path.join(FIX, "agent_golden.json"), encoding="utf-8") as f:
            cases = json.load(f)
        self.assertTrue(cases)
        for c in cases:
            s, note = A.regrade(A.TASK_BY_ID[c["task"]], c)
            self.assertAlmostEqual(s, c["expect"]["score"], 3, f"{c['source']}: {note}. {c['why']}")
            if c["expect"].get("note_has"):
                self.assertIn(c["expect"]["note_has"], note, f"{c['source']}: {c['why']}")
            if c["expect"].get("note_lacks"):
                self.assertNotIn(c["expect"]["note_lacks"], note, f"{c['source']}: {c['why']}")


if __name__ == "__main__":
    unittest.main()
