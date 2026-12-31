"""Report rows a reader can tell apart, and a published raw file that rebuilds the published README."""
import json, os, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import report


class Names(unittest.TestCase):
    def test_same_model_and_quant_from_two_publishers(self):
        M = {"qwen3.8-27b": {"key": "qwen3.8-27b", "name": "qwen3.8-27b Q4_K_M (GGUF)"},
             "bartowski/qwen3.8-27b": {"key": "bartowski/qwen3.8-27b", "name": "qwen3.8-27b Q4_K_M (GGUF)"},
             "x@q4_k_s": {"key": "x@q4_k_s", "name": "x Q4_K_S (GGUF)"}, "x": {"key": "x", "name": "x Q4_K_S (GGUF)"},
             "solo": {"key": "solo", "name": "solo (GGUF)"}}
        report.dedupe_names(M)
        names = [a["name"] for a in M.values()]
        self.assertEqual(len(names), len(set(names)), names)
        self.assertEqual(M["bartowski/qwen3.8-27b"]["name"], "qwen3.8-27b Q4_K_M (GGUF, bartowski)")
        self.assertEqual(M["x@q4_k_s"]["name"], "x Q4_K_S (GGUF, @q4_k_s)")
        self.assertEqual(M["solo"]["name"], "solo (GGUF)")

    def test_obsidian_link_keeps_the_table_cell_whole(self):
        cell = report.lk({"key": "solo", "name": "solo (GGUF)"})
        self.assertEqual(cell, "[[solo-gguf\\|solo (GGUF)]]")


class Invalidated(unittest.TestCase):
    def test_rule_drops_redone_rows_only(self):
        d = tempfile.mkdtemp()
        json.dump([{"model": "old", "test_prefix": "", "before": "2026-11-01"}], open(os.path.join(d, "invalidate.json"), "w"))
        saved = report.RESULTS
        report.RESULTS = os.path.join(d, "results.jsonl")
        try:
            bad = report.invalidated()
            self.assertTrue(bad({"model": "old", "test": "short", "ts": "2026-10-20T10:00"}))
            self.assertFalse(bad({"model": "old", "test": "short", "ts": "2026-11-02T10:00"}))
            self.assertFalse(bad({"model": "new", "test": "short", "ts": "2026-10-20T10:00"}))
            os.remove(os.path.join(d, "invalidate.json"))
            self.assertIsNone(report.invalidated())
        finally:
            report.RESULTS = saved


if __name__ == "__main__":
    unittest.main()
