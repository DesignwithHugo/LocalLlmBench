"""A quality run that never reached the model (LM Studio closed) is not done: it runs again, at most OUTAGE_TRIES times."""
import os, sys, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import bench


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
        self.assertIn(("m", "short", 1), done([row(test="short", note="Connection refused")]))


if __name__ == "__main__":
    unittest.main()
