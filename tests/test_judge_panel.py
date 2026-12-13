"""Fixed judge panel (Dec 13 2026, owner's OK to re-grade every writing answer with the same judges).

The audit found writing answers graded by panels of 1 to 8 judges, because the keyword judge list matched whatever files
were installed at the time. These tests pin the new rules: one panel, every judge outside the answer's family, grades tied
to the answer text they read, a slow re-grade that never holds the test queue, and per-judge strictness evened out."""
import os, sys, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import bench as B  # noqa: E402
import report  # noqa: E402
import tasks as T  # noqa: E402

PANEL = {"tag": "p1", "judges": ["org/qwen4-35b-a3b", "liquid/lfm2.5-24b-a2b", "ornith-ai/ornith-1.5"]}
TWICE = dict(PANEL, twice="org/qwen4-35b-a3b")


def ans(model, text="Hola, gracias.", task="write_email_es", rep=0):
    return {"model": model, "test": f"q:{task}", "rep": rep, "answer": text, "final": True}


def grade(model, judge, score, text="Hola, gracias.", task="write_email_es", tag="p1", rep=0):
    return {"type": "judge", "model": model, "task": task, "judge": judge, "score": score, "panel": tag,
            "ah": T.answer_hash(text), "rep": rep, "final": True}


class PanelWork(unittest.TestCase):
    def setUp(self):
        self.cfg = mock.patch.dict(B.CFG, {"judge_panel": PANEL})
        self.cfg.start()

    def tearDown(self):
        self.cfg.stop()

    def test_every_judge_outside_the_family_grades(self):
        w = B.panel_work([ans("google/gemma-4-12b")], [], PANEL)
        self.assertEqual(sorted(w), sorted(PANEL["judges"]))

    def test_a_judge_never_grades_its_own_family_or_itself(self):
        w = B.panel_work([ans("unsloth/qwen3.8-27b"), ans("org/qwen4-35b-a3b@s-x")], [], PANEL)
        self.assertNotIn("org/qwen4-35b-a3b", w)
        self.assertEqual(len(w["liquid/lfm2.5-24b-a2b"]), 2)

    def test_graded_answer_is_done_and_a_rerun_answer_is_graded_again(self):
        res = [grade("g/gemma", j, 8) for j in PANEL["judges"]]
        self.assertEqual(B.panel_work([ans("g/gemma")], res, PANEL), {})
        w = B.panel_work([ans("g/gemma", text="Otra respuesta")], res, PANEL)
        self.assertEqual(sorted(w), sorted(PANEL["judges"]))

    def test_unparsable_grade_gets_two_tries(self):
        j = PANEL["judges"][0]
        one = [grade("g/gemma", j, None)]
        self.assertIn(j, B.panel_work([ans("g/gemma")], one, PANEL))
        self.assertNotIn(j, B.panel_work([ans("g/gemma")], one * 2, PANEL))

    def test_older_panel_grades_do_not_count(self):
        res = [grade("g/gemma", j, 8, tag="p0") for j in PANEL["judges"]]
        self.assertEqual(sorted(B.panel_work([ans("g/gemma")], res, PANEL)), sorted(PANEL["judges"]))


