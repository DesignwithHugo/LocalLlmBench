"""alias_keys keeps a tested model's key when LM Studio renames it (Dec 14: a judge renamed to publisher/name paused the panel)."""
import os, sys, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import bench

META = [{"type": "meta", "model": "ornith-1.5-35b-a3b",
         "meta": {"quant": "Q4_K_M", "path": "ornith-ai/Ornith-1.5-35B-A3B-GGUF/Ornith-1.5-35B-Q4_K_M.gguf"}},
        {"type": "meta", "model": "flint", "meta": {"quant": "Q4_K_M", "path": "x/Flint-GGUF/Flint-Q4_K_M.gguf"}}]


def run(models):
    with mock.patch.object(bench, "load_results", return_value=META):
        return {m["key"]: m.get("load_key") for m in bench.alias_keys(models)}


class AliasKeys(unittest.TestCase):
    def test_publisher_rename_keeps_key_by_path(self):
        out = run([{"key": "ornith-ai/ornith-1.5-35b-a3b", "path": "ornith-ai/Ornith-1.5-35B-A3B-GGUF/Ornith-1.5-35B-Q4_K_M.gguf"},
                   {"key": "atomicchat/ornith-1.5-35b-a3b", "path": "AtomicChat/Ornith-1.5-35B-A3B-GGUF/Ornith-AD-Q5_K-Q4_K.gguf"}])
        self.assertEqual(out["ornith-1.5-35b-a3b"], "ornith-ai/ornith-1.5-35b-a3b")
        self.assertIn("atomicchat/ornith-1.5-35b-a3b", out)  # another file keeps its own key

    def test_listed_old_key_is_left_alone(self):
        out = run([{"key": "ornith-1.5-35b-a3b", "path": "ornith-ai/Ornith-1.5-35B-A3B-GGUF/Ornith-1.5-35B-Q4_K_M.gguf"}])
        self.assertEqual(out, {"ornith-1.5-35b-a3b": None})

    def test_quant_rename_still_works(self):
        out = run([{"key": "flint@q4_k_m", "path": "other/path.gguf"}, {"key": "flint@q8_0", "path": "x/q8.gguf"}])
        self.assertEqual(out.get("flint"), "flint@q4_k_m")


class JudgeByPath(unittest.TestCase):
    def test_renamed_judge_found_by_file_even_when_both_names_have_rows(self):
        res = META + [{"type": "meta", "model": "ornith-ai/ornith-1.5-35b-a3b",
                       "meta": {"path": "ornith-ai/Ornith-1.5-35B-A3B-GGUF/Ornith-1.5-35B-Q4_K_M.gguf"}}]
        pool = {"ornith-ai/ornith-1.5-35b-a3b": {"key": "ornith-ai/ornith-1.5-35b-a3b",
                                                 "path": "ornith-ai/Ornith-1.5-35B-A3B-GGUF/Ornith-1.5-35B-Q4_K_M.gguf"},
                "atomicchat/ornith-1.5-35b-a3b": {"key": "atomicchat/ornith-1.5-35b-a3b", "path": "AtomicChat/x.gguf"}}
        m = bench.judge_by_path("ornith-1.5-35b-a3b", pool, res)
        self.assertEqual((m["key"], m["load_key"]), ("ornith-1.5-35b-a3b", "ornith-ai/ornith-1.5-35b-a3b"))

    def test_no_file_match_stays_missing(self):
        self.assertIsNone(bench.judge_by_path("ornith-1.5-35b-a3b", {"a": {"key": "a", "path": "other.gguf"}}, META))
        self.assertIsNone(bench.judge_by_path("never-tested", {"a": {"key": "a", "path": ""}}, META))


if __name__ == "__main__":
    unittest.main()
