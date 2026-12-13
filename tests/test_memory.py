"""Planted cases for report.fix_memory's in-use GPU figure (board review rounds 7 and 8): the run cutoff is anchored on the
file's best after-load reading, so a row whose own reading failed keeps its good runs, and a run with another model on the
GPU is left out and counted."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import report  # noqa: E402

EST = "Estimated Total Memory: 7.45 GiB"  # 8.0 GB


def row(key, gpu, runs, **kw):
    a = {"key": key, "name": key, "ctx_std": 65536, "format": "GGUF", "size_gb": 5.5, "estimate": EST,
         "mem_gpu_gb": gpu, "gpu_inuse": runs}
    a.update(kw)
    return a


class InUseMemory(unittest.TestCase):
    def fix(self, *rows):
        M = {a["key"]: a for a in rows}
        report.fix_memory(M)
        return M

    def test_failed_reading_keeps_the_files_runs(self):
        # the re-run's after-load reading failed (0.21 GB); its runs still count against the file's 8.0 GB reading
        M = self.fix(row("m", 8.0, [8.7] * 6), row("m@rt-20261212", 0.21, [8.7] * 6))
        for k in ("m", "m@rt-20261212"):
            self.assertEqual(M[k]["mem_gb"], 8.7, k)
            self.assertEqual(M[k]["mem_src"], "measured in use (GPU, median of runs)", k)
            self.assertEqual(M[k]["inuse_dropped"], 0, k)

    def test_run_with_another_model_on_the_gpu_is_dropped(self):
        over = 8.0 + report.INUSE_SLACK_GB + 1
        M = self.fix(row("m", 8.0, [8.7] * 6 + [over] * 5))
        self.assertEqual(M["m"]["mem_gb"], 8.7)
        self.assertEqual(M["m"]["inuse_n"], 6)
        self.assertEqual(M["m"]["inuse_dropped"], 5)

    def test_too_few_runs_keep_the_estimate(self):
        M = self.fix(row("m", 7.0, [8.7] * (report.INUSE_MIN_RUNS - 1)))
        self.assertEqual(M["m"]["mem_gb"], 8.0)
        self.assertEqual(M["m"]["mem_src"], "estimate")

    def test_settings_rows_do_not_feed_the_file(self):
        M = self.fix(row("m", 7.0, [], ), row("m@s-draft2", 7.0, [12.0] * 6))
        self.assertEqual(M["m"]["mem_gb"], 8.0)

    def test_engines_kept_apart(self):
        # oMLX runs of a file don't move the LM Studio row of the same file
        M = self.fix(row("m", 7.0, []), row("m@omlx", 7.0, [9.5] * 6))
        self.assertEqual(M["m"]["mem_gb"], 8.0)
        self.assertEqual(M["m@omlx"]["mem_gb"], 9.5)

    def test_no_after_load_reading_anchors_on_the_estimate(self):
        # MLX-style: after-load GPU reading implausible (0.2), runs within slack of the 8.0 estimate count
        M = self.fix(row("m", 0.2, [9.0] * 6 + [30.0]))
        self.assertEqual(M["m"]["mem_gb"], 9.0)
        self.assertEqual(M["m"]["inuse_dropped"], 1)


if __name__ == "__main__":
    unittest.main()
