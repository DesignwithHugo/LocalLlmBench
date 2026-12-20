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

    def test_waits_until_backed_up(self):
        self.run_entries([{"after": ["m1"], "paths": ["pub/m1"]}])
        self.assertTrue(os.path.exists(os.path.join(self.models, "pub", "m1", "w.gguf")))

    def test_deletes_a_listed_finished_model(self):
        self.run_entries([{"after": ["m1"], "paths": ["pub/m1"], "backed_up": True}])
        self.assertFalse(os.path.exists(os.path.join(self.models, "pub", "m1")))


class DeleteGuard(DeleteWhenDone):
    """An approved entry still waits when its paths hold files of a model it doesn't name, or of a pick (Dec 13 2026: a
    folder taken for a duplicate held the file behind a pick's key)."""
    def setUp(self):
        super().setUp()
        os.makedirs(os.path.join(self.models, "pub", "shared"))
        for f in ("a.gguf", "b.gguf"):
            with open(os.path.join(self.models, "pub", "shared", f), "w") as fh:
                fh.write("x")
        self.m1 = {"key": "m1", "type": "llm", "path": "pub/shared/a.gguf"}
        self.m2 = {"key": "m2", "type": "llm", "path": "pub/shared/b.gguf"}

    def run_guarded(self, entry, listed, cfg=None):
        entry = dict({"backed_up": True}, **entry)  # these tests are about the other guards
        with open(os.path.join(self.data, "delete_when_done.json"), "w") as f:
            json.dump([entry], f)
        with mock.patch.object(B, "pending", lambda m, d: False), mock.patch.dict(B.CFG, cfg or {}):
            B.delete_when_done(listed, {}, listed)
        return os.path.exists(os.path.join(self.models, "pub", "shared", "a.gguf"))

    def reasons(self, entry, listed, cfg=None, runnable=None):
        with mock.patch.object(B, "pending", lambda m, d: True), mock.patch.dict(B.CFG, cfg or {}):
            return " ".join(B.delete_blockers(entry, listed, {}, runnable))

    def test_holds_when_the_folder_has_another_models_file(self):
        self.assertTrue(self.run_guarded({"after": ["m1"], "paths": ["pub/shared"]}, [self.m1, self.m2]))
        self.assertIn("m2, which the entry does not name", self.reasons({"after": ["m1"], "paths": ["pub/shared"]}, [self.m1, self.m2]))

    def test_reasons_name_the_rule(self):
        e = {"after": ["m1"], "paths": ["pub/shared/a.gguf"]}
        self.assertIn("tests to run", self.reasons(e, [self.m1]))
        with mock.patch.object(B, "pending", lambda m, d: False), mock.patch.dict(B.CFG, {"final_models": ["m1"]}):
            self.assertIn("pick_ok", " ".join(B.delete_blockers(e, [self.m1], {})))

    def test_a_model_that_never_runs_is_not_waited_for(self):
        # excluded or --only-filtered models are seen by the guard but can't hold a delete forever with "tests left"
        self.assertEqual(self.reasons({"after": ["m1"], "paths": ["pub/shared/a.gguf"], "backed_up": True}, [self.m1], runnable=set()), "")

    def test_a_held_row_with_tests_left_holds_the_delete(self):
        # an @rt row waiting for an LM Studio restart is listed and runnable, though not in this pass's models
        rt = dict(self.m1, key="m1@rt-20261213")
        with open(os.path.join(self.data, "delete_when_done.json"), "w") as f:
            json.dump([{"after": ["m1"], "paths": ["pub/shared/a.gguf"]}], f)
        with mock.patch.object(B, "pending", lambda m, d: m["key"] == "m1@rt-20261213"):
            B.delete_when_done([self.m1], {}, [self.m1, rt], {"m1", "m1@rt-20261213"})
        self.assertTrue(os.path.exists(os.path.join(self.models, "pub", "shared", "a.gguf")))

    def test_one_quant_of_a_multi_quant_model_can_go(self):
        # every quant row inherits the group's listed path (the first quant); its own files decide
        q4 = dict(self.m1, key="pub/x", files=["pub/shared/a.gguf"])
        q8 = dict(self.m1, key="pub/x@q8_0", files=["pub/shared/b.gguf"], quant_row=True)
        self.assertEqual(self.reasons({"after": ["pub/x"], "paths": ["pub/shared/a.gguf"], "backed_up": True}, [q4, q8], runnable=set()), "")
        self.assertIn("pub/x@q8_0", self.reasons({"after": ["pub/x"], "paths": ["pub/shared"]}, [q4, q8], runnable=set()))

    def test_quant_files_are_found_in_the_groups_own_folder_first(self):
        for rel in ("a-pub/qwen3-30b-other/Qwen3-30B-Q8_0.gguf", "z-pub/qwen3-30b/Qwen3-30B-Q8_0.gguf", "z-pub/qwen3-30b/Qwen3-30B-Q4_K_M.gguf"):
            os.makedirs(os.path.dirname(os.path.join(self.models, rel)), exist_ok=True)
            with open(os.path.join(self.models, rel), "w") as fh:
                fh.write("q")
        m = {"key": "qwen3-30b", "display": "Qwen3 30B", "path": "z-pub/qwen3-30b/Qwen3-30B-Q4_K_M.gguf"}
        self.assertEqual(B.variant_files(m, "Q8_0")[1], ["z-pub/qwen3-30b/Qwen3-30B-Q8_0.gguf"])

    def test_the_row_keeping_the_group_key_also_claims_its_listed_path(self):
        plain = dict(self.m1, key="pub/x", files=["pub/shared/b.gguf"])  # files found by a loose match
        self.assertIn("pub/x", self.reasons({"after": ["other"], "paths": ["pub/shared/a.gguf"]}, [plain], runnable=set()))

    def test_finder_files_do_not_change_the_file_id(self):
        d = os.path.join(self.models, "pub", "mlx")
        os.makedirs(d)
        with open(os.path.join(d, "model.safetensors"), "w") as fh:
            fh.write("w" * 5)
        m = {"key": "mlx", "type": "llm", "path": "pub/mlx"}
        before = B.file_id(m)
        with open(os.path.join(d, ".DS_Store"), "w") as fh:
            fh.write("finder")
        self.assertEqual(B.file_id(m), before)

    def test_deletes_the_named_models_own_file(self):
        self.assertFalse(self.run_guarded({"after": ["m1"], "paths": ["pub/shared/a.gguf"]}, [self.m1, self.m2]))

    def test_settings_rows_of_the_named_model_count_as_named(self):
        sweep = dict(self.m1, key="m1@s-mtp")
        self.assertFalse(self.run_guarded({"after": ["m1"], "paths": ["pub/shared/a.gguf"]}, [self.m1, sweep]))

    def test_holds_a_pick_without_pick_ok(self):
        self.assertTrue(self.run_guarded({"after": ["m1"], "paths": ["pub/shared/a.gguf"]}, [self.m1], {"final_models": ["m1"]}))
        self.assertFalse(self.run_guarded({"after": ["m1"], "paths": ["pub/shared/a.gguf"], "pick_ok": True}, [self.m1],
                                          {"final_models": ["m1"]}))

    def test_holds_a_judge_by_fragment(self):
        self.assertTrue(self.run_guarded({"after": ["m1"], "paths": ["pub/shared/a.gguf"]}, [self.m1], {"judges": ["m1"]}))

    def test_now_entry_holds_when_a_listed_model_lives_there(self):
        self.assertTrue(self.run_guarded({"now": True, "paths": ["pub/shared"]}, [self.m1]))

    def test_sharded_gguf_counts_every_shard(self):
        d = os.path.join(self.models, "pub", "big")
        os.makedirs(d)
        for i in (1, 2):
            with open(os.path.join(d, f"big-0000{i}-of-00002.gguf"), "w") as fh:
                fh.write("xx")
        m = {"key": "big", "type": "llm", "path": "pub/big/big-00001-of-00002.gguf"}
        self.assertEqual(len(B.model_files(m)), 2)
        self.assertTrue(B.file_id(m).startswith("4:"))


class StateFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_failed_write_keeps_the_old_file(self):
        p = os.path.join(self.tmp.name, "q.json")
        B.write_json(p, [{"model": "a"}])
        with self.assertRaises(TypeError):
            B.write_json(p, [{"model": object()}])  # fails mid-write, like a full disk
        with open(p) as f:
            self.assertEqual(json.load(f), [{"model": "a"}])
        self.assertEqual(os.listdir(self.tmp.name), ["q.json"])

    def test_record_after_a_cut_line_stays_readable(self):
        p = os.path.join(self.tmp.name, "results.jsonl")
        with open(p, "w") as f:
            f.write('{"model": "a", "test": "short"}\n{"model": "b", "te')  # a write cut short
        with mock.patch.object(B, "RESULTS", p), mock.patch.object(B, "invalidations", lambda: []):
            B.record({"model": "c", "test": "short"})
            self.assertEqual([r["model"] for r in B.load_results()], ["a", "c"])


class RuntimeSignature(unittest.TestCase):
    def env(self, mlx):
        return {"macos": "27.2.1", "lmstudio_app": "0.4.31", "engines": [
            {"model_format": "gguf", "name": "llama.cpp-mac-arm64-apple-metal-advsimd", "version": "2.86.0"},
            {"model_format": "safetensors", "name": mlx[0], "version": mlx[1]}]}

    def test_bench_switching_to_omlx_is_not_an_update(self):
        a = B.runtime_sig(self.env(("omlx-mac-arm64-apple-metal-advsimd", "0.1.0")))
        b = B.runtime_sig(self.env(("mlx-llm-mac-arm64-apple-metal-advsimd", "1.15.2")))
        self.assertEqual(B.changed_families(a, a), set())
        self.assertEqual(B.changed_families(a, b), set())

    def test_a_real_engine_update_still_counts(self):
        a = B.runtime_sig(self.env(("mlx-llm-mac-arm64-apple-metal-advsimd", "1.15.1")))
        b = B.runtime_sig(self.env(("mlx-llm-mac-arm64-apple-metal-advsimd", "1.15.2")))
        self.assertEqual(B.changed_families(a, b), {"mlx"})

    def test_stored_signature_with_omlx_is_not_an_update(self):
        old = B.runtime_sig(self.env(("mlx-llm-mac-arm64-apple-metal-advsimd", "1.15.2")))
        old["engines"]["omlx-mac-arm64-apple-metal-advsimd"] = "0.1.0"  # written before oMLX was left out
        new = B.runtime_sig(self.env(("mlx-llm-mac-arm64-apple-metal-advsimd", "1.15.2")))
        o, n = B.settle_sig(old, new)
        self.assertEqual(o, n)

    def test_a_start_on_omlx_keeps_the_last_mlx_version(self):
        old = B.runtime_sig(self.env(("mlx-llm-mac-arm64-apple-metal-advsimd", "1.15.1")))
        on_omlx = B.runtime_sig(self.env(("omlx-mac-arm64-apple-metal-advsimd", "0.1.0")))
        o, saved = B.settle_sig(old, on_omlx)
        self.assertEqual(o, saved)  # nothing changed, and the saved record still knows mlx-llm 1.15.1
        later = B.runtime_sig(self.env(("mlx-llm-mac-arm64-apple-metal-advsimd", "1.15.2")))
        self.assertEqual(B.changed_families(*B.settle_sig(saved, later)), {"mlx"})

    def test_odd_runtime_record_is_reseeded(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "last_env.json")
            with open(p, "w") as f:
                json.dump({"sig": {"engines": [], "macos": "27.2.1"}}, f)  # a dict, but not a real record
            env = self.env(("mlx-llm-mac-arm64-apple-metal-advsimd", "1.15.2"))
            with mock.patch.object(B, "LAST_ENV", p), mock.patch.object(B, "load_results", lambda: []), \
                    mock.patch.object(B, "log", lambda *a, **k: None):
                B.check_runtime_change(env)
            with open(p) as f:
                self.assertEqual(json.load(f)["sig"], B.runtime_sig(env))

    def test_base_key(self):
        for k in ("pub/x@s-mtp-on", "pub/x@rt-20261212", "pub/x@omlx", "pub/x@nomtp", "pub/x"):
            self.assertEqual(B.base_key(k), "pub/x")
        self.assertEqual(B.base_key("flint@q6_k"), "flint@q6_k")  # a quant is its own model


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
