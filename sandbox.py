"""Runs code that a model wrote (coding tasks, agent unit tests) in a locked box, so a bad or tricked model can't
touch the Mac. Standard library only.

On macOS the code runs under the system sandbox (/usr/bin/sandbox-exec, the same mechanism the App Store sandbox uses):
- no network at all;
- writes only inside its own temporary work folder;
- no reading of /Users (every home folder, so no tokens, keys, mail or documents), /Volumes (external drives) or the
  per-user temp and cache folders, except its own work folder and the Python it runs on.
Everywhere: a clean environment (no API keys or tokens), its own process group (killed as a whole on timeout, so a
background child can't outlive the test), and limits on CPU time, file size and open files.

If the sandbox can't be set up on macOS, the code is not run (fail closed)."""
import os, signal, subprocess, sys

SANDBOX_EXEC = "/usr/bin/sandbox-exec"
MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_OPEN_FILES = 256

# Later rules win over earlier ones. "allow default" keeps Python itself working (system libraries, dyld, /dev).
PROFILE = """(version 1)
(allow default)
(deny network*)
(deny file-write*)
(allow file-write* (subpath (param "WORK")) (literal "/dev/null") (literal "/dev/zero") (literal "/dev/dtracehelper"))
(deny file-read* (subpath "/Users") (subpath "/Volumes") (subpath "/private/var/folders") (subpath (param "HOME")))
(allow file-read* (subpath (param "WORK")) (subpath (param "PY1")) (subpath (param "PY2")) (subpath (param "PY3")))
"""


class SandboxUnavailable(RuntimeError):
    pass


def available():
    return sys.platform != "darwin" or os.access(SANDBOX_EXEC, os.X_OK)


def _python_dirs():
    """Folders the interpreter needs to read (its prefix and the folder of the executable); usually outside /Users,
    but a Python under a home folder (pyenv, a venv) must stay readable."""
    dirs = []
    for p in (sys.prefix, sys.base_prefix, os.path.dirname(os.path.dirname(os.path.realpath(sys.executable)))):
        p = os.path.realpath(p)
        if p not in dirs:
            dirs.append(p)
    while len(dirs) < 3:
        dirs.append(dirs[-1])
    return dirs[:3]


def wrap(argv, work):
    """The command line that runs argv inside the box for this work folder (unchanged where there is no sandbox)."""
    if sys.platform != "darwin":
        return list(argv)
    if not available():
        raise SandboxUnavailable(f"{SANDBOX_EXEC} not found")
    py = _python_dirs()
    params = {"WORK": os.path.realpath(work), "HOME": os.path.realpath(os.path.expanduser("~")),
              "PY1": py[0], "PY2": py[1], "PY3": py[2]}
    cmd = [SANDBOX_EXEC, "-p", PROFILE]
    for k, v in params.items():
        cmd += ["-D", f"{k}={v}"]
    return cmd + ["--"] + list(argv)


def _limits(cpu_s):
    def apply():
        import resource
        for lim, val in ((resource.RLIMIT_CPU, cpu_s), (resource.RLIMIT_FSIZE, MAX_FILE_BYTES),
                         (resource.RLIMIT_NOFILE, MAX_OPEN_FILES), (resource.RLIMIT_CORE, 0)):
            try:
                soft, hard = resource.getrlimit(lim)
                v = val if hard == resource.RLIM_INFINITY else min(val, hard)
                resource.setrlimit(lim, (v, hard))
            except (ValueError, OSError):
                pass
    return apply


def run(argv, work, timeout):
    """Run argv in the box with `work` as its folder. Returns (returncode, stdout, stderr, timed_out)."""
    env = {"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONNOUSERSITE": "1", "TMPDIR": work,
           "HOME": work, "LANG": "en_US.UTF-8"}
    p = subprocess.Popen(wrap(argv, work), cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, start_new_session=True,
                         preexec_fn=_limits(int(timeout) + 5))
    try:
        out, err = p.communicate(timeout=timeout)
        return p.returncode, out, err, False
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            p.kill()
        try:
            out, err = p.communicate(timeout=5)
        except subprocess.TimeoutExpired:  # a child that left the group still holds the pipes
            p.kill()
            out, err = "", ""
        return p.returncode, out, err, True
