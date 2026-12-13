"""A re-run round with "tests": ["speed"] plans only load, speed and memory readings."""
import os, sys, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import bench


def model(tests=None):
    rd = {"tag": "x", "models": ["m"]}
    if tests:
        rd["tests"] = tests
    return {"key": "m@rt-x", "type": "llm", "format": "gguf", "path": "a/m.gguf", "rerun": rd, "rerun_base": "m",
            "max_ctx": 131072}


class RerunTests(unittest.TestCase):
    def plan(self, m):
        with mock.patch.object(bench, "std_ctx", lambda m: 65536):
            return [t for t, _ in bench.plan(m)]

    def test_speed_only(self):
        p = self.plan(model(["speed"]))
        self.assertIn("load_std", p)
        self.assertIn("d60k", p)
        self.assertFalse(any(t.startswith(("q:", "ag:", "fx:", "hx:")) for t in p), p)

    def test_default_is_full(self):
        p = self.plan(model())
        self.assertTrue(any(t.startswith("q:") for t in p))
        self.assertTrue(any(t.startswith("fx:") for t in p))


if __name__ == "__main__":
    unittest.main()
