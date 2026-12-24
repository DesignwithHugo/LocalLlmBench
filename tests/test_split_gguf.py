"""A split GGUF is not tested until every part is on disk."""
import os, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import bench

REPO = "unsloth/Qwen4-35B-A3B-GGUF"
P1, P2 = "Qwen4-35B-A3B-Q8_0-00001-of-00002.gguf", "Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf"


class SplitGguf(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root, self.log = tmp.name, []
        p = mock.patch.multiple(bench, MODELS_ROOT=tmp.name, log=self.log.append, _SPLIT_LOGGED=set())
        p.start()
        self.addCleanup(p.stop)

    def put(self, *rels):
        for rel in rels:
            f = os.path.join(self.root, rel)
            os.makedirs(os.path.dirname(f), exist_ok=True)
            open(f, "wb").close()

    def m(self, name, **kw):
        return dict({"key": "qwen4@q8_0", "path": f"{REPO}/{name}", "arch": "qwen4", "format": "gguf"}, **kw)

    def test_waits_until_the_last_part_lands(self):
        self.put(f"{REPO}/{P2}", f"{REPO}/{P1}.part")
        m = self.m(P2)
        self.assertEqual(bench.missing_parts(m), [P1])
        self.assertEqual(bench.split_waits([m]) + bench.split_waits([m]), [m, m])
        self.assertEqual(self.log, [f"qwen4@q8_0 waits: missing {P1}"])  # said once
        self.put(f"{REPO}/{P1}")
        self.assertEqual(bench.split_waits([m]), [])

    def test_a_quant_row_waits_for_its_own_files_only(self):
        self.put(f"{REPO}/{P2}", f"{REPO}/Qwen4-35B-A3B-Q4_K_S.gguf")
        whole = self.m("Qwen4-35B-A3B-Q4_K_S.gguf", key="qwen4")
        half = self.m("Qwen4-35B-A3B-Q4_K_S.gguf", files=[f"{REPO}/{P2}"], quant_row=True)
        self.assertEqual(bench.split_waits([whole, half]), [half])

    def test_listed_path_names_the_absent_part(self):
        self.put(f"{REPO}/{P2}")
        self.assertEqual(bench.missing_parts(self.m(P1)), [P1])

    def test_repo_behind_a_link_looks_only_beside_the_file(self):
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        os.makedirs(os.path.join(other.name, "repo"))
        os.makedirs(os.path.join(self.root, "unsloth"))
        os.symlink(os.path.join(other.name, "repo"), os.path.join(self.root, REPO))
        self.put(f"{REPO}/{P1}")
        open(os.path.join(other.name, P2), "wb").close()  # same name, outside the model's folder
        self.assertEqual(bench.missing_parts(self.m(P1)), [P2])
        self.put(f"{REPO}/{P2}")
        self.assertEqual(bench.missing_parts(self.m(P1)), [])

    def test_part_in_a_subfolder_counts(self):
        self.put(f"{REPO}/{P1}", f"{REPO}/ngram/{P2}")
        self.assertEqual(bench.missing_parts(self.m(P1)), [])

    def test_single_files_and_unknown_paths_run(self):
        self.put(f"{REPO}/one.gguf")
        ms = [self.m("one.gguf"), self.m("gone.gguf", key="b"), {"key": "c", "path": "", "arch": ""}]
        self.assertEqual(bench.split_waits(ms), [])


if __name__ == "__main__":
    unittest.main()
