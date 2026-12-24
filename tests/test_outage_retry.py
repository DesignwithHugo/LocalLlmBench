"""A quality run that never reached the model (LM Studio closed) is not done: it runs again, at most OUTAGE_TRIES times."""
import os, sys, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import bench
import report


def row(rep=1, note="", answer="", test="q:write_email_es"):
    return {"model": "m", "test": test, "rep": rep, "final": True, "ok": False, "note": note, "answer": answer, "score": 0}


def done(rows):
    with mock.patch.object(bench, "load_results", return_value=rows):
        return bench.done_set()


class OutageRetry(unittest.TestCase):
    def test_outage_is_not_done(self):
        self.assertNotIn(("m", "q:write_email_es", 1), done([row(note="<urlopen error [Errno 61] Connection refused>")]))

    def test_missing_model_and_full_disk_are_outages(self):
        self.assertNotIn(("m", "q:write_email_es", 1), done([row(note='Model "ornith-1.5-35b-a3b" not found')]))
        self.assertNotIn(("m", "q:write_email_es", 1), done([row(note="OSError: [Errno 28] No space left on device")]))

    def test_gives_up_after_tries(self):
        rows = [row(note="Connection refused")] * bench.OUTAGE_TRIES
        self.assertIn(("m", "q:write_email_es", 1), done(rows))

    def test_real_answers_and_other_failures_count(self):
        self.assertIn(("m", "q:write_email_es", 1), done([row(answer="Hola", note="")]))
        self.assertIn(("m", "q:write_email_es", 1), done([row(note="HTTP Error 400: Bad Request")]))
        self.assertIn(("m", "short", 1), done([row(test="short", note="HTTP Error 400: Bad Request")]))
        self.assertIn(("m", "short", 1), done([dict(row(test="short", note="Connection refused"), ok=True)]))

    def test_unresolved_model_metadata_is_outage(self):  # Dec 19 Ornith rows
        self.assertNotIn(("m", "q:write_email_es", 1), done([row(note="Failed to resolve model metadata for ornith-1.5-35b-a3b")]))

    def test_terminated_request_is_an_outage(self):  # Dec 19 NemoChonk: three stalled requests in a row, stored as score 0
        note = "error: {'message': 'terminated'}"
        self.assertNotIn(("m", "q:write_email_es", 1), done([row(note=note)]))
        self.assertIn(("m", "q:write_email_es", 1), done([row(note=note, answer="Hola")]))
        self.assertTrue(report.OUTAGE.search(note))
        self.assertFalse(report.OUTAGE.search("the run was terminated early"))

    def test_load_failed_on_resume_retries(self):  # Dec 19: LM Studio's temp folder vanished, 149 rows
        self.assertNotIn(("m", "fx:dry_run", 1), done([dict(row(test="fx:dry_run"), error="load failed on resume")]))

    def test_any_test_type_retries(self):  # Dec 19: speed, reload and agent rows were stored as final failures
        for t in ("short", "d8k", "reload", "ag:long_order", "fx:dry_run"):
            self.assertNotIn(("m", t, 1), done([dict(row(test=t), error="Model unloaded.")]))

    def test_failed_load_with_missing_file(self):  # Dec 19 Qwen4: the reason sits in the load attempts
        r = dict(row(test="load_std", rep=0), tried=[{"ctx": 65536, "ok": False, "error": 'Model "unsloth/qwen4-35b-a3b" not found'}])
        self.assertTrue(bench._outage(r))
        self.assertNotIn(("m", "load_std", 0), done([r]))
        with mock.patch.object(bench, "load_results", return_value=[r] * 2):
            self.assertEqual(bench.outage_tries("m", "load_std", 0), 2)

    def test_outage_load_waits_before_next_try(self):
        bench.OUTAGE_LOAD_FAILED["m"] = 1000.0
        try:
            self.assertTrue(bench.outage_cooling("m", now=1000.0 + bench.OUTAGE_COOLDOWN_S - 1))
            self.assertFalse(bench.outage_cooling("m", now=1000.0 + bench.OUTAGE_COOLDOWN_S + 1))
            self.assertFalse(bench.outage_cooling("other", now=1001.0))
        finally:
            bench.OUTAGE_LOAD_FAILED.pop("m", None)

    def test_ordinary_load_failure_counts(self):
        r = dict(row(test="load_std", rep=0), tried=[{"ctx": 65536, "ok": False, "error": "insufficient memory"}])
        self.assertIn(("m", "load_std", 0), done([r]))


if __name__ == "__main__":
    unittest.main()
