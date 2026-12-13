"""fetch_queue.json: only Hugging Face URLs and .gguf paths inside the models folder are fetched."""
import json, os, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import bench


class FetchQueue(unittest.TestCase):
    def run_queue(self, entries, files=None):
        home = tempfile.mkdtemp()
        models = os.path.join(home, ".lmstudio", "models")
        os.makedirs(models)
        for rel, n in (files or {}).items():
            p = os.path.join(models, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "wb").write(b"x" * n)
        data = tempfile.mkdtemp()
        json.dump(entries, open(os.path.join(data, "fetch_queue.json"), "w"))
        with mock.patch.dict(os.environ, {"HOME": home}), mock.patch.object(bench, "DATA", data), \
                mock.patch.object(bench, "log", lambda *a: None), mock.patch.object(bench.subprocess, "Popen") as po:
            bench.process_fetch_queue()
        done = json.load(open(os.path.join(data, "fetch_done.json"))) if os.path.exists(os.path.join(data, "fetch_done.json")) else []
        return done, po

    def test_rejects_other_hosts_and_escapes(self):
        done, po = self.run_queue([
            {"url": "https://example.com/x.gguf", "dest": "a/x.gguf", "size": 5},
            {"url": "https://huggingface.co/r/resolve/main/x.gguf", "dest": "../../etc/x.gguf", "size": 5},
            {"url": "https://huggingface.co/r/resolve/main/x.sh", "dest": "a/x.sh", "size": 5}])
        self.assertEqual([d.get("error") for d in done], ["rejected"] * 3)
        po.assert_not_called()

    def test_finished_file_is_recorded(self):
        done, po = self.run_queue([{"url": "https://huggingface.co/r/resolve/main/x.gguf", "dest": "a/x.gguf", "size": 5}],
                                  files={"a/x.gguf": 5})
        self.assertTrue(done and done[0]["ok"])
        po.assert_not_called()


if __name__ == "__main__":
    unittest.main()
