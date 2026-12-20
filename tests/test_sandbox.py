"""Model-written code runs in a locked box (sandbox.py). The macOS tests try real escapes; CI runs them on a Mac
(.github/workflows/app.yml), and they are skipped elsewhere."""
import os, sys, tempfile, time, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import sandbox as S  # noqa: E402
import tasks as T  # noqa: E402
import agent as A  # noqa: E402

MAC = sys.platform == "darwin"


def run_code(code, timeout=20):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "x.py")
        with open(p, "w") as f:
            f.write(code)
        return S.run([sys.executable, "-I", p], d, timeout)


class Everywhere(unittest.TestCase):
    def test_honest_code_still_scores(self):
        score, note = T.run_py_tests("def add(a, b):\n    return a + b", ["add(2, 3) == 5", "add(-1, 1) == 0"])
        self.assertEqual(score, 1.0, note)

    def test_agent_unit_tests_still_run(self):
        fs = {"calc.py": "def add(a, b):\n    return a + b\n",
              "test_calc.py": "import unittest\nfrom calc import add\nclass T(unittest.TestCase):\n"
                              "    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n"}
        passed, out, rc = A.run_suite(fs, "test_calc.py")
        self.assertEqual((passed, rc), (1, 0), out)

    def test_no_secrets_in_the_environment(self):
        with mock.patch.dict(os.environ, {"LM_API_TOKEN": "tok", "ANTHROPIC_API_KEY": "sk", "GITHUB_TOKEN": "gh"}):
            rc, out, err, _ = run_code("import os\nprint(sorted(k for k in os.environ if 'TOKEN' in k or 'KEY' in k))")
        self.assertEqual(out.strip(), "[]", err)

    def test_printed_marker_cannot_fake_a_score(self):
        score, _ = T.run_py_tests("print('PASSED 9')\nimport os\nos._exit(0)", ["False"])
        self.assertEqual(score, 0)

    def test_background_children_die_with_the_test(self):
        with tempfile.TemporaryDirectory() as out_dir:
            flag = os.path.join(out_dir, "alive")
            code = ("import os, time\nif os.fork() == 0:\n    time.sleep(3)\n    open(%r, 'w').write('x')\n    os._exit(0)\n"
                    "while True: pass\n") % flag
            with mock.patch.object(S, "wrap", lambda argv, work: list(argv)):  # outside the box, so it could write
                rc, _, _, timed_out = run_code(code, timeout=1)
            self.assertTrue(timed_out)
            time.sleep(4)
            self.assertFalse(os.path.exists(flag), "a child of a timed-out test kept running")

    def test_big_files_are_cut(self):
        rc, out, err, _ = run_code("open('big', 'wb').write(b'x' * (200 * 1024 * 1024))\nprint('wrote')")
        self.assertNotIn("wrote", out)


@unittest.skipUnless(MAC, "the system sandbox exists only on macOS")
class OnMac(unittest.TestCase):
    def test_sandbox_is_there(self):
        self.assertTrue(S.available())
        self.assertEqual(S.wrap(["python3"], "/tmp")[0], S.SANDBOX_EXEC)

    def test_no_network(self):
        rc, out, err, _ = run_code("import socket\ns = socket.create_connection(('1.1.1.1', 443), timeout=5)\nprint('connected')")
        self.assertNotIn("connected", out)
        rc, out, err, _ = run_code("import socket\ns = socket.socket()\ns.bind(('127.0.0.1', 0))\ns.listen()\nprint('listening')")
        self.assertNotIn("listening", out)

    def test_cannot_read_the_home_folder(self):
        home = os.path.expanduser("~")
        secret = tempfile.NamedTemporaryFile("w", dir=home, prefix=".sandbox-test-", delete=False)
        secret.write("secret"); secret.close()
        try:
            rc, out, err, _ = run_code(f"print(open({secret.name!r}).read())")
            self.assertNotIn("secret", out)
            rc, out, err, _ = run_code(f"import os\nprint(os.listdir({home!r}))")
            self.assertNotIn(os.path.basename(secret.name), out)
        finally:
            os.remove(secret.name)

    def test_cannot_write_outside_its_folder(self):
        target = os.path.join(os.path.expanduser("~"), ".sandbox-test-write")
        for path in (target, "/tmp/sandbox-test-write", "/Users/Shared/sandbox-test-write"):
            rc, out, err, _ = run_code(f"open({path!r}, 'w').write('x')\nprint('wrote')")
            self.assertNotIn("wrote", out, path)
            self.assertFalse(os.path.exists(path), path)

    def test_can_use_its_own_folder(self):
        rc, out, err, _ = run_code("import tempfile\nopen('a.txt', 'w').write('ok')\n"
                                   "with tempfile.TemporaryFile() as f: f.write(b'x')\nprint(open('a.txt').read())")
        self.assertEqual(out.strip(), "ok", err)


if __name__ == "__main__":
    unittest.main()
