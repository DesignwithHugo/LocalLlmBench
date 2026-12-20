"""Safety rules for anyone who installs the app: downloads only from Hugging Face or LM Studio ids, the LM Studio
token kept private, and every module the bench imports shipped inside the app and the published harness."""
import ast, os, re, stat, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import bench as B  # noqa: E402
import lsclient as L  # noqa: E402
import report as R  # noqa: E402


class DownloadSources(unittest.TestCase):
    def test_allowed(self):
        for m in ("qwen3-8b", "unsloth/Qwen4-35B-A3B-GGUF", "lmstudio-community/gemma-4-12b-it-MLX-8bit",
                  "https://huggingface.co/unsloth/Qwen4-GGUF", "https://huggingface.co/unsloth/Qwen4-GGUF/blob/main/x.gguf"):
            self.assertTrue(B.model_source_ok(m, "Q8_0"), m)

    def test_refused(self):
        for m in ("https://evil.example/x/y", "http://huggingface.co/a/b", "https://huggingface.co.evil.example/a/b",
                  "https://huggingface.co/a", "file:///etc/passwd", "../../x", "/Users/x/model", "a/b/c", "a b", "",
                  "a;rm -rf ~", "$(curl x)", "https://huggingface.co/../a/b"):
            self.assertFalse(B.model_source_ok(m), m)
        self.assertFalse(B.model_source_ok("a/b", "Q8_0; rm"))

    def test_refused_entry_is_never_sent(self):
        with tempfile.TemporaryDirectory() as d:
            import json
            with open(os.path.join(d, "download_queue.json"), "w") as f:
                json.dump([{"model": "https://evil.example/a/b"}], f)
            sent = []
            with mock.patch.object(B, "DATA", d), mock.patch.object(B, "log", lambda *a, **k: None), \
                    mock.patch.object(B, "active_downloads", lambda: []), \
                    mock.patch.object(B.L, "http", lambda *a, **k: sent.append(a) or (200, {"status": "downloading"})):
                B._process_download_queue()
                B._process_download_queue()
            done = json.load(open(os.path.join(d, "download_queue_done.json")))
        self.assertEqual(sent, [])
        self.assertEqual(len(done), 1)
        self.assertTrue(done[0]["rejected"])


class Token(unittest.TestCase):
    def test_token_file_is_made_private(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "lmstudio_token.txt")
            with open(p, "w") as f:
                f.write("tok\n")
            os.chmod(p, 0o644)
            with mock.patch.object(L, "TOKEN_FILE", p), mock.patch.dict(os.environ, {"LM_API_TOKEN": ""}):
                self.assertEqual(L.token(), "tok")
            self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600)


class ShippedCode(unittest.TestCase):
    """The app and the published harness must carry every local module the bench imports (a missing one would break
    the bench, or, for sandbox.py, the box around model-written code)."""
    def local_imports(self):
        mods = {f[:-3] for f in os.listdir(ROOT) if f.endswith(".py")}
        seen, todo = set(), ["bench.py"]
        while todo:
            f = todo.pop()
            if f in seen:
                continue
            seen.add(f)
            for n in ast.walk(ast.parse(open(os.path.join(ROOT, f)).read())):
                names = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module] if isinstance(n, ast.ImportFrom) and n.module else []
                todo += [x + ".py" for x in names if x in mods]
        return seen

    def test_harness_zip_has_every_module(self):
        self.assertEqual(self.local_imports() - set(R.HARNESS_FILES), set())

    def test_app_bundle_has_every_module(self):
        sh = open(os.path.join(ROOT, "app", "scripts", "bundle.sh")).read()
        listed = set(re.search(r"^for f in (.*); do$", sh, re.M).group(1).split())
        self.assertEqual(self.local_imports() - listed, set())
        self.assertEqual(set(R.HARNESS_FILES) - listed, set())

    def test_restart_and_sync_watch_the_sandbox(self):
        self.assertIn("sandbox.py", B.CODE_FILES)
        self.assertIn(os.path.join(B.HERE, "sandbox.py"), B.SRC)


if __name__ == "__main__":
    unittest.main()
