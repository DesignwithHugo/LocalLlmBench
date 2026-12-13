"""Self-sufficiency layer (Dec 2026 automation studio, cycle 1): stall watchdog, pick-change alerts, build snapshot.
Each check gets a planted failure it must catch and a healthy case it must leave alone (checkers for the checkers)."""
import json, os, sys, tempfile, time, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import bench as B  # noqa: E402
import report as R  # noqa: E402

H = 3600
CFG = {"stall_alert_h": 3, "stall_restart_h": 6, "stall_quiet_h": 2, "stall_restarts_per_day": 2}


def ev(kind="working", since_h=10, result_h=None, quiet_h=None, restarts=(), cfg=CFG):
    """Hours are 'how long ago'. result_h None = no result file."""
    now = 1_000_000.0
    return B.health_eval(now, kind, now - since_h * H, None if result_h is None else now - result_h * H,
                         None if quiet_h is None else now - quiet_h * H, [now - r * H for r in restarts], cfg)


class HealthEval(unittest.TestCase):
    def test_recent_result_is_ok(self):
        self.assertEqual(ev(result_h=0.5, quiet_h=0.1)["status"], "ok")

    def test_waits_pauses_and_idle_never_stall(self):
        for kind in ("waiting", "paused", "idle", "starting"):
            r = ev(kind=kind, result_h=48, quiet_h=48)
            self.assertEqual((r["status"], r["action"]), (kind, None))

    def test_planted_stall_alerts(self):
        r = ev(result_h=3.5, quiet_h=0.2)
        self.assertEqual((r["status"], r["action"]), ("stalled", "alert"))

    def test_busy_main_loop_is_not_restarted(self):  # logging but no results: alert only, a restart could cut real work
        self.assertEqual(ev(result_h=7, quiet_h=0.5)["action"], "alert")

    def test_hung_main_loop_restarts(self):
        r = ev(result_h=7, quiet_h=3)
        self.assertEqual((r["status"], r["action"]), ("stalled", "restart"))

    def test_restart_limit_turns_to_stuck(self):
        r = ev(result_h=7, quiet_h=3, restarts=(1, 5))
        self.assertEqual((r["status"], r["action"]), ("stuck", "alert"))

    def test_old_restarts_do_not_count(self):
        self.assertEqual(ev(result_h=7, quiet_h=3, restarts=(25, 30))["action"], "restart")

    def test_clock_starts_when_work_starts(self):  # a result from before a long pause is not a stall
        self.assertEqual(ev(since_h=1, result_h=40, quiet_h=1)["status"], "ok")

    def test_switches_turn_steps_off(self):
        for k in ("stall_restart_h", "stall_quiet_h", "stall_restarts_per_day"):
            r = ev(result_h=7, quiet_h=3, cfg={**CFG, k: 0})
            self.assertEqual((r["status"], r["action"]), ("stalled", "alert"), k)
        self.assertIsNone(ev(result_h=70, quiet_h=70, cfg={**CFG, "stall_alert_h": 0})["action"])

    def test_defaults_are_on(self):
        for k in CFG:
            self.assertTrue(B.DEFAULTS.get(k), k)


