"""Planted cases for report.fix_memory's in-use GPU figure (board review rounds 7 to 9): one figure per file, from the newest
engine build with enough speed runs (by the engine each run ran on), without the November ~9 GB step, at the longest prompt
for MLX."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import report  # noqa: E402

EST = "Estimated Total Memory: 7.45 GiB"  # 8.0 GB


def row(key, gpu, runs, engine="llama.cpp 2.86.1", **kw):
    """runs: [(test, GB)] or a list of GB (short prompts)."""
    runs = [(r + (engine,) if len(r) == 2 else r) if isinstance(r, tuple) else ("short", r, engine) for r in runs]
    a = {"key": key, "name": key, "ctx_std": 65536, "format": "GGUF", "size_gb": 5.5, "estimate": EST,
         "mem_gpu_gb": gpu, "gpu_inuse": [r[1] for r in runs], "gpu_inuse_runs": runs, "engine": engine}
    a.update(kw)
    return a


class InUseMemory(unittest.TestCase):
    def fix(self, *rows):
        M = {a["key"]: a for a in rows}
        report.fix_memory(M)
        return M

    def test_failed_reading_keeps_the_files_runs(self):
        # the re-run's after-load reading failed (0.21 GB); the file's runs still give both rows their figure
        M = self.fix(row("m", 8.0, [8.7] * 6), row("m@rt-20261212", 0.21, [8.7] * 6))
        for k in ("m", "m@rt-20261212"):
            self.assertEqual(M[k]["mem_gb"], 8.7, k)
            self.assertEqual(M[k]["mem_src"], "measured in use (GPU)", k)

    def test_failed_reading_does_not_hide_runs_above_the_estimate(self):
        # round 9: nanbeige4.2-3b listed at its 7.2 GB estimate while all 12 runs held 15.6 to 15.8 GB
        M = self.fix(row("m", 0.1, [15.6] * 6 + [15.8] * 6))
        self.assertEqual(M["m"]["mem_gb"], 15.7)

    def test_newest_engine_with_enough_runs(self):
        M = self.fix(row("m", 8.0, [8.7] * 12, engine="llama.cpp 2.61.0"), row("m@rt-1", 8.0, [11.0] * 6))
        self.assertEqual(M["m"]["mem_gb"], 11.0)
        self.assertEqual(M["m"]["inuse_engine"], "2.86.1")
        self.assertEqual(M["m"]["inuse_older"], 12)

    def test_newest_engine_with_too_few_runs_falls_back(self):
        M = self.fix(row("m", 8.0, [8.7] * 12, engine="llama.cpp 2.61.0"), row("m@rt-1", 8.0, [11.0] * 3))
        self.assertEqual(M["m"]["mem_gb"], 8.7)
        self.assertEqual(M["m"]["inuse_engine"], "2.61.0")

    def test_versions_compare_as_numbers(self):
        M = self.fix(row("m", 8.0, [8.7] * 6, engine="llama.cpp 2.9.0"), row("m@rt-1", 8.0, [11.0] * 6, engine="llama.cpp 2.10.0"))
        self.assertEqual(M["m"]["mem_gb"], 11.0)

    def test_mlx_cache_that_grows_uses_the_long_prompt(self):
        # round 9: ternary-bonsai-2-9b MLX held 7.1, 10.4, 17.0 and 24.8 GB from a short prompt to 60k
        runs = [7.1] * 6 + [("d8k", 10.4), ("d32k", 17.0), ("d60k", 24.8)]
        M = self.fix(row("m", 7.0, runs, engine="MLX 1.13.1", format="MLX 4bit"))
        self.assertEqual(M["m"]["mem_gb"], 24.8)
        self.assertEqual(M["m"]["inuse_depth"], "d60k")

    def test_mlx_step_at_one_prompt_length_is_left_out(self):
        runs = [7.1] * 5 + [16.1] + [("d60k", 9.0)]
        M = self.fix(row("m", 7.0, runs, engine="MLX 1.13.1", format="MLX 4bit"))
        self.assertEqual(M["m"]["mem_gb"], 9.0)
        self.assertEqual(M["m"]["inuse_step"], 1)

    def test_november_step_is_left_out_for_llama_cpp(self):
        # round 9: devstral short runs 29.2, 29.1, 29.2, 37.3, 37.4, 37.5, 37.5, 37.4, 29.1, 38.1 GB in run order, same speed;
        # ornith-1.5-9b: short runs 13.8, its single 32k and 60k runs 22.8 and 22.1 (the cache is allocated at load)
        M = self.fix(row("m", 13.1, [13.8] * 6 + [("d32k", 22.8), ("d60k", 22.05)], engine="llama.cpp 2.76.0"))
        self.assertEqual(M["m"]["mem_gb"], 13.8)
        self.assertEqual(M["m"]["inuse_step"], 2)

    def test_step_sentence_reports_the_measured_size(self):
        # round 10: the README said "about 9 GB" while the left-out runs sat 8.3 GB over their file's kept runs
        self.fix(row("m", 13.1, [("short", 13.8, "llama.cpp 2.76.0", "2026-11-16T10:00:00")] * 6
                     + [("d32k", 22.1, "llama.cpp 2.76.0", "2026-11-16T10:05:00")] * 2, engine="llama.cpp 2.76.0"))
        self.assertAlmostEqual(report.STEP_SEEN["gb"], 8.3)
        txt = report.step_sentence()
        self.assertIn("about 8.3 GB more", txt)
        self.assertIn("on Nov 16, with llama.cpp 2.76, the GPU", txt)

    def test_step_window_counts_llama_cpp_runs_only(self):
        # round 11: one MLX d8k run on Oct 20 stretched the window the sentence gives the llama.cpp builds
        self.fix(row("g", 13.1, [("short", 13.8, "llama.cpp 2.76.0", "2026-11-16T10:00:00")] * 6
                     + [("d32k", 22.1, "llama.cpp 2.76.0", "2026-11-16T10:05:00")], engine="llama.cpp 2.76.0"),
                 row("x", 7.0, [("d8k", 7.0, "MLX 1.13.1", "2026-10-20T10:00:00")] * 5 + [("d8k", 17.9, "MLX 1.13.1", "2026-10-20T10:09:00")],
                     engine="MLX 1.13.1", format="MLX 4bit"))
        txt = report.step_sentence()
        self.assertIn("on Nov 16, with llama.cpp 2.76", txt)
        self.assertNotIn("Oct 20", txt)
        self.assertIn("1 llama.cpp run,", txt)
        self.assertIn("1 MLX run more than", txt)

    def test_slow_runs_are_not_the_step(self):
        # Dec 21: ornith-1.5-35b-a3b held 7.3 GB more at half its speed; the README dated the November step up to that day
        E = "llama.cpp 2.76.0"
        self.fix(row("m", 13.1, [("short", 13.8, E, "2026-11-16T10:00:00", 60.0)] * 6
                     + [("short", 22.1, E, "2026-11-16T10:05:00", 59.0)] + [("short", 21.1, E, "2026-12-21T04:19:00", 27.0)] * 2, engine=E))
        txt = report.step_sentence()
        self.assertIn("on Nov 16, with llama.cpp 2.76, the GPU", txt)
        self.assertIn("1 llama.cpp run, sized", txt)
        self.assertIn("2 llama.cpp runs on Dec 21 held that much more", txt)

    def test_recall_run_that_never_answered_has_no_score(self):
        r = {"needle": 0.0, "finish": "length", "completion_tokens": 512, "reasoning_tokens": 509}
        self.assertIsNone(report.needle_of(r))
        self.assertEqual(report.needle_of(dict(r, reasoning_tokens=200)), 0.0)  # it answered, without the fact
        self.assertEqual(report.needle_of(dict(r, finish="stop")), 0.0)
        self.assertEqual(report.needle_of(dict(r, needle=1.0)), 1.0)

    def test_tier_cell_names_slips(self):
        self.assertEqual(report.cell_slips({"field_slips": 3, "field_runs": 30}), ", 3 serious slips in 30 runs")
        self.assertEqual(report.cell_slips({"field_slips": 1, "field_runs": 30}), ", 1 serious slip in 30 runs")
        self.assertEqual(report.cell_slips({"field_slips": 0, "field_runs": 30}), "")

    def test_mtp_off_rows_kept_apart(self):
        # round 10: MTP-on runs (29.3 GB) and @nomtp runs (25.5 GB) in one group let a 0.02 GB difference pick the figure
        M = self.fix(row("m", 29.0, [29.3] * 6), row("m@nomtp", 25.0, [25.5] * 6))
        self.assertEqual(M["m"]["mem_gb"], 29.3)
        self.assertEqual(M["m@nomtp"]["mem_gb"], 25.5)

    def test_run_credited_to_the_engine_it_ran_on(self):
        # a later session with no load record of its own: its runs carry their own engine, not the row's first load
        runs = [8.7] * 6 + [("short", 11.0, "llama.cpp 2.86.1")] * 6
        M = self.fix(row("m", 8.0, runs, engine="llama.cpp 2.63.0"))
        self.assertEqual(M["m"]["mem_gb"], 11.0)
        self.assertEqual(M["m"]["inuse_engine"], "2.86.1")

    def test_few_kept_runs_are_a_floor(self):
        # round 13 and 14: kat-coder's one clean run (24.76) and devstral's four (29.2) sat above the listing; fewer than
        # INUSE_MIN_RUNS kept runs still count as a source, and fix_memory takes the largest
        M = self.fix(row("m", 7.0, [("d60k", 8.7)] + [16.0] * 11))
        self.assertEqual(M["m"]["mem_gb"], 8.7)
        self.assertEqual(M["m"]["inuse_n"], 1)

    def test_few_runs_below_the_estimate_keep_it(self):
        M = self.fix(row("m", 7.0, [7.5] * (report.INUSE_MIN_RUNS - 1)))
        self.assertEqual(M["m"]["mem_gb"], 8.0)
        self.assertEqual(M["m"]["mem_src"], "estimate")

    def test_settings_rows_do_not_feed_the_file(self):
        M = self.fix(row("m", 7.0, []), row("m@s-draft2", 7.0, [12.0] * 6))
        self.assertEqual(M["m"]["mem_gb"], 8.0)

    def test_engines_kept_apart(self):
        # oMLX runs of a file don't move the LM Studio row of the same file
        M = self.fix(row("m", 7.0, []), row("m@omlx", 7.0, [9.5] * 6))
        self.assertEqual(M["m"]["mem_gb"], 8.0)
        self.assertEqual(M["m@omlx"]["mem_gb"], 9.5)



def runs_rows(extra_loads):
    """A row loaded on 23 Nov (baseline 0.5 GB) whose six short runs come from a later session (25 Nov 04:50) with no load
    record of its own, plus other models' loads around them."""
    rows = [{"type": "meta", "model": "m", "test": "meta", "final": False, "ts": "2026-11-23T09:59:00",
             "meta": {"key": "m", "format": "gguf", "size_bytes": 5e9, "quant": "Q4_K_M"}},
            {"model": "m", "test": "load_std", "rep": 0, "ok": True, "final": True, "ctx": 65536, "gpu_base_gb": 0.5,
             "gpu_after_gb": 8, "gpu_model_gb": 7.5, "ts": "2026-11-23T10:00:00",
             "env": {"engines": [{"model_format": "gguf", "name": "llama.cpp-mac", "version": "2.81.0"}]}}]
    rows += [{"model": "m", "test": "short", "rep": i, "ok": True, "final": True, "ctx": 65536, "gpu_peak_gb": 9.0,
              "ts": f"2026-11-25T04:5{i}:00"} for i in range(6)]
    return rows + [{"model": k, "test": "load_std", "rep": 0, "ok": True, "final": True, "ctx": 65536, "gpu_base_gb": b, "ts": ts}
                   for k, b, ts in extra_loads]


class RunBaseline(unittest.TestCase):
    """Round 11 and 12: each run subtracts the idle GPU baseline read at the load nearest in time, of any model."""

    def test_nearest_idle_load_wins(self):
        rows = runs_rows([("x", 0.20, "2026-11-24T22:28:00"), ("x@mtp", 0.06, "2026-11-25T04:57:00"),
                          ("y", 8.5, "2026-11-25T04:56:30")])  # y started with another model on the GPU: skipped
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "results.jsonl")
            with open(path, "w") as fh:
                fh.write("\n".join(json.dumps(r) for r in rows) + "\n")
            old = report.RESULTS
            report.RESULTS = path
            try:
                loaded = report.load()  # drops the @mtp row, keeps its baseline
                self.assertFalse(any(r["model"].endswith("@mtp") for r in loaded))
                _, M = report.aggregate(loaded)
            finally:
                report.RESULTS = old
        self.assertEqual(M["m"]["gpu_inuse"], [8.94] * 6)

    def test_without_other_loads_the_rows_own_baseline(self):
        _, M = report.aggregate(runs_rows([]))
        self.assertEqual(M["m"]["gpu_inuse"], [8.5] * 6)


if __name__ == "__main__":
    unittest.main()