class RunPanel(unittest.TestCase):
    """run_judges with the panel: new answers always, older ones a slice at a time, nothing when a judge is missing."""

    def run_with(self, res, installed, rejudge=None, finals=()):
        recs, logs, loads = [], [], []

        class Ctx:
            def __init__(self, m):
                self.ident = m["key"]; loads.append(m["key"])

            def ensure(self, ctx):
                return True
        with mock.patch.dict(B.CFG, {"judge_panel": PANEL, "final_models": list(finals)}), \
                mock.patch.object(B, "load_results", return_value=res), mock.patch.object(B, "Ctx", Ctx), \
                mock.patch.object(B, "record", recs.append), mock.patch.object(B, "log", logs.append), \
                mock.patch.object(B, "check_pause", lambda: None), \
                mock.patch.object(B.L, "chat_v1", return_value=("SCORE: 7", {}, None)), \
                mock.patch.object(B.L, "unload_all", lambda: None):
            B.run_judges([{"key": k, "type": "llm"} for k in installed], rejudge=rejudge)
        return recs, logs, loads

    def test_missing_judge_pauses_the_panel(self):
        B.run_panel_judges.__dict__.pop("_missing", None)
        recs, logs, _ = self.run_with([ans("g/gemma")], PANEL["judges"][:2])
        self.assertEqual(recs, [])
        self.assertTrue(any("paused" in x and "ornith" in x for x in logs))

    def test_grades_carry_panel_and_answer_hash(self):
        recs, _, _ = self.run_with([ans("g/gemma")], PANEL["judges"])
        self.assertEqual(len(recs), 3)
        self.assertTrue(all(r["panel"] == "p1" and r["ah"] == T.answer_hash("Hola, gracias.") and r["score"] == 7 for r in recs))
        self.assertEqual(len({r["test"] for r in recs}), 3)

    def test_regrade_is_a_slice_with_one_judge_load_and_picks_first(self):
        old = [ans(f"m{i}/x") for i in range(10)] + [ans("pick/model")]
        legacy = [{"type": "judge", "model": a["model"], "task": "write_email_es", "judge": "old", "score": 9, "rep": 0} for a in old]
        new = ans("n/new")
        recs, _, loads = self.run_with(old + legacy + [new], PANEL["judges"], rejudge=4, finals=["pick/model"])
        regraded = [r for r in recs if r["model"] != "n/new"]
        self.assertEqual(len({r["model"] for r in regraded}), 4, "a slice is 4 whole answers")
        self.assertEqual(len(regraded), 12, "each with every panel grade")
        self.assertIn("pick/model", {r["model"] for r in regraded})
        self.assertEqual(len(loads), 3)
        self.assertEqual(len([r for r in recs if r["model"] == "n/new"]), 3, "new answers are always graded by the whole panel")

    def test_rerun_answer_after_old_grades_counts_as_new(self):
        a = dict(ans("m/x"), ts="2026-12-14T10:00:00")
        legacy = [{"type": "judge", "model": "m/x", "task": "write_email_es", "judge": "old", "score": 9, "rep": 0, "ts": "2026-12-01T00:00:00"}]
        recs, _, _ = self.run_with([a] + legacy, PANEL["judges"], rejudge=0)
        self.assertEqual(len(recs), 3)

    def test_judge_that_fails_to_load_does_not_stall_the_rest(self):
        B.JUDGE_LOAD_FAILED.clear()
        bad = PANEL["judges"][0]
        recs, logs, loads = [], [], []

        class Ctx:
            def __init__(self, m):
                self.ident = m["key"]; self.key = m["key"]; loads.append(m["key"])

            def ensure(self, ctx):
                return self.key != bad
        res = [ans("g/gemma")]
        with mock.patch.dict(B.CFG, {"judge_panel": PANEL, "final_models": []}), mock.patch.object(B, "load_results", return_value=res), \
                mock.patch.object(B, "Ctx", Ctx), mock.patch.object(B, "record", recs.append), mock.patch.object(B, "log", logs.append), \
                mock.patch.object(B, "check_pause", lambda: None), mock.patch.object(B.L, "chat_v1", return_value=("SCORE: 7", {}, None)), \
                mock.patch.object(B.L, "unload_all", lambda: None):
            B.run_judges([{"key": k, "type": "llm"} for k in PANEL["judges"]])
            self.assertEqual({r["judge"] for r in recs}, set(PANEL["judges"][1:]))
            loads.clear()
            B.run_judges([{"key": k, "type": "llm"} for k in PANEL["judges"]])
            self.assertNotIn(bad, loads, "a judge that just failed to load is skipped for a while")
        B.JUDGE_LOAD_FAILED.clear()

    def test_failed_request_is_not_a_try(self):
        recs, logs = [], []

        class Ctx:
            def __init__(self, m):
                self.ident = m["key"]

            def ensure(self, ctx):
                return True
        with mock.patch.dict(B.CFG, {"judge_panel": PANEL, "final_models": []}), mock.patch.object(B, "load_results", return_value=[ans("g/gemma")]), \
                mock.patch.object(B, "Ctx", Ctx), mock.patch.object(B, "record", recs.append), mock.patch.object(B, "log", logs.append), \
                mock.patch.object(B, "check_pause", lambda: None), mock.patch.object(B.L, "chat_v1", return_value=(None, {}, "No models loaded")), \
                mock.patch.object(B.L, "chat_stream", return_value={"error": "No models loaded"}), mock.patch.object(B.L, "unload_all", lambda: None):
            B.run_judges([{"key": k, "type": "llm"} for k in PANEL["judges"]])
        self.assertEqual(recs, [])
        self.assertTrue(any("request failed" in x for x in logs))

    def test_judges_outside_the_filtered_list_still_count(self):
        B.run_panel_judges.__dict__.pop("_missing", None)
        with mock.patch.object(B, "LISTED", [[{"key": PANEL["judges"][2], "type": "llm"}]]):
            recs, logs, _ = self.run_with([ans("g/gemma")], PANEL["judges"][:2])
        self.assertEqual(len(recs), 3)

    def test_panel_judges_are_protected_from_deletes(self):
        with mock.patch.dict(B.CFG, {"judge_panel": PANEL, "judges": [], "summary_readers": [], "summary_reader_backup": []}):
            self.assertTrue(B.protected_key("ornith-ai/ornith-1.5"))


