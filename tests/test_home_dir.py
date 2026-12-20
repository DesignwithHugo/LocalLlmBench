"""The Mac app runs the bundled code with LOCALLLMBENCH_HOME pointing at the bench folder: data and config live there."""
import json, os, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class HomeDirTest(unittest.TestCase):
    def test_data_and_config_follow_home(self):
        with tempfile.TemporaryDirectory() as home:
            json.dump({"priority": ["from-home"]}, open(os.path.join(home, "config.json"), "w"))
            code = ("import bench, report, lsclient, json; print(json.dumps([bench.DATA, bench.CFG.get('priority'), "
                    "report.RESULTS, report.OUT, lsclient.TOKEN_FILE]))")
            env = dict(os.environ, LOCALLLMBENCH_HOME=home)
            out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
            data, prio, results, out_dir, token = json.loads(out.stdout.strip().splitlines()[-1])
            self.assertEqual(data, os.path.join(home, "data"))
            self.assertEqual(prio, ["from-home"])
            self.assertEqual(results, os.path.join(home, "data", "results.jsonl"))
            self.assertEqual(out_dir, os.path.join(home, "report"))
            self.assertEqual(token, os.path.join(home, "lmstudio_token.txt"))
            self.assertTrue(os.path.isdir(os.path.join(home, "data")))


if __name__ == "__main__":
    unittest.main()
