"""Pick checks (qa.py): each check fires on a made-up bad row and stays quiet on a clean one."""
import os, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import qa


def clean(**kw):
    m = {"quality": 80, "quality_hw": 2, "agent_score": 70, "agent_n": 5, "field_n": 10, "field_runs": 10,
         "field_slips": 1, "mem_gb": 22, "size_gb": 20, "engine": "llama.cpp", "runtime": "r2"}
    m.update(kw)
    return m


def checks(found):
    return {(x["check"], x["severity"]) for x in found}


class Audit(unittest.TestCase):
    def test_clean_pick_passes(self):
        self.assertEqual(qa.audit({"a": clean()}, [("Coding", "a")], runtime="r2"), [])

    def test_ungraded_pick(self):
        self.assertIn(("ungraded", "error"), checks(qa.audit({"a": clean(judge_ungraded=True)}, [("Coding", "a")])))

    def test_missing_row(self):
        self.assertIn(("missing", "error"), checks(qa.audit({}, [("Coding", "a")])))

    def test_memory_below_file_size(self):
        self.assertIn(("memory", "error"), checks(qa.audit({"a": clean(mem_gb=9)}, [("Coding", "a")])))

    def test_memory_above_ram(self):
        self.assertIn(("memory", "error"), checks(qa.audit({"a": clean(mem_gb=70, size_gb=60)}, [("Coding", "a")])))

    def test_omlx_engine(self):
        f = qa.audit({"a": clean()}, [("Coding", "a")], ran_on_omlx=lambda m: True)
        self.assertIn(("engine", "error"), checks(f))

    def test_file_replaced_mid_run(self):
        self.assertIn(("file", "warn"), checks(qa.audit({"a": clean(fids=["100:1", "120:2"])}, [("Coding", "a")])))
        self.assertEqual(qa.audit({"a": clean(fids=["100:1"])}, [("Coding", "a")], runtime="r2"), [])

    def test_variant_picked(self):
        f = qa.audit({"a@s-x": clean()}, [("Coding", "a@s-x")], is_variant=lambda m: True)
        self.assertIn(("variant", "error"), checks(f))

    def test_score_out_of_range(self):
        self.assertIn(("range", "error"), checks(qa.audit({"a": clean(quality=130)}, [("Coding", "a")])))

    def test_incomplete_real_cases(self):
        self.assertIn(("incomplete", "warn"), checks(qa.audit({"a": clean(field_n=4)}, [("Coding", "a")])))

    def test_rerun_drift(self):
        M = {"a": clean(), "a@rt-20261212": clean(quality=60)}
        self.assertIn(("rerun drift", "warn"), checks(qa.audit(M, [("Coding", "a")])))

    def test_rerun_within_noise_is_quiet(self):
        M = {"a": clean(), "a@rt-20261212": clean(quality=77)}
        self.assertEqual(qa.audit(M, [("Coding", "a")], runtime="r2"), [])

    def test_single_rerun_judged_by_scaled_noise(self):
        def noise(m1, m2, k):  # a single re-run is sqrt(10) times noisier than a 10-rep mean
            a = m1.get(k + "_hw") or 0
            return (a * a + (a * 10 ** 0.5) ** 2) ** 0.5
        M = {"a": clean(quality_hw=1.5), "a@rt-1": clean(quality=74)}
        self.assertEqual(qa.audit(M, [("Coding", "a")], runtime="r2", noise=noise), [])
        M["a@rt-2"] = clean(quality=60)
        self.assertIn(("rerun drift", "warn"), checks(qa.audit(M, [("Coding", "a")], noise=noise)))

    def test_only_latest_rerun_counts(self):
        M = {"a": clean(), "a@rt-1": clean(quality=60), "a@rt-2": clean(quality=60)}
        self.assertEqual(len([x for x in qa.audit(M, [("Coding", "a")]) if x["check"] == "rerun drift"]), 1)

    def test_old_runtime_info(self):
        self.assertIn(("runtime", "info"), checks(qa.audit({"a": clean()}, [("Coding", "a")], runtime="r3")))


class Agreement(unittest.TestCase):
    def test_disagreement_is_error(self):
        f = qa.agree({"Coding": "a"}, {"coding": "b"}, {"Coding": "coding"})
        self.assertEqual(checks(f), {("agreement", "error")})

    def test_agreement_is_quiet(self):
        self.assertEqual(qa.agree({"Coding": "a"}, {"coding": "a"}, {"Coding": "coding"}), [])

    def test_section_lists_errors_first(self):
        L = qa.section([{"model": "a", "pick": "Z", "check": "noise", "severity": "info", "detail": "d"},
                        {"model": "b", "pick": "A", "check": "memory", "severity": "error", "detail": "d"}])
        rows = [l for l in L if l.startswith("| error") or l.startswith("| info")]
        self.assertTrue(rows[0].startswith("| error"))


if __name__ == "__main__":
    unittest.main()