class TwicePass(unittest.TestCase):
    """Owner, Dec 13 2026: the smartest judge checks each answer twice, with a different prompt."""

    def test_second_pass_is_its_own_grade_with_the_family_rule(self):
        with mock.patch.dict(B.CFG, {"judge_panel": TWICE}):
            w = B.panel_work([ans("g/gemma"), ans("unsloth/qwen3.8-27b")], [], TWICE)
        self.assertEqual(len(w["org/qwen4-35b-a3b#b"]), 1, "both qwen passes skip the qwen model")
        self.assertEqual(w["org/qwen4-35b-a3b#b"][0]["model"], "g/gemma")

    def test_one_load_two_prompts(self):
        recs, prompts, loads = [], [], []

        class Ctx:
            def __init__(self, m):
                self.ident = m["key"]; loads.append(m["key"])

            def ensure(self, ctx):
                return True

        def chat(ident, prompt, system=None, **kw):
            prompts.append((ident, prompt, system))
            return ("PUNTAJE: 6", {}, None)
        with mock.patch.dict(B.CFG, {"judge_panel": TWICE, "final_models": []}), mock.patch.object(B, "load_results", return_value=[ans("g/gemma")]), \
                mock.patch.object(B, "Ctx", Ctx), mock.patch.object(B, "record", recs.append), mock.patch.object(B, "log", lambda m: None), \
                mock.patch.object(B, "check_pause", lambda: None), mock.patch.object(B.L, "chat_v1", chat), \
                mock.patch.object(B.L, "unload_all", lambda: None):
            B.run_judges([{"key": k, "type": "llm"} for k in PANEL["judges"]])
        self.assertEqual(sorted(loads), sorted(PANEL["judges"]), "the second pass reuses the judge's load")
        self.assertEqual(len(recs), 4)
        q = [(p, sy) for i, p, sy in prompts if i == "org/qwen4-35b-a3b"]
        self.assertEqual(len(q), 2)
        self.assertNotEqual(q[0][0], q[1][0], "the second pass uses a different prompt")
        self.assertNotEqual(q[0][1], q[1][1])
        self.assertTrue(all(set(r["need"]) == set(B.panel_judges(TWICE)) for r in recs))

    def test_prompt_b_still_parses(self):
        t = next(x for x in T.tasks() if x.get("judge"))
        self.assertIn("PUNTAJE", T.judge_prompt_b(t, "texto"))
        self.assertEqual(T.parse_judge("- tono: se cumple\n- longitud: a medias\nPUNTAJE: 7"), 7.0)

    def test_two_passes_are_one_vote_and_big_gaps_are_flagged(self):
        text = "Estimado alumno: acepto tu entrega."
        base = {"model": "g/gemma", "test": "q:write_email_es", "rep": 0, "answer": text, "final": True, "score": 1.0, "note": ""}
        need = ["a/j", "a/j#b", "b/j"]
        g = [dict(grade("g/gemma", "a/j", 9, text=text), need=need), dict(grade("g/gemma", "a/j#b", 3, text=text), need=need),
             dict(grade("g/gemma", "b/j", 6, text=text), need=need)]
        with mock.patch.dict(report.CFG, {"judge_panel": {"tag": "p1"}}):
            _, M = report.aggregate([base] + g)
        m = M["g/gemma"]
        self.assertAlmostEqual(m["tasks"]["write_email_es"]["judge"], 6.0, msg="(9+3)/2 and 6: two votes, not three")
        self.assertEqual(m["judge_twice_flags"], ["write_email_es"])
        self.assertAlmostEqual(m["judge_twice_gap"], 6.0)
        self.assertGreater(m["judge_hw"], 0)
        self.assertIsNone(m.get("quality_hw"), "a single-run row gets no band from grading alone")


