"""A long-prompt run that spent its whole cap reasoning is asked again with room to answer, for the recall score only."""
import os, sys, types, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import bench
import report

CODE = "azul-4821"
CUT = {"answer": "", "reasoning": "hmm", "finish": "length", "completion_tokens": 512, "reasoning_tokens": 509, "prompt_tokens": 60000}


def ans(text, finish="stop", tokens=900, reasoning=700):
    return {"answer": text, "reasoning": "", "finish": finish, "completion_tokens": tokens, "reasoning_tokens": reasoning}


class RecallRetake(unittest.TestCase):
    def take(self, first, second, ctx=65536, code=CODE):
        c = types.SimpleNamespace(ident="m", ctx=ctx)
        with mock.patch.object(bench.L, "chat_stream", return_value=second) as call, mock.patch.object(bench, "log"):
            return bench.recall_retake(c, [], code, first), call

    def test_cut_off_run_gets_a_second_answer(self):
        r, call = self.take(CUT, ans(f"Es {CODE}."))
        self.assertEqual(r["needle"], 1.0)
        self.assertEqual(call.call_args.kwargs["max_tokens"], 4096)

    def test_finished_or_scored_runs_are_left_alone(self):
        for first in (dict(CUT, finish="stop"), dict(CUT, reasoning_tokens=200), dict(CUT, reasoning=CODE)):
            r, call = self.take(first, ans(CODE))
            self.assertIsNone(r)
            call.assert_not_called()

    def test_stays_inside_the_window(self):
        _, call = self.take(CUT, ans(CODE), ctx=62000)
        self.assertEqual(call.call_args.kwargs["max_tokens"], 62000 - 60000 - 64)
        r, call = self.take(CUT, ans(CODE), ctx=60500)
        self.assertIsNone(r)
        call.assert_not_called()

    def test_unknown_prompt_size_is_not_asked_again(self):
        r, call = self.take(dict(CUT, prompt_tokens=None), ans(CODE))
        self.assertIsNone(r)
        call.assert_not_called()

    def test_stream_that_ended_early_is_no_answer(self):
        self.assertIsNone(self.take(CUT, ans("No lo", finish=None))[0])

    def test_failed_call_keeps_the_first_run(self):
        self.assertIsNone(self.take(CUT, {"error": "terminated"})[0])

    def test_report_scores_the_second_answer(self):
        row = {"needle": 0.0, "finish": "length", "completion_tokens": 512, "reasoning_tokens": 509}
        self.assertIsNone(report.needle_of(row))
        for second, want in ((ans(CODE), 1.0), (ans("No lo sé."), 0.0), (ans("", "length", 4096, 4090), None)):
            again = self.take(CUT, second)[0]
            self.assertEqual(report.needle_of(dict(row, needle_retake=again)), want)


class FollowUp(unittest.TestCase):
    """run_with_retry(after=...): nothing that happens during the follow-up may cost the first result."""

    def run_it(self, trips=(None, None), after=lambda d: {"x": 1}, disturbed=False):
        guard = mock.Mock()
        guard.disarm.side_effect = list(trips)
        saved = []
        with mock.patch.multiple(bench, GUARD=guard, check_pause=mock.Mock(), wait_for_disk=mock.Mock(), log=mock.Mock(),
                                 CURRENT_CTX_RESET=[False], timed=lambda fn: (fn(), disturbed, 0),
                                 finish=lambda m, test, rep, data, ok=True: saved.append((ok, data))):
            try:
                bench.run_with_retry({"key": "m"}, "d60k", 0, lambda: (True, {"tps": 50}), max_disturbed=0, after=after)
                paused = False
            except bench.Paused:
                paused = True
        return saved, paused

    def test_extra_fields_are_added(self):
        self.assertEqual(self.run_it(), ([(True, {"tps": 50, "disturbed": False, "x": 1})], False))

    def test_guard_trip_keeps_the_first_result(self):
        self.assertEqual(self.run_it(trips=(None, "swap grew")), ([(True, {"tps": 50, "disturbed": False})], False))

    def test_blackout_saves_then_pauses(self):
        self.assertEqual(self.run_it(trips=(None, "blackout 08:00")), ([(True, {"tps": 50, "disturbed": False})], True))

    def test_crash_keeps_the_first_result(self):
        self.assertEqual(self.run_it(after=lambda d: 1 / 0), ([(True, {"tps": 50, "disturbed": False})], False))

    def test_first_run_aborted_by_the_guard_has_no_follow_up(self):
        after = mock.Mock()
        saved, _ = self.run_it(trips=("swap grew",), after=after)
        self.assertFalse(saved[0][0])
        after.assert_not_called()


if __name__ == "__main__":
    unittest.main()
