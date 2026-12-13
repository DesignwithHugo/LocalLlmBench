"""Repository rules that used to live in prose, as checks. Run: python3 -m unittest discover -s tests"""
import ast, glob, os, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sorted(glob.glob(os.path.join(ROOT, "*.py")))
LOCAL = {os.path.basename(p)[:-3] for p in PY}

# The only functions allowed to delete or truncate files, and why. A new deleter must be added here on purpose.
DELETERS = {
    ("bench.py", "check_pause"): "removes the bench's own RESTART and STOP control files in data/",
    ("bench.py", "clear_omlx_cache"): "empties LM Studio's oMLX prompt cache, never model files",
    ("bench.py", "delete_when_done"): "the only model deleter: entries the user listed in data/delete_when_done.json",
    ("bench.py", "main"): "removes the previous smoke-test results file",
    ("bench.py", "write_json"): "removes its own temporary copy when a state-file write fails",
    ("bench.py", "backup_results"): "removes its own results backups in data/backup/ beyond the newest seven",
}
DELETE_CALLS = {"os.remove", "os.unlink", "os.rmdir", "os.removedirs", "shutil.rmtree", "shutil.move"}


def _tree(p):
    return ast.parse(open(p, encoding="utf-8").read(), p)


def _calls_by_function(tree):
    """(innermost function name or '<module>', Call node) for every call."""
    out = []

    def walk(node, fn):
        for ch in ast.iter_child_nodes(node):
            name = ch.name if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef)) else fn
            if isinstance(ch, ast.Call):
                out.append((name, ch))
            walk(ch, name)
    walk(tree, "<module>")
    return out


class Lint(unittest.TestCase):
    def test_standard_library_only(self):
        allowed = set(sys.stdlib_module_names) | LOCAL
        bad = []
        for p in PY:
            for n in ast.walk(_tree(p)):
                names = [a.name for a in n.names] if isinstance(n, ast.Import) else \
                    [n.module] if isinstance(n, ast.ImportFrom) and n.level == 0 and n.module else []
                bad += [f"{os.path.basename(p)}:{n.lineno} {m}" for m in names if m.split(".")[0] not in allowed]
        self.assertEqual(bad, [], "third-party imports (the harness is standard library only)")

    def test_deletes_only_in_allowed_functions(self):
        bad = []
        for p in PY:
            for fn, c in _calls_by_function(_tree(p)):
                f = ast.unparse(c.func)
                if f in DELETE_CALLS or f.endswith(".unlink") or f.endswith(".truncate"):
                    if (os.path.basename(p), fn) not in DELETERS:
                        bad.append(f"{os.path.basename(p)}:{c.lineno} {fn}() calls {f}")
        self.assertEqual(bad, [], "file deletion outside the allowlist in tests/test_lint.py")

    def test_model_code_runs_without_our_environment(self):
        """Model-written code must not see API keys or tokens: every subprocess that runs Python passes env=."""
        bad = []
        for p in PY:
            for fn, c in _calls_by_function(_tree(p)):
                if ast.unparse(c.func).startswith("subprocess.") and "sys.executable" in ast.unparse(c):
                    if "env" not in {k.arg for k in c.keywords}:
                        bad.append(f"{os.path.basename(p)}:{c.lineno} {fn}()")
        self.assertEqual(bad, [])

    def test_never_escalates(self):
        """No sudo, no password prompts, never raises the GPU memory limit."""
        bad = []
        for p in PY:
            for n in ast.walk(_tree(p)):
                if isinstance(n, ast.Constant) and isinstance(n.value, str):
                    v = n.value.lower()
                    if any(x in v for x in ("sudo ", "with administrator privileges", "sysctl -w", "wired_limit_mb=")):
                        bad.append(f"{os.path.basename(p)}:{n.lineno} {n.value[:60]!r}")
        self.assertEqual(bad, [])

    def test_no_em_dashes_in_docs(self):
        docs = glob.glob(os.path.join(ROOT, "*.md")) + glob.glob(os.path.join(ROOT, "assets", "summaries", "*"))
        docs += glob.glob(os.path.join(ROOT, "results", "*", "README.md"))
        bad = [os.path.relpath(p, ROOT) for p in docs if "—" in open(p, encoding="utf-8").read()]
        self.assertEqual(bad, [])

    def test_report_never_hardcodes_task_counts(self):
        """report.py text must compute suite sizes (Q_N, Q_VIS, len(...)); hardcoded counts went stale when tasks were added."""
        import re
        bad = []
        for n in ast.walk(_tree(os.path.join(ROOT, "report.py"))):
            if isinstance(n, ast.Constant) and isinstance(n.value, str):
                if re.search(r"\b\d+ (?:small |short )?tasks\b|\(\d+ text, \d+ vision\)|\b\d+ synthetic documents|about \d+k tokens in all", n.value):
                    bad.append(f"report.py:{n.lineno} {n.value[:70]!r}")
        self.assertEqual(bad, [])

    def test_private_files_ignored(self):
        ign = open(os.path.join(ROOT, ".gitignore"), encoding="utf-8").read().split()
        for must in ("data/", "report/", "config.json", "lmstudio_token.txt", "anthropic_key.txt"):
            self.assertIn(must, ign)


if __name__ == "__main__":
    unittest.main()