class ReportPanel(unittest.TestCase):
    def grades(self, lenient_extra=3.0):
        """Judge A is lenient by `lenient_extra`. 30 outside answers graded by A, B, C; one answer from A's family graded
        by B and C only. Every answer has the same true quality 6."""
        rows = []
        A_, B_, C_ = "a/judge", "b/judge", "c/judge"
        for i in range(30):
            rows += [grade(f"m{i}", A_, 6 + lenient_extra), grade(f"m{i}", B_, 6), grade(f"m{i}", C_, 6)]
        rows += [grade("a/sibling", B_, 6), grade("a/sibling", C_, 6)]
        return rows

    def test_strictness_is_evened_out(self):
        with mock.patch.dict(report.CFG, {"judge_panel": {"tag": "p1"}}):
            tag, g, off = report.judge_panel_grades(self.grades())
        self.assertEqual(tag, "p1")
        fix = lambda k: sum(x["score"] - off[j] for j, x in g[k].items()) / len(g[k])  # noqa: E731
        self.assertAlmostEqual(fix(("m0", "write_email_es", 0)), fix(("a/sibling", "write_email_es", 0)), places=6)

    def test_planted_lenient_judge_would_skew_without_offsets(self):
        # checker for the checker: without the offset step the sibling (one judge short) scores 1 point lower
        with mock.patch.dict(report.CFG, {"judge_panel": {"tag": "p1"}}):
            _, g, _ = report.judge_panel_grades(self.grades())
        raw = lambda k: sum(x["score"] for x in g[k].values()) / len(g[k])  # noqa: E731
        self.assertAlmostEqual(raw(("m0", "write_email_es", 0)) - raw(("a/sibling", "write_email_es", 0)), 1.0)

    def test_grades_from_an_earlier_tag_stand_in_as_older_grades(self):
        text = "Estimado alumno: acepto tu entrega."
        base = {"model": "g/gemma", "test": "q:write_email_es", "rep": 0, "answer": text, "final": True, "score": 1.0, "note": ""}
        with mock.patch.dict(report.CFG, {"judge_panel": {"tag": "p2"}}):
            _, M = report.aggregate([base, grade("g/gemma", "a/j", 6, text=text, tag="p1")])
        self.assertEqual(M["g/gemma"]["judge_legacy_n"], 1)
        self.assertAlmostEqual(M["g/gemma"]["tasks"]["write_email_es"]["judge"], 6.0)

    def test_tag_from_records_when_config_has_none(self):
        rows = [dict(grade("m", "a", 5, tag="p0"), ts="2026-12-01"), dict(grade("m", "a", 5, tag="p1"), ts="2026-12-14")]
        with mock.patch.dict(report.CFG, {}, clear=True):
            self.assertEqual(report.judge_panel_grades(rows)[0], "p1")
            self.assertEqual(report.judge_panel_grades([])[0], None)

    def test_aggregate_prefers_panel_grades_of_the_same_answer(self):
        text = "Estimado alumno: acepto tu entrega con 10% de penalización. Te ofrezco asesoría el jueves a las 11. Saludos."
        base = {"model": "g/gemma", "test": "q:write_email_es", "rep": 0, "answer": text, "final": True, "score": 1.0, "note": ""}
        legacy = [{"type": "judge", "model": "g/gemma", "task": "write_email_es", "judge": "old", "score": 10, "rep": 0, "final": True}]
        panel = [grade("g/gemma", j, 4, text=text) for j in ("a/j", "b/j")]
        with mock.patch.dict(report.CFG, {"judge_panel": {"tag": "p1"}}):
            _, M = report.aggregate([base] + legacy + panel)
            m = M["g/gemma"]
            self.assertEqual((m["judge_panel_n"], m["judge_legacy_n"]), (1, 0))
            self.assertAlmostEqual(m["tasks"]["write_email_es"]["judge"], 4.0)
            # one panel judge of two so far: not enough, the older grade stands in
            half = [dict(panel[0], need=["a/j", "b/j"])]
            _, M = report.aggregate([base] + legacy + half)
            self.assertEqual((M["g/gemma"]["judge_panel_n"], M["g/gemma"]["judge_legacy_n"]), (0, 1))
            # a judge that gave up (2 unreadable replies) no longer holds the answer back
            gave_up = [dict(grade("g/gemma", "b/j", None, text=text))] * 2
            _, M = report.aggregate([base] + legacy + half + gave_up)
            self.assertEqual(M["g/gemma"]["judge_panel_n"], 1)
            # the answer was re-run: the panel grades were for the old text, so the older grade stands in and is counted
            _, M = report.aggregate([dict(base, answer=text + " Nuevo.")] + legacy + panel)
            self.assertEqual((M["g/gemma"]["judge_panel_n"], M["g/gemma"]["judge_legacy_n"]), (0, 1))
            self.assertAlmostEqual(M["g/gemma"]["tasks"]["write_email_es"]["judge"], 10.0)


if __name__ == "__main__":
    unittest.main()
