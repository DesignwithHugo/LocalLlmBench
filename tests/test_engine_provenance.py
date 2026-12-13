"""Which engine a row ran on: load records written before Dec 13 2026 carry the engine list read at bench start, which can
name oMLX for an MLX row that the bench switched to mlx-llm right before loading it (Ornith 35B MLX, Oct 31 2026)."""
import json, os, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import bench  # noqa: E402
import report  # noqa: E402

OMLX = {"model_format": "safetensors", "name": "omlx-mac-arm64-apple-metal-advsimd", "version": "0.1.0"}
MLX = {"model_format": "safetensors", "name": "mlx-llm-mac-arm64-apple-metal-advsimd", "version": "1.13.1"}
GGUF = {"model_format": "gguf", "name": "llama.cpp-mac-arm64-apple-metal-advsimd", "version": "2.67.0"}


class EngineStr(unittest.TestCase):
    def test_start_snapshot_naming_the_other_engine_is_stale(self):
        e = report.engine_str([GGUF, OMLX], "MLX 4bit", "ornith-1.5-35b-a3b-mlx")
        self.assertEqual(e, "MLX")
        self.assertFalse(report.ran_on_omlx({"key": "ornith-1.5-35b-a3b-mlx", "engine": e}))
        self.assertEqual(report.engine_str([GGUF, MLX], "MLX 4bit", "x-mlx@omlx"), "oMLX")

    def test_matching_snapshot_keeps_its_version(self):
        self.assertEqual(report.engine_str([GGUF, MLX], "MLX 4bit", "x-mlx"), "MLX 1.13.1")
        self.assertEqual(report.engine_str([GGUF, OMLX], "MLX 4bit", "x-mlx@omlx"), "oMLX 0.1.0")
        self.assertEqual(report.engine_str([GGUF, OMLX], "GGUF Q4_K_M", "x"), "llama.cpp 2.67.0")

    def test_load_time_record_is_trusted(self):
        e = report.engine_str([GGUF, OMLX], "MLX 4bit", "x-mlx", live=True)
        self.assertEqual(e, "oMLX 0.1.0")
        self.assertTrue(report.ran_on_omlx({"key": "x-mlx", "engine": e}))
        self.assertTrue(report.is_variant_row({"key": "x-mlx", "engine": e}))


class EnvShort(unittest.TestCase):
    def test_reads_engines_at_load_time(self):
        prefs = {"gguf": "llama.cpp-mac-arm64-apple-metal-advsimd@2.86.1", "safetensors": "mlx-llm-mac-arm64-apple-metal-advsimd@1.16.0"}
        with mock.patch.object(bench, "engine_prefs", return_value=prefs), mock.patch.dict(bench.ENV, {"engines": [OMLX]}, clear=False):
            env = bench.env_short()
        self.assertTrue(env["engines_live"])
        st = [e for e in env["engines"] if e["model_format"] == "safetensors"][0]
        self.assertEqual((st["name"], st["version"]), ("mlx-llm-mac-arm64-apple-metal-advsimd", "1.16.0"))

    def test_falls_back_to_start_list(self):
        with mock.patch.object(bench, "engine_prefs", return_value={}), mock.patch.dict(bench.ENV, {"engines": [OMLX]}, clear=False):
            env = bench.env_short()
        self.assertFalse(env["engines_live"])
        self.assertEqual(env["engines"], [OMLX])


class SwitchBack(unittest.TestCase):
    def test_switches_back_to_newest_build_of_the_saved_engine(self):
        saved = os.path.join(tempfile.mkdtemp(), "saved.json")
        with open(saved, "w") as fh:
            json.dump({"spec": "mlx-llm-mac-arm64-apple-metal-advsimd@1.13.1"}, fh)
        calls = []
        prefs = iter([{"safetensors": "omlx-mac-arm64-apple-metal-advsimd@0.8.0"},
                      {"safetensors": "mlx-llm-mac-arm64-apple-metal-advsimd@1.16.0"}])
        with mock.patch.object(bench, "ENGINE_SAVED", saved), \
                mock.patch.object(bench, "engine_prefs", side_effect=lambda: next(prefs)), \
                mock.patch.object(bench, "newest_engine", side_effect=lambda p: f"{p}@1.16.0"), \
                mock.patch.object(bench.L, "unload_all"), mock.patch.object(bench.time, "sleep"), \
                mock.patch.object(bench.L, "lms", side_effect=lambda *a, **k: calls.append(a) or (0, "")), \
                mock.patch.object(bench, "log"), mock.patch.dict(bench.CFG, {}, clear=True):
            self.assertTrue(bench.ensure_mlx_engine(False))
        self.assertEqual(calls, [("runtime", "select", "mlx-llm-mac-arm64-apple-metal-advsimd@1.16.0")])


if __name__ == "__main__":
    unittest.main()