class HealthTick(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.results = os.path.join(d, "results.jsonl")
        open(self.results, "w").write("{}\n")
        old = time.time() - 4 * H
        os.utime(self.results, (old, old))
        self.logs = []
        self.patches = [mock.patch.object(B, "RESULTS", self.results), mock.patch.object(B, "HEALTH", os.path.join(d, "h.json")),
                        mock.patch.object(B, "CFG", {**B.CFG, **CFG}), mock.patch.object(B, "log", self.logs.append),
                        mock.patch.object(B.L, "disk_free_gb", lambda: 50.0), mock.patch.object(B, "PROGRESS", [time.time()]),
                        mock.patch.object(B, "_HEALTH_ALERTED", [None]), mock.patch.object(B, "_HEALTH_LAST_TICK", [None]),
                        mock.patch.object(B, "STATE", {"kind": "working", "detail": "m1", "since": time.time() - 5 * H})]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_writes_health_and_alerts_once_per_episode(self):
        out = B.health_tick()
        B.health_tick()
        self.assertEqual(out["status"], "stalled")
        self.assertEqual(json.load(open(B.HEALTH))["status"], "stalled")
        self.assertEqual(len([x for x in self.logs if x.startswith("STALL")]), 1)

    def test_restart_is_recorded_before_exec(self):
        B.PROGRESS[0] = time.time() - 3 * H
        B.STATE["since"] = time.time() - 8 * H
        old = time.time() - 7 * H
        os.utime(self.results, (old, old))
        with mock.patch.object(B.os, "execv", side_effect=SystemExit) as ex, mock.patch.object(B.L, "unload_all") as un:
            with self.assertRaises(SystemExit):
                B.health_tick()
        ex.assert_called_once()
        un.assert_called_once()
        self.assertEqual(len(json.load(open(B.HEALTH))["restarts"]), 1)

    def test_persisted_restart_limit_holds_after_exec(self):
        json.dump({"restarts": [time.time() - H, time.time() - 2 * H]}, open(B.HEALTH, "w"))
        B.PROGRESS[0] = time.time() - 3 * H
        B.STATE["since"] = time.time() - 8 * H
        old = time.time() - 7 * H
        os.utime(self.results, (old, old))
        with mock.patch.object(B.os, "execv") as ex:
            out = B.health_tick()
        ex.assert_not_called()
        self.assertEqual(out["status"], "stuck")
        self.assertTrue(any("restart limit" in x for x in self.logs))

    def test_wake_from_sleep_is_not_a_hang(self):
        B.PROGRESS[0] = time.time() - 3 * H
        B.STATE["since"] = time.time() - 8 * H
        old = time.time() - 7 * H
        os.utime(self.results, (old, old))
        B._HEALTH_LAST_TICK[0] = time.time() - 7 * H  # the last tick was before the sleep
        with mock.patch.object(B.os, "execv") as ex:
            out = B.health_tick()
        ex.assert_not_called()
        self.assertEqual(out["status"], "ok")

    def test_second_stall_in_the_same_state_alerts_again(self):
        B.health_tick()
        now = time.time()
        os.utime(self.results, (now, now))  # a row arrives: episode over
        B.health_tick()
        old = now - 4 * H
        os.utime(self.results, (old, old))  # and it stalls again
        B.health_tick()
        self.assertEqual(len([x for x in self.logs if x.startswith("STALL")]), 2)

    def test_waits_inside_work_do_not_stall(self):
        with B.waiting("disk space"):
            self.assertEqual(B.health_tick()["status"], "waiting")
        self.assertEqual(B.STATE["kind"], "working")
        self.assertEqual(B.health_tick()["status"], "ok")  # the clock restarts after the wait


class States(unittest.TestCase):
    def test_only_the_main_thread_counts_as_progress(self):
        import threading
        with mock.patch.object(B, "PROGRESS", [0.0]), mock.patch.object(B, "LOG", os.devnull), mock.patch("builtins.print"):
            t = threading.Thread(target=B.log, args=("download 50%",))
            t.start(); t.join()
            self.assertEqual(B.PROGRESS[0], 0.0)
            B.log("main loop line")
            self.assertGreater(B.PROGRESS[0], 0.0)

    def test_download_wait_is_a_wait(self):
        seen = []
        with mock.patch.object(B, "STATE", {"kind": "working", "detail": "m", "since": 0.0}), \
                mock.patch.object(B, "active_downloads", lambda: seen.append(B.STATE["kind"]) or []):
            B.wait_downloads()
        self.assertEqual(seen, ["waiting"])


class PickChanges(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.logs = []
        self.patches = [mock.patch.object(B, "PICKS_LAST", os.path.join(d, "last.json")),
                        mock.patch.object(B, "PICK_CHANGES", os.path.join(d, "changes.jsonl")),
                        mock.patch.object(B, "log", self.logs.append)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    P1 = [{"label": "Coding", "key": "a", "sure": "clear lead"}, {"label": "Spanish", "key": "s", "sure": ""}]

    def test_first_build_is_baseline_only(self):
        self.assertEqual(B.note_pick_changes(self.P1), [])
        self.assertFalse(os.path.exists(B.PICK_CHANGES))
        self.assertTrue(os.path.exists(B.PICKS_LAST))

    def test_same_picks_say_nothing(self):
        B.note_pick_changes(self.P1)
        self.assertEqual(B.note_pick_changes(self.P1), [])
        self.assertEqual(self.logs, [])

    def test_planted_change_is_logged_and_saved(self):
        B.note_pick_changes(self.P1)
        new = [{"label": "Coding", "key": "b", "sure": "tie with a"}, {"label": "Vision", "key": "v", "sure": ""}]
        ch = B.note_pick_changes(new)
        self.assertEqual([(c["label"], c["old"], c["new"]) for c in ch],
                         [("Coding", "a", "b"), ("Spanish", "s", None), ("Vision", None, "v")])
        self.assertEqual(len(open(B.PICK_CHANGES).read().splitlines()), 3)
        self.assertIn("PICK CHANGE: Coding: a -> b (tie with a)", self.logs)
        self.assertEqual(B.note_pick_changes(new), [])  # the new picks are the baseline now

    def test_tie_flip_is_not_news(self):
        B.note_pick_changes([{"label": "Coding", "key": "a", "sure": "tie with b"}])
        self.assertEqual(B.note_pick_changes([{"label": "Coding", "key": "b", "sure": "tie with a"}]), [])
        self.assertEqual(json.load(open(B.PICKS_LAST))[0]["key"], "b")

    def test_renamed_label_same_model_is_not_news(self):
        B.note_pick_changes([{"label": "Agents (fewest slips)", "key": "a", "sure": ""}, {"label": "Coding", "key": "c", "sure": ""}])
        ch = B.note_pick_changes([{"label": "Agents (after the slip penalty)", "key": "a", "sure": "tie with b"},
                                  {"label": "Coding", "key": "c", "sure": ""}])
        self.assertEqual(ch, [])
        self.assertFalse(os.path.exists(B.PICK_CHANGES))
        self.assertEqual(json.load(open(B.PICKS_LAST))[0]["label"], "Agents (after the slip penalty)")

    def test_rename_does_not_hide_a_real_change(self):
        B.note_pick_changes([{"label": "Agents (old)", "key": "a", "sure": ""}, {"label": "Coding", "key": "c", "sure": ""}])
        ch = B.note_pick_changes([{"label": "Agents (new)", "key": "z", "sure": ""}, {"label": "Coding", "key": "a", "sure": ""}])
        self.assertEqual([(c["label"], c["old"], c["new"]) for c in ch],
                         [("Agents (new)", None, "z"), ("Agents (old)", "a", None), ("Coding", "c", "a")])

    def test_swapped_models_under_renamed_labels_are_news(self):
        old = [{"label": "A (x)", "key": "a"}, {"label": "B (x)", "key": "b"}]
        new = [{"label": "A (y)", "key": "b"}, {"label": "B (y)", "key": "a"}]
        self.assertEqual(len(B.pick_diff(old, new)), 4)

    def test_retired_use_case_is_news_even_with_the_same_model(self):
        self.assertEqual(len(B.pick_diff([{"label": "Vision", "key": "a"}], [{"label": "Agents", "key": "a"}])), 2)

    def test_one_label_lost_two_gained_is_not_paired(self):
        old = [{"label": "A (x)", "key": "a"}]
        new = [{"label": "A (y)", "key": "a"}, {"label": "A (z)", "key": "a"}]
        self.assertEqual(len(B.pick_diff(old, new)), 3)

    def test_two_labels_for_one_model_are_not_paired_by_guess(self):
        old = [{"label": "X (1)", "key": "a"}, {"label": "X (2)", "key": "a"}]
        new = [{"label": "X (3)", "key": "a"}]
        self.assertEqual(len(B.pick_diff(old, new)), 3)

    def test_empty_build_is_not_a_verdict(self):
        B.note_pick_changes(self.P1)
        self.assertEqual(B.note_pick_changes([]), [])
        self.assertEqual(json.load(open(B.PICKS_LAST)), self.P1)


class Snapshot(unittest.TestCase):
    def test_stops_at_the_snapshot_and_skips_a_half_written_row(self):
        with tempfile.NamedTemporaryFile("wb", suffix=".jsonl", delete=False) as f:
            f.write(b'{"a": 1}\n{"a": 2}\n')
            size = f.tell()
            f.write(b'{"a": 3}\n{"a": 4')  # rows appended during the build, the last one still being written
            p = f.name
        try:
            self.assertEqual(len(list(R.snapshot_lines(p, size))), 2)
            self.assertEqual(len(list(R.snapshot_lines(p))), 3)
        finally:
            os.remove(p)

    def test_qa_json_lists_the_picks(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(R, "RESULTS", os.path.join(d, "results.jsonl")), \
                mock.patch.dict(R.UC_WIN, {"code": ({"key": "a"}, "best")}, clear=True), \
                mock.patch.dict(R.UC_SURE, {"code": ("Coding", "clear lead")}, clear=True), \
                mock.patch.dict(R.PICKED, {"q": ["Best overall"]}, clear=True):
            R.pick_checks({"a": {"key": "a"}, "q": {"key": "q"}}, {})
            picks = json.load(open(os.path.join(d, "qa.json")))["picks"]
        self.assertIn({"label": "Coding", "key": "a", "sure": "clear lead"}, picks)
        self.assertIn({"label": "Best overall", "key": "q", "sure": ""}, picks)


if __name__ == "__main__":
    unittest.main()
