"""Numbers the README states about the code must match the code (skipped when there is no README)."""
import os, re, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
README = os.path.join(ROOT, "README.md")


@unittest.skipUnless(os.path.exists(README), "no README.md")
class ReadmeFacts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import agent, bench, summaries, tasks
        cls.A, cls.B, cls.S, cls.T = agent, bench, summaries, tasks
        cls.text = open(README, encoding="utf-8").read()

    def nums(self, pattern):
        found = re.findall(pattern, self.text)
        self.assertTrue(found, f"README no longer says {pattern!r}: update this test or the README")
        return found

    def test_task_counts(self):
        q = self.T.tasks()
        vis = sum(t["kind"] == "vision" for t in q)
        for n, text, v in self.nums(r"(\d+) small tasks \((\d+) text, (\d+) vision\)"):
            self.assertEqual((int(n), int(text), int(v)), (len(q), len(q) - vis, vis))
        for n in self.nums(r"(\d+) multi-step tool(?:-use)? tasks"):
            self.assertEqual(int(n), len(self.A.TASKS))
        for n in self.nums(r"(\d+) (?:more tasks|agent tasks) rebuilt"):
            self.assertEqual(int(n), len(self.A.FIELD_TASKS))
        for n in self.nums(r"(\d+) harder agent tasks"):
            self.assertEqual(int(n), len(self.A.HARD_TASKS))

    def test_summary_documents(self):
        langs = [v[0] for v in self.S.DOC_SPECS.values()]
        for n, es, en, mix in self.nums(r"(\d+) synthetic documents \((\d+) in Spanish, (\d+) in English, (\d+) mixed\)"):
            self.assertEqual((int(n), int(es), int(en), int(mix)),
                             (len(langs), langs.count("es"), langs.count("en"), len(langs) - langs.count("es") - langs.count("en")))

    def test_thresholds(self):
        B, D = self.B, self.B.DEFAULTS
        for n in self.nums(r"swap grows more than (\d+) GB"):
            self.assertEqual(float(n), B.SWAP_ABORT_GB)
        for n in self.nums(r"free disk drops below (\d+) GB"):
            self.assertEqual(float(n), B.DISK_ABORT_GB)
        for n in self.nums(r"pauses? under (\d+) GB"):
            self.assertEqual(int(n), B.LOW_DISK_GB)
        for n in self.nums(r"(\d+) GB or more<br/>free on disk"):
            self.assertEqual(int(n), B.LOW_DISK_GB)
        for n in self.nums(r"`slow_tps` \((\d+) tok/s\)"):
            self.assertEqual(int(n), D["slow_tps"])
        for n in self.nums(r"`max_fill_min` \((\d+) minutes\)"):
            self.assertEqual(int(n), D["max_fill_min"])
        for n in self.nums(r"`repeat_trials` \((\d+)\)"):
            self.assertEqual(int(n), D["repeat_trials"])
        for n in self.nums(r"never above (\d+)k by default"):
            self.assertEqual(int(n), B.LOAD_MAX_CAP_TOKENS // 1000)

    def test_code_timeout(self):
        import inspect
        limit = max(inspect.signature(self.T.run_py_tests).parameters["timeout"].default,
                    inspect.signature(self.A.run_suite).parameters["timeout"].default)
        for n in self.nums(r"timeout of (\d+) seconds or less"):
            self.assertLessEqual(limit, int(n))


if __name__ == "__main__":
    unittest.main()
