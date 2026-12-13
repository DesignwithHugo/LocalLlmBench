"""A judge kept under an alias key loads through LM Studio's own id (load_key), like any benched model."""
import os, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import bench


class JudgeLoadKey(unittest.TestCase):
    def test_alias_judge_keeps_load_key(self):
        m = {"key": "unsloth/qwen4-35b-a3b", "load_key": "qwen4-35b-a3b@q4_k_s", "format": "gguf",
             "path": "unsloth/Qwen4-35B-A3B-GGUF/Qwen4-35B-A3B-UD-Q4_K_S-00001-of-00002.gguf"}
        c = bench.Ctx(bench.judge_ctx_model(m))
        self.assertEqual(c.key, "unsloth/qwen4-35b-a3b")
        self.assertEqual(c.load_key, "qwen4-35b-a3b@q4_k_s")
        self.assertTrue(c.gguf)

    def test_plain_judge_loads_by_its_key(self):
        c = bench.Ctx(bench.judge_ctx_model({"key": "ornith-1.5-35b-a3b"}))
        self.assertEqual(c.load_key, "ornith-1.5-35b-a3b")


if __name__ == "__main__":
    unittest.main()
