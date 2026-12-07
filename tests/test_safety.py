"""Behavior behind the README's safety promises, on fakes (no LM Studio, no real models)."""
import json, os, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import bench as B  # noqa: E402
import tasks as T  # noqa: E402


class DeleteWhenDone(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        home = self.tmp.name
        self.models = os.path.join(home, ".lmstudio", "models")
        self.data = os.path.join(home, "data")
        os.makedirs(os.path.join(self.models, "pub", "m1"))
        os.makedirs(self.data)
        self.victim = os.path.join(home, "outside.txt")
        for p in (os.path.join(self.models, "pub", "m1", "w.gguf"), self.victim):
            with open(p, "w") as f:
                f.write("x" * 10)
        self.patches = [mock.patch.object(B, "DATA", self.data),
                        mock.patch.object(B.os.path, "expanduser", lambda p: p.replace("~", home)),
                        mock.patch.object(B.L, "unload_all", lambda *a, **k: None),
                        mock.patch.object(B, "log", lambda *a, **k: None)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def run_entries(self, entries, pending=False):
        with open(os.path.join(self.data, "delete_when_done.json"), "w") as f:
            json.dump(entries, f)
        with mock.patch.object(B, "pending", lambda m, d: pending):
            B.delete_when_done([{"key": "m1"}], {})

    def test_never_leaves_the_models_folder(self):
        self.run_entries([{"after": ["m1"], "paths": ["../../outside.txt", "/etc/hosts"]}])
        self.assertTrue(os.path.exists(self.victim))

    def test_waits_while_tests_are_pending(self):
        self.run_entries([{"after": ["m1"], "paths": ["pub/m1"]}], pending=True)
        self.assertTrue(os.path.exists(os.path.join(self.models, "pub", "m1", "w.gguf")))

    def test_waits_for_a_missing_model(self):
        self.run_entries([{"after": ["gone"], "paths": ["pub/m1"]}])
        self.assertTrue(os.path.exists(os.path.join(self.models, "pub", "m1", "w.gguf")))

    def test_deletes_a_listed_finished_model(self):
        self.run_entries([{"after": ["m1"], "paths": ["pub/m1"]}])
        self.assertFalse(os.path.exists(os.path.join(self.models, "pub", "m1")))


class ModelCode(unittest.TestCase):
    def test_model_code_cannot_read_our_secrets(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test-secret"}):
            score, _ = T.run_py_tests("import os\nk = os.environ.get('ANTHROPIC_API_KEY')", ["k is None"])
        self.assertEqual(score, 1.0)

    def test_runaway_code_times_out(self):
        score, _ = T.run_py_tests("while True: pass", ["True"], timeout=1)
        self.assertEqual(score, 0)


if __name__ == "__main__":
    unittest.main()
