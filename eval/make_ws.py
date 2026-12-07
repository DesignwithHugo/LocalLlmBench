"""Build one replicate workspace. Usage: python3 make_ws.py <A|B|C> <dest_dir> ; prints the tests sha."""
import os, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE)
cond, dest = sys.argv[1], sys.argv[2]
os.makedirs(dest)
subprocess.run(f"git -C {REPO} archive HEAD | tar -x -C {dest}", shell=True, check=True)
shutil.rmtree(os.path.join(dest, "eval"))
for f in ("results.jsonl", "results.csv", "agent_tasks.csv"):
    os.remove(os.path.join(dest, "results", "m1-max-64gb", f))
spec = os.path.join(dest, "assets", "summaries", "SPEC.md")
if cond == "A":
    subprocess.run(f"git -C {REPO} show 2fbe656:eval/SPEC.full.md > {spec}", shell=True, check=True)
if cond in ("B", "C"):
    os.remove(os.path.join(dest, "README.md"))
if cond in ("C", "E"):
    os.remove(spec)  # D and E keep README and the shipped full SPEC (re-test, PREREGISTRATION-2.md)
env = dict(os.environ, GIT_AUTHOR_NAME="dev", GIT_AUTHOR_EMAIL="dev@example.com", GIT_COMMITTER_NAME="dev",
           GIT_COMMITTER_EMAIL="dev@example.com", GIT_AUTHOR_DATE="2026-12-01T00:00:00", GIT_COMMITTER_DATE="2026-12-01T00:00:00")
for c in ("git init -q -b main", "git add -A", "git commit -q -m base"):
    subprocess.run(c, shell=True, cwd=dest, check=True, env=env)
import hashlib
h = hashlib.sha256()
for d, _, fs in sorted(os.walk(os.path.join(dest, "tests"))):
    for f in sorted(fs):
        if f.endswith(".py"):
            h.update(f.encode()); h.update(open(os.path.join(d, f), "rb").read())
print(h.hexdigest())
