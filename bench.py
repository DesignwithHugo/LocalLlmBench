#!/usr/bin/env python3
"""LocalLlmBench: unattended LM Studio benchmark for Apple Silicon.

Loads, tests and unloads every installed chat model (plus embeddings), records speed, memory,
context limits and auto-graded quality, then writes an Obsidian report and a community package.
Resumable: every finished test is appended to data/results.jsonl and never repeated.

Usage:  ./run.sh            (waits for the night window and an idle Mac)
        ./run.sh --now      (start immediately, ignore idle/night rules)
        ./run.sh --smoke    (quick check on the smallest model, then report)
        ./run.sh --report   (only rebuild the report)
"""
import shutil, argparse, base64, collections, copy, hashlib, json, math, os, random, re, subprocess, sys, threading, time, traceback
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# The Mac app ships this code inside the app and keeps data and config in the bench folder (LOCALLLMBENCH_HOME).
HOME_DIR = os.environ.get("LOCALLLMBENCH_HOME") or HERE
import lsclient as L  # noqa: E402
import tasks as T  # noqa: E402
import agent as A  # noqa: E402
import summaries as S  # noqa: E402

DATA = os.path.join(HOME_DIR, "data")
RESULTS = os.path.join(DATA, "results.jsonl")
LOG = os.path.join(DATA, "run.log")
os.makedirs(DATA, exist_ok=True)

DEFAULTS = {
    "night_start_hour": 23, "night_end_hour": 8,
    "idle_to_start_s": 900, "idle_to_resume_s": 600, "active_if_idle_below_s": 60,
    "ctx_standard": 65536, "max_fill_cap_tokens": 131072,
    "short_reps": 5, "reps_8k": 3, "reps_32k": 2, "reps_60k": 1,
    "gen_tokens_short": 256, "gen_tokens_long": 512, "recall_retake_tokens": 4096,
    "exclude_keywords": ["flux", "qwen-image", "ltx", "minimax-h3", "dspark", "dflash", "mmproj"],
    "priority": ["qwen3.8-27b", "qwen3.6-35b", "holo4", "lfm2.5-24b", "muse-glimmer", "nemotron", "mimo",
                 "minicpm-v-4.7-35b", "bonsai", "qwen3-vl-4b", "minicpm-v-4.7-1b", "minicpm5", "d1-3b"],
    "judges": ["qwen3.8-27b", "muse-glimmer", "lfm2.5-24b", "nemotron-3.5-bolt", "qwen3.6-35b"],
    # fixed judge panel (Dec 13 2026), replaces "judges" when set: {"tag": "2026-12-13", "judges": [exact model keys from
    # three families]}. A new tag re-grades every writing answer, judge_rejudge_per_pass older answers between models
    # (each with all its panel grades, 0: only when idle); new answers are always graded right away. Changing the judges
    # needs a new tag (grades list the judges each answer needs). "twice": a panel judge (the strongest) that grades each
    # answer a second time with a differently worded prompt; report.py averages its two grades and flags big gaps.
    "judge_panel": None, "judge_rejudge_per_pass": 25,
    "families": {"holo": "qwen", "underdog": "qwen", "sage": "qwen", "qwen": "qwen", "bonsai": "qwen", "mimo": "xiaomi", "lfm": "liquid", "d1-": "liquid",
                 "glimmer": "meta", "muse": "meta", "nemotron": "nvidia", "minicpm": "openbmb",
                 "gemma": "google", "gpt-oss": "openai", "mistral": "mistral", "granite": "ibm"},
    "download_quiet_s": 180, "download_wait_max_min": 240,
    # agent suite: phase 1 runs trial 0 of every task on every model, phase 2 adds the reliability trials
    "agent_trials": 3, "agent_temperature": 0.6, "agent_max_tokens": 8192, "agent_budget_s": 1800,
    "cache_reps": 3, "linger_after_done_h": 6,
    # with --now, optionally pause while the Mac is in heavy use (input in most samples of the window plus other apps' CPU)
    "heavy_use_pause": False, "heavy_window_s": 300, "heavy_sample_s": 30, "heavy_active_frac": 0.6, "heavy_cpu_pct": 150,
    # max-context fill: if set, step the context down until LM Studio's memory estimate fits under this many GB
    "dmax_mem_cap_gb": None,
    # oMLX comparison (Nov 2026): MLX models whose key contains one of these also run a second time on LM Studio's oMLX
    # engine, as a separate row "<key>@omlx" (speed, quality, prompt cache, one pass of each agent tier)
    "omlx_models": [],
    # full-context tests (Nov 2026), only for models whose key contains one of these: one fill at the largest context that
    # loaded (dfull, up to full_fill_cap_tokens) and a prompt-cache run with an agent-app sized prefix (cache_long)
    "full_context_models": [], "full_fill_cap_tokens": 1048576, "cache_long_tokens": 55000,
    # final push (Nov 2026): the picks, by exact key. While any of them has work left, they run before every other
    # model, in phase groups: real cases (with final_fx_trials runs per task instead of agent_trials), then the hard
    # tier, then the base tests (full context), then the agent suite. Other models continue afterwards as usual.
    "final_models": [], "final_fx_trials": 3, "final_phase_groups": [[3, 4], [5, 6], [0], [1, 2], [9]],
    # summary tier (Nov 2026), only for models whose key contains one of summary_models: 16 summaries of synthetic documents
    # (assets/summaries), graded afterwards by reader models from other families that answer questions from the summary alone
    "summary_models": [], "summary_trials": 1, "summary_temperature": 0.3, "summary_max_tokens": 8192,
    # the headline summary task: as many documents as fit in the model's largest loadable context (capped here), so the
    # summary is tested at the context the model is actually sold with; single documents stay as the short baseline
    "summary_max_ctx": 262144, "summary_max_trials": 3,
    # settings sweep (Dec 2026): find the best way to run a model, not only which model. Each entry of settings_sweep makes an
    # extra row "<key>@s-<tag>" for every model matching "models" (exact key or "~fragment"), with these optional fields:
    #   "load": extra load settings sent to /api/v1/models/load (e.g. {"speculative_draft_max_tokens": 5}, {"flash_attention": false});
    #           the row only runs if LM Studio echoes every one of them back as applied, otherwise it is recorded as not applied
    #   "chat": extra fields for every chat request (e.g. {"temperature": 1.0, "top_p": 0.95}, {"reasoning_effort": "low"})
    #   "system": a specialist prompt put before every request's own system message (a "custom model" made with a prompt only)
    #   "ctx": the context the row loads at instead of ctx_standard;  "trials": agent/real-case/hard runs per task
    #   "tests": which tiers run, any of "speed", "quality", "agent", "summary" (default the first three)
    #   "note": what is being tested (shown in the report). A row starts only after its base model has no tests left.
    "settings_sweep": [], "settings_trials": 2,
    # repeat runs (Dec 2026): quality tasks that sample (temperature above 0, the task's own or a settings row's) run
    # repeat_trials times for these rows, so the report can tell a real difference from noise. Exact keys, "~fragment",
    # or the groups "final" (final_models), "sweep" (settings rows), "rerun" (runtime re-runs). Quality tasks at temperature 0
    # give the same answer every time, so they are not repeated. Repeats are phase 9: after a model's other tests.
    "repeat_models": ["final", "sweep", "rerun"], "repeat_trials": 3,
    # slow models (Nov/Dec 2026): under slow_tps tok/s a model gets the reduced plan (slow_plan); any model skips the 60k and
    # max-context fills (not dfull, the picks' deliberate full-window test) when their time, estimated from the model's own
    # measured prefill and generation speed, is over max_fill_min minutes (0 = no limit)
    "slow_tps": 10, "max_fill_min": 90,
    "summary_readers": ["ornith-1.5-35b-a3b", "lfm2.5-24b-a2b"], "summary_reader_backup": ["qwen3.8-27b", "mimo-v2.6"],
    # stall watchdog (Dec 2026): while the bench is working (not paused, idle or waiting), no new result for stall_alert_h
    # hours logs one STALL line; no result for stall_restart_h hours AND no main-loop log line for stall_quiet_h hours (a
    # hung request) restarts the bench, at most stall_restarts_per_day times, then it only alerts. 0 in any of the three
    # restart keys turns restarts off; stall_alert_h 0 turns the watchdog off. A wake from sleep restarts the stall clock.
    # data/health.json is rewritten every health_tick_s seconds for the dashboard and other watchers.
    "stall_alert_h": 3, "stall_restart_h": 6, "stall_quiet_h": 2, "stall_restarts_per_day": 2, "health_tick_s": 300,
}
CFG = dict(DEFAULTS)
_cfg_path = os.path.join(HOME_DIR, "config.json")
if os.path.exists(_cfg_path):
    CFG.update(json.load(open(_cfg_path)))
L.PROTECT = list(CFG.get("protect_models", []))

ARGS = None
QUIJOTE = open(os.path.join(HERE, "assets", "quijote.txt"), encoding="utf-8").read()


class Paused(Exception):
    pass


# ---------------------------------------------------------------- utils

PROGRESS = [time.time()]  # time of the main thread's last log line: the watchdog's sign that the main loop still moves


def log(msg):
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    if threading.current_thread() is threading.main_thread():
        PROGRESS[0] = time.time()
    try:
        print(line, flush=True)
        with open(LOG, "a") as f:
            f.write(line + "\n")
    except OSError:  # a full disk must not stop the benchmark; it pauses itself until there is room again
        pass


def invalidations():
    """data/invalidate.json: [{"model": key or "*", "test_prefix": "", "before": ISO ts, "why": ...}].
    Matching records are ignored (append-only way to redo tests, e.g. after an engine update)."""
    try:
        return json.load(open(os.path.join(DATA, "invalidate.json")))
    except Exception:
        return []


def is_invalid(r, inv):
    for x in inv:
        if x.get("model") in ("*", r.get("model")) and str(r.get("test", "")).startswith(x.get("test_prefix", "")) \
                and str(r.get("ts", "")) < x.get("before", ""):
            return True
    return False


def load_results():
    out = []
    inv = invalidations()
    if os.path.exists(RESULTS):
        for line in open(RESULTS, encoding="utf-8"):
            try:
                r = json.loads(line)
            except Exception:
                continue
            if inv and is_invalid(r, inv):
                continue
            out.append(r)
    return out


def record(rec):
    rec.setdefault("ts", datetime.now().isoformat(timespec="seconds"))
    line = json.dumps(rec, ensure_ascii=False) + "\n"
    with open(RESULTS, "a+b") as f:
        # a write cut short (crash, full disk) leaves a last line with no newline; appending to it would glue this record onto
        # the broken one and lose both, so start on a fresh line
        if f.tell():
            f.seek(-1, os.SEEK_END)
            if f.read(1) != b"\n":
                f.write(b"\n")
        f.write(line.encode("utf-8"))
        f.flush()
        os.fsync(f.fileno())


def write_json(path, obj, **kw):
    """Replace a state file whole or not at all: write a temporary copy, then rename it over the old one. A plain
    open(path, "w") empties the file first, so a crash or a full disk mid-write left it empty or cut (the bench pauses on a
    nearly full disk often), and then the delete list, download history or runtime record read as missing."""
    tmp = f"{path}.tmp{os.getpid()}"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, **kw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


# ---------------------------------------------------------------- health and stall watchdog

HEALTH = os.path.join(DATA, "health.json")
STATE = {"kind": "starting", "detail": "", "since": time.time()}  # working / waiting / paused / idle / starting
_HEALTH_ALERTED = [None]
_HEALTH_LAST_TICK = [None]  # a gap much longer than the tick means the Mac slept: no verdict on that tick


def set_state(kind, detail=""):
    """What the main loop is doing. Only "working" can stall; waits, pauses and idle time can last for hours legitimately."""
    if STATE["kind"] != kind or STATE["detail"] != detail:
        STATE.update(kind=kind, detail=detail, since=time.time())


class waiting:
    """with waiting("disk"): ... marks a wait inside work, then puts the previous state back with a fresh clock."""
    def __init__(self, detail):
        self.detail = detail

    def __enter__(self):
        self.prev = (STATE["kind"], STATE["detail"])
        set_state("waiting", self.detail)

    def __exit__(self, *a):
        STATE.update(kind=self.prev[0], detail=self.prev[1], since=time.time())


def health_eval(now, kind, since, last_result, last_progress, restarts, cfg):
    """Pure: decide the bench's health. Times are epoch seconds; restarts: epoch times of earlier watchdog restarts.
    Returns {"status": ok|stalled|stuck|<kind>, "action": None|"alert"|"restart", "stalled_h", "quiet_h"}."""
    if kind != "working":
        return {"status": kind, "action": None, "stalled_h": 0.0, "quiet_h": 0.0}
    stalled = max(0.0, (now - max(since, last_result or 0)) / 3600)
    quiet = max(0.0, (now - max(since, last_progress or 0)) / 3600)
    out = {"status": "ok", "action": None, "stalled_h": round(stalled, 2), "quiet_h": round(quiet, 2)}
    alert_h, restart_h = cfg.get("stall_alert_h") or 0, cfg.get("stall_restart_h") or 0
    if not alert_h or stalled < alert_h:
        return out
    out.update(status="stalled", action="alert")
    quiet_h, per_day = cfg.get("stall_quiet_h") or 0, cfg.get("stall_restarts_per_day") or 0
    if restart_h and quiet_h and per_day and stalled >= restart_h and quiet >= quiet_h:
        if len([t for t in restarts if now - t < 86400]) < per_day:
            out["action"] = "restart"
        else:
            out["status"] = "stuck"
    return out


def health_tick(now=None):
    """Write data/health.json; log a STALL line once per episode; restart the bench when health_eval says so."""
    now = now or time.time()
    try:
        last_result = os.path.getmtime(RESULTS)
    except OSError:
        last_result = None
    try:
        restarts = [float(t) for t in json.load(open(HEALTH)).get("restarts") or []]
    except Exception:
        restarts = []
    restarts = [t for t in restarts if now - t < 7 * 86400]
    kind, detail, since = STATE["kind"], STATE["detail"], STATE["since"]
    ev = health_eval(now, kind, since, last_result, PROGRESS[0], restarts, CFG)
    gap, _HEALTH_LAST_TICK[0] = (now - _HEALTH_LAST_TICK[0] if _HEALTH_LAST_TICK[0] else 0), now
    if gap > 3 * (CFG.get("health_tick_s") or 300):  # woke from sleep: start the stall clock again rather than restart
        STATE["since"] = since = now
        ev = health_eval(now, kind, since, last_result, PROGRESS[0], restarts, CFG)
    iso = lambda t: datetime.fromtimestamp(t).isoformat(timespec="seconds") if t else None  # noqa: E731
    out = {"ts": iso(now), "pid": os.getpid(), "status": ev["status"], "state": kind, "detail": detail, "since": iso(since),
           "last_result": iso(last_result), "last_main_log": iso(PROGRESS[0]), "stalled_h": ev["stalled_h"],
           "quiet_h": ev["quiet_h"], "free_gb": L.disk_free_gb(), "restarts": restarts}
    episode = (kind, detail, since, ev["status"])
    if ev["action"] == "restart":
        out["restarts"] = restarts + [now]
        write_json(HEALTH, out, indent=1)
        log(f"STALL: no new result for {ev['stalled_h']} h and no progress for {ev['quiet_h']} h while working on {detail}; "
            f"restarting the bench (restart {len(out['restarts'])} in 24 h, limit {CFG.get('stall_restarts_per_day')})")
        try:
            L.unload_all()
        except Exception:
            pass
        os.execv(sys.executable, [sys.executable] + sys.argv)
    write_json(HEALTH, out, indent=1)
    if not ev["action"]:
        _HEALTH_ALERTED[0] = None  # a later stall in the same state is a new episode
    elif _HEALTH_ALERTED[0] != episode:
        _HEALTH_ALERTED[0] = episode
        if ev["status"] == "stuck":
            log(f"STALL: still no new result after {ev['stalled_h']} h on {detail}; restart limit reached, needs a look")
        else:
            log(f"STALL: no new result for {ev['stalled_h']} h while working on {detail} "
                f"(last main-loop log {ev['quiet_h']} h ago)")
    return out


def health_loop():
    err = None
    while True:
        try:
            health_tick()
            err = None
        except Exception as e:  # noqa  the watchdog must never take the bench down
            if err != str(e):
                err = str(e)
                log(f"health check error: {e}")
        try:
            time.sleep(max(30, float(CFG.get("health_tick_s") or 300)))
        except Exception:
            time.sleep(300)


def _retryable(r):
    """Failed max-context fills that overshot the context window get one more try with the safer margin."""
    return (not r.get("ok") and r.get("test") == "dmax" and not r.get("retry_v2")
            and re.search(r"context (length|size)|exceeds", str(r.get("error", "")), re.I))


OUTAGE = re.compile(r"no models loaded|model unloaded|connection (refused|reset)|remote end closed|model\b.{0,80}\bnot found|model_not_found|no space left on device|failed to resolve model|load failed on resume|'message': 'terminated'", re.I)
OUTAGE_TRIES = 3


def _outage_text(r):
    tried = " ".join(str(t.get("error") or "") for t in (r.get("tried") or []) if isinstance(t, dict))
    return " ".join(str(r.get(f) or "") for f in ("note", "error", "skipped")) + " " + tried


def _outage(r):
    """A test that never reached the model (LM Studio closed or unloaded mid-test, model file missing, disk full).
    Dec 14: four ornith-1.5-9b writing runs stored as score 0; Dec 19: 112 rows (quality, speed, reload, load) stored as
    failures after a cleanup removed the files and filled the disk. report.py leaves these out of scores; here they don't
    count as done, so the test runs again, up to OUTAGE_TRIES times per run. Quality rows count when they hold no answer;
    every other test counts when it failed. "terminated" (Dec 19, NemoChonk): LM Studio closed three requests in a row after
    5 minutes without a token, right after the image probe; after the reload the same kind of task took about 10 s."""
    if str(r.get("test", "")).startswith("q:"):
        if (r.get("answer") or "").strip():
            return False
    elif r.get("ok"):
        return False
    return bool(OUTAGE.search(_outage_text(r)))


OUTAGE_COOLDOWN_S = 2 * 3600
OUTAGE_LOAD_FAILED = {}  # model key -> time its load last failed for an outage reason


def outage_cooling(key, now=None):
    t = OUTAGE_LOAD_FAILED.get(key)
    return t is not None and (now or time.time()) - t < OUTAGE_COOLDOWN_S


def outage_tries(key, test, rep=0):
    return sum(1 for r in load_results() if r.get("final") and r.get("model") == key and r.get("test") == test
               and r.get("rep", 0) == rep and _outage(r))


def done_set():
    rows = [r for r in load_results() if r.get("final") and not _retryable(r)]
    tries = {}
    for r in rows:
        if _outage(r):
            k = (r.get("model"), r.get("test"), r.get("rep", 0))
            tries[k] = tries.get(k, 0) + 1
    done = set()
    for r in rows:
        k = (r.get("model"), r.get("test"), r.get("rep", 0))
        if not _outage(r) or tries.get(k, 0) >= OUTAGE_TRIES:
            done.add(k)
    return done


def family(key):
    k = key.lower()
    for kw, fam in CFG["families"].items():
        if kw in k:
            return fam
    return k.split("/")[0]


def prio(key):
    k = key.lower()
    for i, kw in enumerate(CFG["priority"]):
        if kw in k:
            return i
    return 100


def seed_for(*parts):
    return int(hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()[:8], 16)


def filler(n_chars, seed):
    start = seed % (len(QUIJOTE) - 10)
    s = QUIJOTE[start:start + n_chars]
    while len(s) < n_chars:
        s += "\n" + QUIJOTE[: n_chars - len(s)]
    return s


# ---------------------------------------------------------------- gating (night window, idle, downloads)

def in_blackout():
    """Blackouts in config.json: [["YYYY-MM-DD HH:MM", "YYYY-MM-DD HH:MM"], ...] local time. No tests run inside one;
    a test still running when one starts is aborted and redone later."""
    now = datetime.now()
    for b in CFG.get("blackouts", []):
        try:
            a, z = (datetime.strptime(x, "%Y-%m-%d %H:%M") for x in b[:2])
        except Exception:
            continue
        if a <= now < z:
            return f"blackout until {b[1]}"
    return None


def in_window():
    if in_blackout():
        return False
    h = datetime.now().hour
    a, b = CFG["night_start_hour"], CFG["night_end_hour"]
    return (h >= a or h < b) if a > b else (a <= h < b)


def user_active():
    return (not ARGS.now) and L.hid_idle_s() < CFG["active_if_idle_below_s"]


HEAVY = {"on": False, "seen": 0.0}
_NOT_OTHER = ("LM Studio", ".lmstudio", "lmstudio", "llmster", "bench.py", "caffeinate", "Claude", "ps -A -o")


def other_cpu_pct():
    """Summed %CPU of everything except LM Studio, this benchmark and Claude."""
    rc, txt = L.sh("ps -A -o %cpu=,args=", timeout=20)
    tot = 0.0
    for line in (txt or "").splitlines():
        parts = line.strip().split(None, 1)
        if not parts:
            continue
        try:
            c = float(parts[0])
        except ValueError:
            continue
        if not any(x in (parts[1] if len(parts) > 1 else "") for x in _NOT_OTHER):
            tot += c
    return tot


def heavy_loop():
    """Flags heavy use: input in most samples of the window and other apps above heavy_cpu_pct on average."""
    step = CFG["heavy_sample_s"]
    n = max(2, int(CFG["heavy_window_s"] / step))
    dq = collections.deque(maxlen=n)
    while True:
        try:
            dq.append((L.hid_idle_s() < CFG["active_if_idle_below_s"], other_cpu_pct()))
            act = sum(1 for a, _ in dq if a) / len(dq)
            avg = sum(c for _, c in dq) / len(dq)
            heavy = len(dq) == n and act >= CFG["heavy_active_frac"] and avg >= CFG["heavy_cpu_pct"]
            if heavy:
                HEAVY["seen"] = time.time()
            if heavy != HEAVY["on"]:
                HEAVY["on"] = heavy
                log(f"{'heavy use detected, pausing' if heavy else 'heavy use over, resuming'}: input in {act:.0%} of the last "
                    f"{CFG['heavy_window_s'] // 60} min, other apps' CPU {avg:.0f}%")
        except Exception as e:  # noqa
            log(f"heavy-use monitor error: {e}")
        time.sleep(step)


def check_pause():
    """Called between tests. Raises Paused if the user is back or the window closed; exits cleanly if data/STOP exists."""
    if os.path.exists(os.path.join(DATA, "RESTART")):  # pick up code/config changes now, not at the next model boundary
        try:
            os.remove(os.path.join(DATA, "RESTART"))
        except OSError:
            pass
        log("RESTART file found: unloading and restarting after the current test")
        L.unload_all()
        os.execv(sys.executable, [sys.executable] + sys.argv)
    if os.path.exists(os.path.join(DATA, "STOP")):
        log("STOP file found: unloading and exiting after the current test")
        L.unload_all()
        try:
            os.remove(os.path.join(DATA, "STOP"))
        except OSError:
            pass
        sys.exit(0)
    if in_blackout():
        raise Paused(in_blackout())
    if ARGS.now:
        if CFG.get("heavy_use_pause") and HEAVY["on"]:
            raise Paused("heavy use of the Mac")
        return
    if not in_window():
        raise Paused("night window closed")
    if user_active():
        raise Paused("Mac in use")


def wait_slot(first=False):
    with waiting("a free slot"):
        _wait_slot(first)


def _wait_slot(first=False):
    if ARGS.now:
        last_note = 0
        while in_blackout() or (CFG.get("heavy_use_pause") and HEAVY["on"]):
            if time.time() - last_note > 1800:
                log("waiting: heavy use of the Mac")
                last_note = time.time()
            time.sleep(60)
        return
    need = CFG["idle_to_start_s"] if first else CFG["idle_to_resume_s"]
    last_note = 0
    while True:
        idle = L.hid_idle_s()
        if in_window() and idle >= need:
            return
        if time.time() - last_note > 1800:
            log(f"waiting: in_window={in_window()} idle={int(idle)}s (need {need}s)")
            last_note = time.time()
        time.sleep(60)


def active_downloads():
    root = os.path.join(L.HOME, ".lmstudio", "models")
    now, act = time.time(), []
    for dp, _, fs in os.walk(root):
        for f in fs:
            if f.endswith(".part"):
                p = os.path.join(dp, f)
                if now - os.path.getmtime(p) < CFG["download_quiet_s"]:
                    act.append(os.path.relpath(p, root))
    return act


def wait_downloads():
    with waiting("downloads"):
        return _wait_downloads()


def _wait_downloads():
    t0 = time.time()
    while True:
        act = active_downloads()
        if not act:
            return True
        if (time.time() - t0) / 60 > CFG["download_wait_max_min"]:
            log(f"downloads still active after {CFG['download_wait_max_min']} min, continuing anyway: {act}")
            return False
        log(f"waiting for downloads to finish: {act}")
        time.sleep(300)


# ---------------------------------------------------------------- model plan

QBITS = {"iq1": 1.8, "iq2": 2.6, "q2_k": 2.9, "iq3": 3.4, "q3_k_s": 3.5, "q3_k_m": 3.9, "q3_k_l": 4.3, "iq4_xs": 4.3, "q4_0": 4.5,
         "q4_k_s": 4.6, "q4_k_m": 4.85, "q4_k_xl": 4.9, "q5_k_s": 5.5, "q5_k_m": 5.7, "q6_k": 6.56, "q8_0": 8.5, "bf16": 16, "f16": 16,
         "3bit": 3.5, "4bit": 4.5, "5bit": 5.5, "6bit": 6.5, "8bit": 8.5}


def _qbits(tag):
    t = str(tag or "").lower().replace("-", "_")
    return next((v for k, v in sorted(QBITS.items(), key=lambda kv: -len(kv[0])) if k in t), None)


def _alnum(x):
    return re.sub(r"[^a-z0-9]", "", str(x or "").lower())


def variant_files(m, tag):
    """(bytes, paths relative to the models folder) for one quant of a multi-variant model; (0, []) if not fully downloaded."""
    root = os.path.expanduser("~/.lmstudio/models")
    stem = _alnum(m.get("display") or m["key"].split("/")[-1].split("@")[0])
    t = _alnum(tag)
    # the group's own repo folder first (a loose name match elsewhere can be another model's folder), then the whole root
    own = os.path.join(root, m.get("path") or "") if m.get("path") else ""
    repo = os.path.dirname(own if (own.lower().endswith(".gguf") or os.path.isfile(own)) else own.rstrip("/")) if own else ""
    for top in ([repo] if repo and os.path.isdir(repo) and os.path.realpath(repo) != os.path.realpath(root) else []) + [root]:
        total, paths = _variant_files_in(top, root, stem, t)
        if paths:
            return total, paths
    return 0, []


def _variant_files_in(top, root, stem, t):
    total, paths = 0, []
    for dp, ds, fs in os.walk(top):
        if t in _alnum(os.path.basename(dp)) and stem in _alnum(os.path.basename(dp)) and any(f.endswith(".safetensors") for f in fs):
            return sum(os.path.getsize(os.path.join(dp, f)) for f in fs), [os.path.relpath(dp, root)]
        for f in sorted(fs):
            n = _alnum(f)
            if f.endswith(".gguf") and "mmproj" not in f.lower() and stem in n and t in n:
                total += os.path.getsize(os.path.join(dp, f))
                paths.append(os.path.relpath(os.path.join(dp, f), root))
    return total, paths


def alias_keys(models):
    """LM Studio renames a model to 'name@quant' once a second quant of it is downloaded. Keep the old key for the quant
    that was already tested, so its results still count and it isn't tested twice."""
    metas, paths = {}, {}
    for r in load_results():
        if r.get("type") == "meta":
            metas[r.get("model")] = str((r.get("meta") or {}).get("quant") or "").lower().replace("-", "_")
            p = str((r.get("meta") or {}).get("path") or "").lower()
            if p:
                paths[r.get("model")] = p
    listed = {m["key"] for m in models}
    for m in models:
        k = m["key"]
        if k in metas:
            continue
        # LM Studio also renames 'name' to 'publisher/name' once a second publisher's copy of it is downloaded (Dec 14:
        # judge 'ornith-1.5-35b-a3b' became 'ornith-ai/ornith-1.5-35b-a3b' and the panel paused). The same file keeps its key.
        p = str(m.get("path") or "").lower()
        same = [o for o, op in paths.items() if p and op == p and o not in listed]
        if same:
            m["load_key"], m["key"] = m.get("load_key") or k, same[0]
            listed.add(same[0])
            continue
        if "@" not in k:
            continue
        base, tag = k.split("@", 1)
        for o, q in metas.items():
            if o not in listed and o.split("/")[-1] == base.split("/")[-1] and q == tag.lower().replace("-", "_"):
                m["load_key"], m["key"] = m.get("load_key") or k, o
                listed.add(o)
                break
    return models


def expand_variants(models):
    """LM Studio can group several quants under one model key ('flint' with variants q4_k_m, q6_k, q8_0). Test each
    downloaded quant as its own model. The quant tested first keeps the plain key, so its results still count."""
    tested = {}
    for r in load_results():
        if r.get("type") == "meta":
            tested[r.get("model")] = str((r.get("meta") or {}).get("quant") or "").lower().replace("-", "_")
    out = []
    for m in models:
        raw = m.get("raw") or {}
        vs = raw.get("variants") or []
        if len(vs) <= 1:
            q = str(m.get("quant") or "").lower().replace("-", "_")
            t = tested.get(m["key"])
            if t and q and t != q:
                # the file behind this key is a different quant from the one tested under it (the tested quant was deleted
                # and another downloaded, or a variant group collapsed): use 'key@quant' so the two quants' results stay apart
                m = dict(m, key=f'{m["key"]}@{q}', load_key=m.get("load_key") or m["key"])
            out.append(m)
            continue
        sel = raw.get("selectedVariant") or vs[0]
        base = tested.get(m["key"]) or sel.split("@")[-1].lower().replace("-", "_")
        entries, matched = [], False
        for v in vs:
            tag = v.split("@")[-1]
            size, paths = variant_files(m, tag)
            # identifiers to try when loading: the variant id, the file path, and the plain key when it points at this variant
            alts = [v] + paths[:1] + ([m["key"]] if v == sel else [])
            # files: this quant's own files (the listed path is the group's first quant), for file ids and the delete guard
            if tag.lower().replace("-", "_") == base:
                entries.append(dict(m, load_key=alts[0], alt_keys=alts[1:], **({"files": paths} if paths else {}))); matched = True
            elif size:  # skip variants that are listed but not fully on disk
                entries.append(dict(m, key=v, load_key=alts[0], alt_keys=alts[1:], quant=tag.upper(), size_bytes=size, files=paths,
                                   quant_row=True))
        if not matched:  # the tested quant goes by another name: keep the plain key on the selected variant
            entries = [dict(m, load_key=m["key"])] + [e for e in entries if e["load_key"] != sel]
        out += entries
    return out


_SPLIT = re.compile(r"(.+)-(\d{5})-of-(\d{5})\.gguf$", re.I)
_SPLIT_LOGGED = set()


def missing_parts(m):
    """Names of the parts a split GGUF still lacks. LM Studio lists the model as soon as one part is there: on Dec 23 2026
    a 60 GB Qwen4 Q8_0 with only part 2 of 2 on disk failed to load, and all 134 tests were stored as failed. A part may
    sit in a subfolder, so the model's whole <publisher>/<repo> folder is searched."""
    root = os.path.realpath(os.path.expanduser(MODELS_ROOT))
    # the listed path may name a part that isn't there yet; then model_files() finds nothing and the name itself is checked
    listed = m.get("files") or ([m["path"]] if m.get("path") else [])
    out = set()
    for f in model_files(m) or [os.path.realpath(os.path.join(root, str(p))) for p in listed]:
        hit = _SPLIT.match(os.path.basename(f))
        if not hit:
            continue
        repo = os.path.dirname(f)
        rel = os.path.relpath(f, root).split(os.sep)
        if ".." not in rel and len(rel) > 2:  # not behind a link to another disk
            repo = os.path.join(root, *rel[:2])
        have = {n.lower() for _, _, fs in os.walk(repo) for n in fs}
        total = int(hit.group(3))
        names = [f"{hit.group(1)}-{i:05d}-of-{total:05d}.gguf" for i in range(1, total + 1)]
        out |= {n for n in names if n.lower() not in have}
    return sorted(out)


def split_waits(models):
    """The models that lack a part of their split GGUF: still downloading, or a part was deleted. Each is logged once."""
    out = []
    for m in models:
        lacks = missing_parts(m)
        if not lacks:
            _SPLIT_LOGGED.discard(m["key"])
            continue
        out.append(m)
        if m["key"] not in _SPLIT_LOGGED:
            _SPLIT_LOGGED.add(m["key"])
            log(f"{m['key']} waits: missing {', '.join(lacks[:3])}{' and more' if len(lacks) > 3 else ''}")
    return out


def eligible(models):
    out = []
    for m in models:
        k = m["key"].lower() + " " + (m.get("path") or "").lower()
        if any(x in k for x in CFG["exclude_keywords"]) or str(m.get("arch", "")).lower() == "clip":
            continue
        if ARGS.only and ARGS.only.lower() not in m["key"].lower():
            continue
        out.append(m)
    return out


def native_ctx(m):
    """Reported max context; values under 16k are treated as missing metadata (probe instead)."""
    mx = m.get("max_ctx") or 0
    return mx if mx >= 16384 else 0


def std_ctx(m):
    mx = native_ctx(m)
    want = (m.get("sweep") or {}).get("ctx") or CFG["ctx_standard"]
    return min(want, mx) if mx else want


VARIANT_SUFFIXES = ("@omlx", "@mtp", "@nomtp")


def is_variant(key):
    """Engine or settings rows of a model that is also tested plainly (never judges, readers or picks)."""
    k = str(key).lower()
    return k.endswith(VARIANT_SUFFIXES) or "@s-" in k or "@rt-" in k


def full_ctx(m):
    pats = [x.lower() for x in CFG.get("full_context_models") or []]
    return bool(pats) and not m["type"].startswith("embed") and any(x in m["key"].lower() for x in pats)


def final_model(m):
    return m["key"] in (CFG.get("final_models") or [])


def fx_trials(m):
    return max(CFG["agent_trials"], CFG.get("final_fx_trials") or 0) if final_model(m) else CFG["agent_trials"]


def summary_model(m):
    """Exact keys, or "~fragment" to match any key containing it (for models whose key is not known before download)."""
    k = m["key"].lower()
    return any(k == x.lower() or (x.startswith("~") and x[1:].lower() in k) for x in CFG.get("summary_models") or [])


def repeat_model(m):
    """Rows whose sampled quality tasks run repeat_trials times (config repeat_models)."""
    k = m["key"].lower()
    for x in CFG.get("repeat_models") or []:
        x = str(x).lower()
        if (x == "final" and (final_model(m) or final_model({"key": m.get("sweep_base") or m.get("rerun_base") or ""}))
                or x == "sweep" and "sweep" in m or x == "rerun" and "rerun" in m
                or k == x or (x.startswith("~") and x[1:] in k)):
            return True
    return False


def q_tests(m, vision=False):
    """Quality tests (test, rep) for a row: one run each, and repeat_trials runs of the tasks that sample when the row repeats."""
    chat_t = ((m.get("sweep") or {}).get("chat") or {}).get("temperature")
    n = max(1, int(CFG.get("repeat_trials") or 1)) if repeat_model(m) else 1
    out = []
    for t in T.tasks():
        if t["kind"] == "vision" and not vision:
            continue
        temp = chat_t if chat_t is not None else (t.get("temperature") or 0)
        out += [("q:" + t["id"], r) for r in range(n if temp and temp > 0 else 1)]
    return out


def is_vision(m):
    return bool(m.get("vision") or "vl" in m["key"].lower() or "minicpm-v" in m["key"].lower())


_SPEED = {}  # model key -> list of decode tok/s from the "short" test (rep 0 is the warmup and is left out)


def slow_model(m):
    """Slow mode (2026-11-23): a model whose measured generation speed is under config slow_tps (10 tok/s; 0 turns this off)
    is not practical on this Mac, so it only gets a reduced plan. Decided from its own "short" test, never from its size."""
    lim = float(CFG.get("slow_tps", 10) or 0)
    if not lim:
        return False
    if not _SPEED.get("_loaded"):
        _SPEED["_loaded"] = True
        for r in load_results():
            if r.get("test") == "short" and r.get("final") and r.get("rep") and r.get("decode_tps"):
                _SPEED.setdefault(r["model"], []).append(r["decode_tps"])
    v = sorted(_SPEED.get(m["key"]) or [])
    return len(v) >= 3 and v[len(v) // 2] < lim


def slow_plan(p):
    """Reduced plan for slow models: speed, the 8K fill once, every quality task, and one trial of each agent,
    real-case and hard task. No long fills, no max-context tests, no cache or summary tiers, no repeat trials."""
    drop = ("d32k", "d60k", "load_max", "dmax", "dfull", "cache_long", "ag_cache", "load_repeat")
    return [(t, r) for t, r in p if t not in drop and not t.startswith("sx:")
            and not (r > 0 and (t == "d8k" or t.startswith(("ag:", "fx:", "hx:", "q:"))))]


def fill_minutes(key, tokens):
    """Estimated minutes to read `tokens` and write the answer, from this row's own measured fills (d8k/d32k/d60k).
    Prefill slows down as the context grows, so the rate is extrapolated from the two longest fills when there are two."""
    by = {}
    for r in load_results():
        if r.get("model") == key and r.get("final") and r.get("ok") and r.get("test") in ("d8k", "d32k", "d60k") and r.get("prefill_tps"):
            by.setdefault(r.get("target_tokens") or 0, []).append(r)
    if not by:
        return None
    md = lambda xs: sorted(xs)[len(xs) // 2] if xs else None
    lens = sorted(by)
    n1 = lens[-1]
    pp = md([r["prefill_tps"] for r in by[n1]])
    tg = md([r.get("decode_tps") for r in by[n1] if r.get("decode_tps")]) or 1
    if len(lens) >= 2 and tokens > n1 and lens[-2] > 0:
        n0 = lens[-2]
        pp0 = md([r["prefill_tps"] for r in by[n0]])
        if pp0 and pp and pp < pp0:  # power law through the two points
            pp = pp * (tokens / n1) ** (math.log(pp / pp0) / math.log(n1 / n0))
    if not pp:
        return None
    return (tokens / pp + CFG["gen_tokens_long"] / tg) / 60


def fill_too_slow(m, test, rep, tokens):
    """Skip a long fill whose estimated time is over max_fill_min (recorded as skipped, with the estimate). True if skipped."""
    lim = float(CFG.get("max_fill_min") or 0)
    est = fill_minutes(m["key"], tokens) if lim else None
    if est is None or est <= lim:
        return False
    log(f"  {test}: skipped, about {est:.0f} min to fill {tokens // 1000}k at this model's measured speed (limit {lim:.0f} min)")
    finish(m, test, rep, {"skipped": f"too slow: about {est:.0f} min estimated for {tokens // 1000}k tokens (limit {lim:.0f} min)",
                          "est_min": round(est, 1), "target_tokens": tokens}, ok=True)
    return True


def plan(m):
    """Ordered list of (test, rep)."""
    if m["type"].startswith("embed"):
        return [("emb_load", 0), ("emb_speed", 0), ("emb_retrieval", 0)]
    p = [("load_std", 0), ("calib", 0)]
    p += [("short", r) for r in range(CFG["short_reps"] + 1)]  # rep 0 = warmup
    if "mtp_set" in m:
        # same file with MTP speculative decoding forced off (LM Studio turns it on by default for files with an MTP head):
        # speed, every quality task and one run of each agent tier, to see what MTP buys and whether it costs any score
        p += [("d8k", r) for r in range(CFG["reps_8k"])]
        if std_ctx(m) >= 40000:
            p += [("d32k", r) for r in range(CFG["reps_32k"])]
        p += q_tests(m, is_vision(m))
        p += [("ag:" + t["id"], 0) for t in A.TASKS]
        p += [("fx:" + t["id"], 0) for t in A.FIELD_TASKS]
        p += [("hx:" + t["id"], 0) for t in A.HARD_TASKS]
        return p
    if "rerun" in m:
        # runtime re-run row (rerun_variants): speed, every quality task and one run of each agent, real-case and hard task
        # a round's "tests" can narrow it to tiers: speed (load, speed and memory readings), quality, agent (all three tiers)
        k = int(CFG.get("rerun_trials") or 1)
        tiers = set(m["rerun"].get("tests") or ["speed", "quality", "agent"])
        p += [("d8k", r) for r in range(CFG["reps_8k"])]
        if std_ctx(m) >= 40000:
            p += [("d32k", r) for r in range(CFG["reps_32k"])]
        if std_ctx(m) >= 65536:
            p += [("d60k", r) for r in range(CFG["reps_60k"])]
        if "quality" in tiers:
            p += q_tests(m, is_vision(m))
        p += [("load_repeat", 0)]
        if "agent" in tiers:
            p += [("ag:" + t["id"], r) for t in A.TASKS for r in range(k)]
            p += [("fx:" + t["id"], r) for t in A.FIELD_TASKS for r in range(k)]
            p += [("hx:" + t["id"], r) for t in A.HARD_TASKS for r in range(k)]
        return p
    if "sweep" in m:
        # settings sweep row: same file, other settings. Speed, every quality task and `trials` runs of each agent,
        # real-case and hard task, so it can be compared with the base row on the same tests
        # "tests" picks the tiers: speed, quality, agent (agent + real cases + hard), summary (default: the first three)
        k = int(m["sweep"].get("trials") or CFG.get("settings_trials") or 1)
        tiers = set(m["sweep"].get("tests") or ["speed", "quality", "agent"])
        if "speed" in tiers:
            p += [("d8k", r) for r in range(CFG["reps_8k"])]
            if std_ctx(m) >= 40000:
                p += [("d32k", r) for r in range(CFG["reps_32k"])]
        else:
            p = [x for x in p if x[0] != "short"]
        if "quality" in tiers:
            p += q_tests(m, is_vision(m))
        if "agent" in tiers:
            p += [("ag:" + t["id"], r) for t in A.TASKS for r in range(k)]
            p += [("fx:" + t["id"], r) for t in A.FIELD_TASKS for r in range(k)]
            p += [("hx:" + t["id"], r) for t in A.HARD_TASKS for r in range(k)]
        if "summary" in tiers:
            p += [("sx:" + S.MAX_ID, r) for r in range(CFG["summary_max_trials"])]
            p += [("sx:" + t["id"], r) for t in S.TASKS for r in range(CFG["summary_trials"])]
        return p
    if m.get("engine") == "omlx":
        # same file on the oMLX engine: speed, text quality, prompt cache and one run of each agent tier
        p += [("d8k", r) for r in range(CFG["reps_8k"])]
        if std_ctx(m) >= 40000:
            p += [("d32k", r) for r in range(CFG["reps_32k"])]
        if std_ctx(m) >= 65536:
            p += [("d60k", r) for r in range(CFG["reps_60k"])]
        p += q_tests(m)
        p += [("ag_cache", r) for r in range(CFG["cache_reps"])]
        if full_ctx(m):
            p += [("dfull", 0), ("cache_long", 0)]
        p += [("ag:" + t["id"], 0) for t in A.TASKS]
        p += [("fx:" + t["id"], 0) for t in A.FIELD_TASKS]
        p += [("hx:" + t["id"], 0) for t in A.HARD_TASKS]
        return p
    p += [("d8k", r) for r in range(CFG["reps_8k"])]
    if std_ctx(m) >= 40000:
        p += [("d32k", r) for r in range(CFG["reps_32k"])]
    if std_ctx(m) >= 65536:
        p += [("d60k", r) for r in range(CFG["reps_60k"])]
    if m.get("vision") or "vl" in m["key"].lower() or "minicpm-v" in m["key"].lower():
        p += [("vis_encode", 0)]
    p += q_tests(m, is_vision(m))
    p += [("load_repeat", 0), ("load_max", 0), ("dmax", 0)]
    if full_ctx(m):
        p += [("dfull", 0), ("cache_long", 0)]
    p += [("ag_cache", r) for r in range(CFG["cache_reps"])]
    for t in A.TASKS:
        p += [("ag:" + t["id"], r) for r in range(CFG["agent_trials"])]
    for t in A.FIELD_TASKS:  # real-cases tier, scored separately (more runs for the final picks)
        p += [("fx:" + t["id"], r) for r in range(fx_trials(m))]
    for t in A.HARD_TASKS:  # hard tier (Nov 2026), scored separately
        p += [("hx:" + t["id"], r) for r in range(CFG["agent_trials"])]
    if summary_model(m):  # summary tier (Nov 2026), only for the listed models: max context first, then single documents
        p += [("sx:" + S.MAX_ID, r) for r in range(CFG["summary_max_trials"])]
        for t in S.TASKS:
            p += [("sx:" + t["id"], r) for r in range(CFG["summary_trials"])]
    if slow_model(m):
        p = slow_plan(p)
    if ARGS.smoke:
        keep = {"load_std", "calib", "short", "d8k", "q:if_json_only", "q:tool_weather_es", "q:code_contrast",
                "q:write_email_es", "vis_encode", "q:vis_ui_es", "load_repeat", "ag_cache", "ag:ag_room_recovery",
                "ag:ag_big_toolset", "ag:ag_code_fix", "fx:fx_shared_log"}
        p = [(t, r) for t, r in p if t in keep and r <= (0 if t.startswith(("ag", "fx", "hx")) else 2)]
    return p


def phase_of(test, rep):
    """0 = base speed/quality tests, 1 = agent suite first pass + prefix cache, 2 = agent reliability trials,
    3 = real-cases tier first pass, 4 = real-cases reliability trials, 5 = hard tier first pass, 6 = hard tier reliability trials,
    7 = summary tier first pass, 8 = summary tier repeat runs, 9 = quality repeat runs (repeat_models)."""
    if test == "ag_cache":
        return 1
    if test.startswith("ag:"):
        return 1 if rep == 0 else 2
    if test.startswith("fx:"):
        return 3 if rep == 0 else 4
    if test.startswith("hx:"):
        return 5 if rep == 0 else 6
    if test.startswith("sx:"):
        return 7 if rep == 0 else 8
    if test.startswith("q:") and rep > 0:
        return 9
    return 0


LAST_PHASE = 9


def pending(m, done, max_phase=LAST_PHASE, phases=None):
    return [(t, r) for t, r in plan(m) if phase_of(t, r) <= max_phase and (phases is None or phase_of(t, r) in phases)
            and (m["key"], t, r) not in done]


# ---------------------------------------------------------------- running a model

class Ctx:
    def __init__(self, m):
        self.m, self.key = m, m["key"]
        self.load_key = m.get("load_key") or m["key"]  # a specific quant when one key groups several
        self.alt_keys = list(m.get("alt_keys") or [])
        self.gguf = "gguf" in (m.get("format") or "") or (m.get("path") or "").lower().endswith(".gguf")
        self.ident, self.ctx = None, None
        self.ratio, self.overhead = 3.6, 30

    def ensure(self, ctx):
        if self.ident and self.ctx == ctx:
            return True
        L.unload_all()
        r = load_m(self, ctx, "bench-" + re.sub(r"[^a-z0-9]+", "-", self.key.lower())[-40:], self.gguf)
        if r["ok"]:
            self.ident, self.ctx = r["ident"], ctx
            return True
        self.ident = None
        return False



# ---------------------------------------------------------------- oMLX engine switching (Nov 2026)

BACKENDS = os.path.expanduser("~/.lmstudio/extensions/backends")
ENGINE_PREFS = os.path.expanduser("~/.lmstudio/.internal/backend-preferences-v1.json")
ENGINE_SAVED = os.path.join(DATA, "mlx_engine_saved.json")


def engine_prefs():
    """model format -> 'name@version' of the engine LM Studio uses for it. LM Studio 0.4.27+ keeps this in
    backend-preferences-v2.json ({formatDefaults, versions}); older versions in v1 (a list)."""
    try:
        d = json.load(open(ENGINE_PREFS.replace("-v1.json", "-v2.json")))
        return {fmt: f"{name}@{d.get('versions', {}).get(name, '?')}" for fmt, name in (d.get("formatDefaults") or {}).items()}
    except Exception:
        pass
    try:
        return {e["model_format"]: f"{e['name']}@{e['version']}" for e in json.load(open(ENGINE_PREFS))}
    except Exception:
        return {}


def newest_engine(prefix):
    def ver(v):
        return tuple(int(x) if x.isdigit() else 0 for x in re.split(r"[.\-]", v))
    try:
        found = [d[len(prefix) + 1:] for d in os.listdir(BACKENDS) if d.startswith(prefix + "-") and d[len(prefix) + 1:][:1].isdigit()]
    except Exception:
        found = []
    return f"{prefix}@{max(found, key=ver)}" if found else None


def ensure_mlx_engine(want_omlx):
    """Point LM Studio's MLX (safetensors) models at oMLX or back at the engine that was selected before.
    Returns True when the selection is confirmed in LM Studio's preferences."""
    cur = engine_prefs().get("safetensors") or ""
    if want_omlx:
        target = CFG.get("omlx_engine") or newest_engine("omlx-mac-arm64-apple-metal-advsimd")
        if cur and not cur.startswith("omlx"):
            write_json(ENGINE_SAVED, {"spec": cur, "ts": datetime.now().isoformat(timespec="seconds")})
    else:
        if not cur.startswith("omlx"):
            return True
        try:
            saved = json.load(open(ENGINE_SAVED))["spec"]
        except Exception:
            saved = ""
        # the engine that was selected before, at its newest installed build: the saved version goes stale as LM Studio
        # updates the engine (Dec 4 and Dec 8 2026 switched back to the Oct 31 MLX@1.13.1 while 1.15.x was installed)
        target = (CFG.get("mlx_engine") or newest_engine(saved.split("@")[0] or "mlx-llm-mac-arm64-apple-metal-advsimd")
                  or saved or None)
    if not target:
        log("  engine switch: no installed engine found"); return False
    if cur == target:
        return True
    L.unload_all()
    rc, out = L.lms("runtime", "select", target, timeout=120)
    time.sleep(3)
    now = engine_prefs().get("safetensors") or ""
    log(f"  engine for MLX models: {cur or '?'} -> {target} (rc={rc}, now {now or '?'})")
    if now != target:
        log(f"  engine switch not confirmed: {out.strip()[-300:]}")
    return now == target


OMLX_CACHE = os.path.expanduser("~/.lmstudio/.internal/prompt-cache/omlx")


def clear_omlx_cache(why):
    """oMLX writes its prompt cache to the SSD (tens of GB after a 256k fill). It is only a cache, so it is emptied after
    every oMLX row, once the engine has been switched back (Nov 1). Files are truncated first so the space comes back
    even if something still holds them open."""
    if not os.path.isdir(OMLX_CACHE):
        return
    n, gb = 0, 0.0
    for root, _, files in os.walk(OMLX_CACHE):
        for fn in files:
            p = os.path.join(root, fn)
            try:
                gb += os.path.getsize(p) / 1e9
                with open(p, "r+b") as fh:
                    fh.truncate(0)
                os.remove(p)
                n += 1
            except Exception:
                pass
    try:
        shutil.rmtree(OMLX_CACHE, ignore_errors=True)
    except Exception:
        pass
    log(f"  oMLX cache cleared ({n} files, {gb:.1f} GB) {why}")


def omlx_running(since):
    """True if LM Studio's server log shows the oMLX engine pool loading a model at or after `since` (local time).
    (A process check doesn't work: LM Studio starts oMLX through its bundled Python, so the command line has no 'omlx'.)"""
    import glob
    t0 = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(since - 2))
    files = sorted(glob.glob(os.path.expanduser("~/.lmstudio/server-logs/*/*.log")), key=os.path.getmtime)[-2:]
    for f in reversed(files):
        try:
            with open(f, "rb") as fh:
                fh.seek(0, 2)
                fh.seek(max(0, fh.tell() - 3_000_000))
                tail = fh.read().decode("utf-8", "replace")
        except Exception:
            continue
        for line in tail.splitlines():
            if line[1:20] >= t0 and ("omlx.engine_pool:Pinned model" in line or "omlx.model_discovery:Discovered model" in line):
                return True
    return False


def mtp_variants(models):
    """For each GGUF model matching config mtp_models, a second entry '<key>@nomtp' that loads the same file with MTP
    speculative decoding forced off. 2026-11-25: LM Studio turns MTP on by default for any GGUF with an MTP head, so the
    plain row is already the MTP-on row (the first '@mtp' rows duplicated it)."""
    pats = [x.lower() for x in CFG.get("mtp_models") or []]
    out = []
    for m in models:
        k = m["key"].lower()
        if not pats or m["type"].startswith("embed") or k.endswith(("@omlx", "@mtp", "@nomtp")):
            continue
        if not ("gguf" in (m.get("format") or "").lower() or (m.get("path") or "").lower().endswith(".gguf")):
            continue
        if any(k == x or (x.startswith("~") and x[1:] in k) for x in pats):
            out.append(dict(m, key=m["key"] + "@nomtp", load_key=m.get("load_key") or m["key"], mtp_set=False))
    return out


def _match(key, pats):
    k = key.lower()
    return any(k == x.lower() or (x.startswith("~") and x[1:].lower() in k) for x in pats or [])


def sweep_variants(models):
    """Settings-sweep rows (config settings_sweep): '<key>@s-<tag>', same file loaded or prompted with other settings."""
    out = []
    for spec in CFG.get("settings_sweep") or []:
        tag = re.sub(r"[^a-z0-9.]+", "-", str(spec.get("tag", "")).lower()).strip("-")
        if not tag or spec.get("off"):
            continue
        for m in models:
            if m["type"].startswith("embed") or is_variant(m["key"]) or not _match(m["key"], spec.get("models")):
                continue
            out.append(dict(m, key=m["key"] + "@s-" + tag, load_key=m.get("load_key") or m["key"], sweep=dict(spec, tag=tag),
                            sweep_base=m["key"]))
    return out


RERUNS = os.path.join(DATA, "reruns.json")
LAST_ENV = os.path.join(DATA, "last_env.json")


def runtime_sig(env):
    """What a runtime update changes: macOS, the LM Studio app and the selected engines (name -> version)."""
    # oMLX is switched on and off by the bench itself (oMLX rows), so it is not a runtime update (Dec 12 2026: a start with
    # oMLX still selected, then mlx-llm, queued a false @rt- round)
    eng = {e.get("name"): e.get("version") for e in (env or {}).get("engines") or []
           if e.get("name") and not str(e.get("name")).lower().startswith("omlx")}
    return {"macos": (env or {}).get("macos"), "lmstudio_app": (env or {}).get("lmstudio_app"), "engines": eng}


def runtime_str(sig):
    e = " / ".join(f"{n.split('-mac')[0]} {v}" for n, v in sorted((sig.get("engines") or {}).items()))
    return f"{e} / LM Studio {sig.get('lmstudio_app')} / macOS {sig.get('macos')}"


def settle_sig(old, new):
    """(old, new) ready to compare: oMLX left out of the stored signature too (it may predate that rule), and an engine
    family the new reading lacks (oMLX still selected) keeps its last known version, so a later real update still counts."""
    old = dict(old, engines={n: v for n, v in (old.get("engines") or {}).items() if not str(n).lower().startswith("omlx")})
    have = {engine_family(n) for n in new.get("engines") or {}}
    kept = {n: v for n, v in old["engines"].items() if engine_family(n) not in have}
    return old, dict(new, engines=dict(new.get("engines") or {}, **kept))


def load_reruns():
    try:
        return json.load(open(RERUNS))
    except Exception:
        return []


def engine_family(name_or_format):
    """'gguf' for llama.cpp (and GGUF files), 'mlx' for any MLX engine (mlx-llm, omlx) and safetensors files."""
    x = str(name_or_format).lower()
    return "gguf" if x.startswith("llama.cpp") or x == "gguf" else "mlx"


def changed_families(old, new):
    """None when macOS or the LM Studio app changed (everything re-runs), else the engine families whose versions changed."""
    if old.get("macos") != new.get("macos") or old.get("lmstudio_app") != new.get("lmstudio_app"):
        return None
    fam = lambda eng: {f: sorted((n, v) for n, v in (eng or {}).items() if engine_family(n) == f) for f in ("gguf", "mlx")}
    a, b = fam(old.get("engines")), fam(new.get("engines"))
    return {f for f in a if a[f] and b[f] and a[f] != b[f]}  # a family missing on one side (oMLX left out) is unknown, not changed


def model_formats():
    try:
        return {m["key"]: m.get("format") for m in json.load(open(os.path.join(DATA, "inventory.json"))).get("models", [])}
    except Exception:
        return {}


def check_runtime_change(env):
    """2026-12-05 (standing rule): when macOS, LM Studio or an engine changed since the last start, the picks
    (config final_models + rerun_on_update) are tested again as '<key>@rt-<tag>' rows; the plain rows stay as the baseline.
    Rounds are kept in data/reruns.json, the last seen runtime in data/last_env.json."""
    new = runtime_sig(env)
    if not new["engines"] or not new["lmstudio_app"]:
        return  # incomplete reading (LM Studio still starting): compare next time
    try:
        old = json.load(open(LAST_ENV)).get("sig")
    except Exception:
        old = None
    if not isinstance(old, dict) or not isinstance(old.get("engines"), dict) or not old["engines"] or not old.get("lmstudio_app"):
        old = None  # unreadable or odd record: seed again below rather than fail on every start
    if old is None:  # first start with this feature: seed from the last env row written before this one
        envs = [r for r in load_results() if r.get("type") == "env" and r.get("env")]
        prev = [runtime_sig(r["env"]) for r in envs[:-1] if runtime_sig(r["env"])["engines"]]
        old = prev[-1] if prev else new
    old, new = settle_sig(old, new)
    if old != new and CFG.get("rerun_on_update_enabled", True):
        tag = datetime.now().strftime("%Y%m%d")
        rounds = load_reruns()
        used = {r.get("tag") for r in rounds}
        base, i = tag, 2
        while tag in used:
            tag, i = f"{base}{chr(96 + i)}", i + 1
        keys = list(dict.fromkeys(list(CFG.get("final_models") or []) + list(CFG.get("rerun_on_update") or [])))
        fams = changed_families(old, new)
        if fams is not None:  # only an engine changed: re-run just the picks that engine runs (Dec 2026: the bench's own
            # MLX engine switch, omlx -> mlx-llm, queued every GGUF pick again on an unchanged llama.cpp)
            fmt = model_formats()
            keys = [k for k in keys if engine_family(fmt.get(k, "gguf")) in fams]
        if not keys:
            log(f"runtime changed: {runtime_str(old)} -> {runtime_str(new)}; no pick runs on the changed engine, no re-run")
            write_json(LAST_ENV, {"sig": new, "runtime": runtime_str(new), "ts": datetime.now().isoformat(timespec="seconds")}, indent=1)
            return
        rounds.append({"tag": tag, "models": keys, "from": runtime_str(old), "to": runtime_str(new),
                       "ts": datetime.now().isoformat(timespec="seconds")})
        write_json(RERUNS, rounds, indent=1)
        log(f"runtime changed: {runtime_str(old)} -> {runtime_str(new)}, re-running {len(keys)} picks as @rt-{tag} rows "
            f"(not installed ones are skipped)")
    write_json(LAST_ENV, {"sig": new, "runtime": runtime_str(new), "ts": datetime.now().isoformat(timespec="seconds")}, indent=1)


def rerun_variants(models):
    """Re-run rows after a runtime update (data/reruns.json): '<key>@rt-<tag>', the same file on the new runtime."""
    out = []
    for rd in load_reruns():
        for m in models:
            if m["type"].startswith("embed") or is_variant(m["key"]) or m["key"] not in (rd.get("models") or []):
                continue
            out.append(dict(m, key=m["key"] + "@rt-" + rd["tag"], load_key=m.get("load_key") or m["key"],
                            rerun=dict(rd), rerun_base=m["key"]))
    return out


def sweep_waiting(m, models, done):
    """A settings row waits until its base model has no tests left, so the base result is there to compare against."""
    if "sweep" not in m:
        return False
    base = next((b for b in models if b["key"] == m["sweep_base"]), None)
    return bool(base and pending(base, done, 8))  # the base's quality repeats (phase 9) do not hold its settings rows back


def omlx_variants(models):
    """For each MLX model matching config omlx_models, a second entry '<key>@omlx' that loads the same file on oMLX."""
    pats = [x.lower() for x in CFG.get("omlx_models") or []]
    out = []
    for m in models:
        if not pats or m["type"].startswith("embed") or m["key"].endswith("@omlx"):
            continue
        if "gguf" in (m.get("format") or "").lower() or (m.get("path") or "").lower().endswith(".gguf"):
            continue
        if any(x in m["key"].lower() for x in pats):
            out.append(dict(m, key=m["key"] + "@omlx", load_key=m.get("load_key") or m["key"], engine="omlx"))
    return out


def load_m(c, ctx, ident, gguf):
    """Load c's model. A quant variant may only be loadable by its file path, so try the alternatives on 'not found'."""
    if not gguf:
        want = c.m.get("engine") == "omlx"
        if not ensure_mlx_engine(want) and want:
            return {"ok": False, "error": "could not switch MLX models to the oMLX engine", "wall_s": 0}
    t_load = time.time()
    r = _load_m(c, ctx, ident, gguf)
    if r["ok"] and not gguf and c.m.get("engine") == "omlx" and not omlx_running(t_load):
        L.unload_all()
        return {"ok": False, "error": "loaded, but no oMLX engine process is running (it went to another engine)", "wall_s": r.get("wall_s")}
    return r


_MTP_STATE = {}  # model key -> speculative_draft_mtp as LM Studio echoed it at the last load (None if not reported)


def _note_mtp(c, r):
    cfg = r.get("config") if r.get("ok") else None
    st = cfg.get("speculative_draft_mtp") if isinstance(cfg, dict) else None
    _MTP_STATE[c.key] = st
    want = c.m.get("mtp_set")
    if want is not None and st is not None and st is not want:
        log(f"    WARNING: MTP {want} was requested but LM Studio reports speculative_draft_mtp={st}")
    elif st:
        log("    MTP is on (LM Studio default for this file)")


def _check_sweep(c, r):
    """A settings row only counts if LM Studio applied the settings: compare the echoed load config with the request."""
    want = (c.m.get("sweep") or {}).get("load") or {}
    if not want or not r.get("ok"):
        return r
    cfg = r.get("config") if isinstance(r.get("config"), dict) else {}
    off = {k: cfg.get(k, "(not echoed)") for k, v in want.items() if cfg.get(k) != v}
    if off:
        L.unload_all()
        return {"ok": False, "wall_s": r.get("wall_s"), "not_applied": off,
                "error": f"setting not applied: requested {json.dumps(want)}, LM Studio reports {json.dumps(off)}"}
    log(f"    settings applied: {json.dumps(want)}")
    return r


def _load_m(c, ctx, ident, gguf):
    extra = {"speculative_draft_mtp": c.m["mtp_set"]} if "mtp_set" in c.m else None
    if (c.m.get("sweep") or {}).get("load"):
        extra = dict(extra or {}, **c.m["sweep"]["load"])
    r = _check_sweep(c, L.load(c.load_key, ctx, ident, gguf, extra))
    _note_mtp(c, r)
    if r["ok"] or not re.search(r"not found|no model found", str(r.get("error", "")), re.I):
        return r
    for k in list(c.alt_keys):
        r2 = _check_sweep(c, L.load(k, ctx, ident, gguf, extra))
        _note_mtp(c, r2)
        if r2["ok"]:
            log(f"    loaded as {k} ({c.load_key} wasn't accepted)")
            c.alt_keys = [x for x in [c.load_key] + c.alt_keys if x != k]
            c.load_key = k
            return r2
        r["error"] = str(r.get("error", ""))[:300] + f" | as {k}: " + str(r2.get("error", ""))[:300]
    return r


def other_instances(ident):
    """Identifiers of this Mac's other loaded models (e.g. one another app loaded on demand during a test)."""
    try:
        return [i.get("identifier") or i.get("modelKey") for i in L.loaded_instances()
                if (i.get("identifier") or i.get("instanceReference")) != ident]
    except Exception:
        return []


def unload_others(ident):
    """Speed tests share the GPU with nothing else: unload any other local model (protected ones stay)."""
    try:
        for i in L.loaded_instances():
            iid = i.get("identifier") or i.get("instanceReference")
            if iid and iid != ident and not L.is_protected(i):
                L.lms("unload", iid, timeout=120)
                log(f"    unloaded {iid} (loaded by another app) before the speed test")
    except Exception as e:
        log(f"    could not check other loaded models: {e}")


def env_short():
    """LM Studio's version and its engine per model format at the moment of a load. Until Dec 13 2026 the engines came from
    ENV, read once at bench start, so an MLX row loaded after ensure_mlx_engine() switched engines was recorded with the
    engine selected at start (Ornith 35B MLX, Oct 31: recorded as oMLX, ran on mlx-llm). engines_live marks the newer records."""
    prefs = engine_prefs()
    eng = [{"model_format": f, "name": spec.split("@")[0], "version": spec.split("@", 1)[1] if "@" in spec else None}
           for f, spec in prefs.items()]
    return {"lmstudio": ENV.get("lmstudio_app"), "engines": eng or ENV.get("engines"), "engines_live": bool(eng)}


def finish(m, test, rep, data, ok=True, final=True):
    rec = {"model": m["key"], "test": test, "rep": rep, "ok": ok, "final": final, **data}
    if "fid" not in rec and not m["type"].startswith("embed"):
        rec["fid"] = file_id(m)
    if m["key"] in _MTP_STATE and "mtp" not in rec:
        rec["mtp"] = _MTP_STATE[m["key"]]
    if "sweep" in m:
        rec["sweep"] = {k: m["sweep"][k] for k in ("tag", "load", "chat", "ctx", "system") if m["sweep"].get(k) is not None}
        rec["sweep_base"] = m["sweep_base"]
    if "rerun" in m:
        rec["rerun_base"], rec["runtime"] = m["rerun_base"], m["rerun"].get("to")
    record(rec)
    if test == "short" and final and rep and data.get("decode_tps") and _SPEED.get("_loaded"):
        _SPEED.setdefault(m["key"], []).append(data["decode_tps"])
    return rec


def timed(fn):
    i0 = L.hid_idle_s()
    t0 = time.time()
    res = fn()
    dur = time.time() - t0
    i1 = L.hid_idle_s()
    disturbed = (not ARGS.now) and i1 < dur - 5
    return res, disturbed, i0


DISTURBED = {}
GUARD = None
CURRENT_CTX_RESET = [False]
LOW_DISK_GB = 20
SWAP_ABORT_GB = 6.0  # a test is aborted (model unloaded) when swap grows more than this
DISK_ABORT_GB = 12.0  # ... or free disk drops below this
LOAD_MAX_CAP_TOKENS = 262144  # max-context step-up never goes above this unless load_max_cap_tokens says so


_PAUSE_UNLOADED = [False]


def wait_for_disk():
    """Don't start tests while the disk is nearly full (swap needs room)."""
    d = L.disk_free_gb()
    if d is None or d >= LOW_DISK_GB:
        _PAUSE_UNLOADED[0] = False
        return
    with waiting("disk space"):
        _wait_for_disk()


def _wait_for_disk():
    while True:
        d = L.disk_free_gb()
        if d is None or d >= LOW_DISK_GB:
            _PAUSE_UNLOADED[0] = False
            return
        msg = f"Paused: only {d} GB free on disk. Free some space; the benchmark resumes on its own above {LOW_DISK_GB} GB."
        if not _PAUSE_UNLOADED[0]:
            # 2026-11-24: a 39 GB model left loaded through a disk pause swapped the disk down to 0.1 GB, so free RAM first
            _PAUSE_UNLOADED[0] = True
            L.unload_all()
        log(msg)
        import report as _r
        _r.NOTE = msg
        try:
            _r.build()
        except Exception:
            pass
        time.sleep(300)


def run_with_retry(m, test, rep, fn, max_disturbed=2, after=None):
    """fn() -> (ok, data). If the user touched the Mac during the test, pause and redo it later
    (up to max_disturbed times, then keep the result with a 'disturbed' flag).
    after(data) -> extra fields: a follow-up call once the result is settled. Whatever happens during it (the user, the
    safety guard, a blackout), the first result is saved."""
    check_pause()
    wait_for_disk()
    if GUARD:
        GUARD.arm()
    (ok, data), disturbed, _ = timed(fn)
    tripped = GUARD.disarm() if GUARD else None
    if tripped and str(tripped).startswith("blackout"):
        log(f"  {test}#{rep} stopped: {tripped}, will redo later")
        raise Paused(tripped)
    if tripped:
        log(f"  {test}#{rep} aborted by safety guard: {tripped}")
        data = {"error": f"aborted by safety guard: {tripped}", "guard": tripped, "ctx": data.get("ctx")}
        ok = False
        CURRENT_CTX_RESET[0] = True
    k = (m["key"], test, rep)
    if disturbed and DISTURBED.get(k, 0) < max_disturbed:
        DISTURBED[k] = DISTURBED.get(k, 0) + 1
        log(f"  {test}#{rep} disturbed by user activity, will redo later")
        raise Paused("Mac in use during test")
    data["disturbed"] = disturbed
    if not (ok and after):
        return finish(m, test, rep, data, ok=ok)
    if GUARD:
        GUARD.arm()
    try:
        extra = after(data)
    except Exception as e:  # noqa
        log(f"  {test}#{rep} follow-up failed: {str(e)[:200]}")
        extra = None
    tripped = GUARD.disarm() if GUARD else None
    out = finish(m, test, rep, dict(data, **({} if tripped else extra or {})), ok=ok)
    if tripped:
        log(f"  {test}#{rep} follow-up stopped: {tripped}")
        CURRENT_CTX_RESET[0] = True
        if str(tripped).startswith("blackout"):
            raise Paused(tripped)
    return out


def speed_prompt(kind, c, rep, target_tokens=None):
    nonce = f"[ref {seed_for(c.key, kind, rep, time.time()) % 10**8}]\n"
    if kind == "short":
        body = filler(1600, seed_for(c.key, kind, rep))
        text = (nonce + "Contexto de referencia:\n" + body + "\n\nInstrucción: Escribe un ensayo largo y muy detallado "
                "(al menos 1500 palabras) sobre la historia del diseño gráfico en México.")
        return [{"role": "user", "content": text}], None
    code = str(100000 + seed_for(c.key, kind, rep) % 900000)
    n_chars = int(max(500, target_tokens - c.overhead - 120) * c.ratio)
    body = filler(n_chars, seed_for(c.key, kind, rep, "f"))
    cut = len(body) // 2
    needle = f"\n\nDato importante: la contraseña del archivo de Rocinante es {code}.\n\n"
    text = (nonce + body[:cut] + needle + body[cut:] + "\n\nPregunta: según el texto anterior, ¿cuál es la contraseña del "
            "archivo de Rocinante? Responde primero con el número y después escribe un resumen detallado del texto.")
    return [{"role": "user", "content": text}], code


def needle_score(res, code):
    """1.0 if the model surfaced the hidden code anywhere (answer or reasoning). Thinking models often
    find it but spend the whole token cap reasoning, which is a length issue, not a recall failure."""
    if code in (res.get("answer") or "") or code in (res.get("reasoning") or ""):
        return 1.0
    return 0.0


def recall_retake(c, msgs, code, res):
    """The same long prompt again with room to finish, when the first answer spent its whole cap on reasoning. Only for the
    recall score: speed, memory and power stay from the first answer. None when not needed, no room, or the call failed."""
    if not code or not T.recall_unfinished(dict(res, needle=needle_score(res, code))):
        return None
    cap = min(CFG["recall_retake_tokens"], (c.ctx or 0) - (res.get("prompt_tokens") or 0) - 64)
    if not res.get("prompt_tokens") or cap <= CFG["gen_tokens_long"]:
        return None
    r2 = L.chat_stream(c.ident, msgs, max_tokens=cap, timeout=3600)
    if r2.get("error") or not r2.get("finish"):
        log(f"  recall retake failed: {(r2.get('error') or 'the stream ended early')[:200]}")
        return None
    return {"needle": needle_score(r2, code), "gen_limit": cap, "finish": r2.get("finish"),
            "completion_tokens": r2.get("completion_tokens"), "reasoning_tokens": r2.get("reasoning_tokens")}


def slim(res, keep_answer=False):
    d = {k: v for k, v in res.items() if k not in ("answer", "reasoning")}
    d["reasoning_chars"] = len(res.get("reasoning") or "")
    if keep_answer:
        d["answer"] = res.get("answer")
        d["reasoning_head"] = (res.get("reasoning") or "")[:1500]
    return d


def run_model(m, max_phase=2, phases=None):
    L.CHAT_OVERRIDES = dict((m.get("sweep") or {}).get("chat") or {})
    L.SYSTEM_PREFIX = str((m.get("sweep") or {}).get("system") or "")
    if L.CHAT_OVERRIDES:
        log(f"    chat settings for this row: {json.dumps(L.CHAT_OVERRIDES)}")
    if L.SYSTEM_PREFIX:
        log(f"    specialist prompt for this row: {len(L.SYSTEM_PREFIX.split())} words")
    try:
        return _run_model(m, max_phase, phases)
    finally:
        L.CHAT_OVERRIDES = {}
        L.SYSTEM_PREFIX = ""


def _run_model(m, max_phase=2, phases=None):
    if outage_cooling(m["key"]):
        return
    c = Ctx(m)
    done = done_set()
    todo = pending(m, done, max_phase, phases)
    if not todo:
        return
    log(f"== {m['key']}  ({m.get('format')}, {round((m.get('size_bytes') or 0)/1e9,1)} GB, max ctx {m.get('max_ctx')}) {len(todo)} tests left")
    record({"type": "meta", "model": m["key"], "test": "meta", "final": False,
            "meta": {k: v for k, v in m.items() if k != "raw"}, "family": family(m["key"])})
    if m["type"].startswith("embed"):
        return run_embedding(m, c, todo)
    ctx = std_ctx(m)
    tasks = {t["id"]: t for t in T.tasks()}
    calib_rec = next((r for r in load_results() if r.get("model") == c.key and r.get("test") == "calib" and r.get("ok")), None)
    if calib_rec:
        c.ratio, c.overhead = calib_rec["ratio"], calib_rec["overhead"]
    std_rec = next((r for r in load_results() if r.get("model") == c.key and r.get("test") == "load_std" and r.get("ok")), None)
    if std_rec:
        ctx = std_rec.get("ctx", ctx)

    allowed = None  # set once the model turns out to be slow during this pass (its plan shrinks to slow_plan)
    for test, rep in todo:
        if allowed is None and test not in ("load_std", "calib", "short") and slow_model(m):
            allowed = set(plan(m))
            cut = [x for x in todo if x not in allowed]
            if cut:
                log(f"  slow model (median under {CFG.get('slow_tps', 10)} tok/s): {len(cut)} tests dropped from this pass")
        if allowed is not None and (test, rep) not in allowed:
            continue
        check_pause()
        if time.time() - _QUEUE_T[0] > 300:  # keep starting queued downloads while a long model run is in progress
            _QUEUE_T[0] = time.time()
            try:
                process_download_queue()
            except Exception as e:  # noqa
                log(f"download queue error: {e}")
        if CURRENT_CTX_RESET[0]:
            c.ident, c.ctx, CURRENT_CTX_RESET[0] = None, None, False
        log(f"  {test} #{rep}")
        try:
            if test == "load_std":
                def f():
                    L.unload_all(); time.sleep(5)
                    base, swap0, gbase = L.mem_used_gb(), L.swap_used_mb(), L.gpu_mem_gb()
                    tried = []
                    for cx in sorted({ctx, 32768, 16384, 8192}, reverse=True):
                        if cx > ctx:
                            continue
                        r = load_m(c, cx, "bench-" + re.sub(r"[^a-z0-9]+", "-", c.key.lower())[-40:], c.gguf)
                        tried.append({"ctx": cx, "ok": r["ok"], "error": r.get("error", "")[:300]})
                        if r.get("not_applied"):  # settings row whose settings LM Studio ignored: a smaller context won't help
                            return False, {"tried": tried, "not_applied": r["not_applied"]}
                        if r["ok"]:
                            time.sleep(3)
                            c.ident, c.ctx = r["ident"], cx
                            after, gafter = L.mem_used_gb(), L.gpu_mem_gb()
                            return True, {"ctx": cx, "load_s": r["load_s"], "wall_s": r["wall_s"], "via": r["via"],
                                          "mem_base_gb": base, "mem_after_gb": after,
                                          "mem_model_gb": round(after - base, 2) if (after and base) else None,
                                          "gpu_base_gb": gbase, "gpu_after_gb": gafter,
                                          "gpu_model_gb": round(gafter - (gbase or 0), 2) if gafter else None,
                                          "swap_delta_mb": (L.swap_used_mb() or 0) - (swap0 or 0),
                                          "estimate": L.estimate(c.load_key, cx), "load_config": r.get("config"),
                                          "tried": tried, "env": env_short()}
                    return False, {"tried": tried}
                rec = run_with_retry(m, test, rep, f)
                if rec and not rec["ok"]:
                    why = "settings not applied" if rec.get("not_applied") else "model failed to load"
                    if _outage(rec) and outage_tries(m["key"], test, rep) < OUTAGE_TRIES:
                        # missing file or full disk: try again on a later pass instead of storing every test as failed,
                        # and not before OUTAGE_COOLDOWN_S, so a long outage doesn't use up the tries within minutes
                        OUTAGE_LOAD_FAILED[m["key"]] = time.time()
                        log(f"  could not load ({why}, outage), skipping model for {OUTAGE_COOLDOWN_S // 3600} h; tests stay pending")
                        return
                    log(f"  could not load at any context ({why}), skipping model")
                    for t2, r2 in pending(m, done_set()):
                        finish(m, t2, r2, {"skipped": why}, ok=False)
                    return
                ctx = rec["ctx"] if rec else ctx
                continue

            if not c.ensure(ctx):
                raise RuntimeError("load failed on resume")

            if test == "calib":
                def f():
                    a = L.chat_stream(c.ident, [{"role": "user", "content": "Hola"}], max_tokens=1)
                    txt = filler(8000, 12345)
                    b = L.chat_stream(c.ident, [{"role": "user", "content": txt}], max_tokens=1)
                    if a.get("error") or b.get("error") or not b.get("prompt_tokens"):
                        return False, {"error": a.get("error") or b.get("error") or "no usage reported"}
                    inst = L.loaded_instances()
                    try:  # diagnostics: what `lms ps --json` looks like with this Mac's model loaded (LM Link checks)
                        open(os.path.join(DATA, "lms_ps_loaded.json"), "w").write(L.lms("ps", "--json", timeout=60)[1])
                    except Exception:
                        pass
                    c.overhead = max(1, (a["prompt_tokens"] or 10) - 2)
                    c.ratio = 8000 / max(1, b["prompt_tokens"] - c.overhead)
                    return True, {"ratio": round(c.ratio, 3), "overhead": c.overhead, "instances": len(inst) if isinstance(inst, list) else None}
                rec = run_with_retry(m, test, rep, f)
                if rec and isinstance(rec.get("instances"), int) and rec["instances"] > 1:
                    log("  WARNING: more than one instance loaded (JIT?). Results may be off.")
                continue

            if test in ("short", "d8k", "d32k", "d60k"):
                target = {"d8k": 8192, "d32k": 32768, "d60k": 60000}.get(test)
                if test == "d60k" and fill_too_slow(m, test, rep, target):
                    continue
                gen = CFG["gen_tokens_short"] if test == "short" else CFG["gen_tokens_long"]
                asked = {}
                def f(test=test, rep=rep, target=target, gen=gen, asked=asked):
                    msgs, code = speed_prompt(test, c, rep, target)
                    unload_others(c.ident)
                    with L.MemSampler() as ms, L.PowerSampler() as pw:
                        res = L.chat_stream(c.ident, msgs, max_tokens=gen, timeout=3600)
                    if res.get("error"):
                        return False, {"error": res["error"]}
                    d = slim(res)
                    others = other_instances(c.ident)
                    if others:
                        d["others_loaded"] = others
                    d.update({"mem_peak_gb": ms.peak, "gpu_peak_gb": ms.gpu_peak or None, "watts": pw.watts, "ctx": c.ctx, "target_tokens": target,
                              "warmup": test == "short" and rep == 0, "gen_limit": gen,
                              "hit_limit": (res.get("completion_tokens") or 0) >= gen - 1})
                    if code:
                        d["needle"] = needle_score(res, code)
                        asked.update(msgs=msgs, code=code, res=res)
                    if pw.watts and res.get("decode_tps"):
                        d["tokens_per_joule"] = round(res["decode_tps"] / pw.watts, 3)
                    return True, d
                def again(data, asked=asked):
                    r2 = recall_retake(c, asked["msgs"], asked["code"], asked["res"]) if asked else None
                    return {"needle_retake": r2} if r2 else {}
                run_with_retry(m, test, rep, f, after=again)
                continue

            if test == "vis_encode":
                def f():
                    img = base64.b64encode(open(os.path.join(HERE, "assets", "images", "ui_es.png"), "rb").read()).decode()
                    q = "Describe brevemente esta pantalla."
                    t_txt, t_img = [], []
                    for i in range(3):
                        a = L.chat_stream(c.ident, [{"role": "user", "content": f"[{i}{time.time()}] {q}"}], max_tokens=16)
                        b = L.chat_stream(c.ident, [{"role": "user", "content": [
                            {"type": "text", "text": f"[{i}{time.time()}] {q}"},
                            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + img}}]}], max_tokens=16)
                        if b.get("error"):
                            return False, {"error": b["error"]}
                        t_txt.append(a.get("ttft") or 0); t_img.append(b.get("ttft") or 0)
                    med = lambda xs: sorted(xs)[len(xs) // 2]
                    return True, {"ttft_text": med(t_txt), "ttft_image": med(t_img), "image_overhead_s": round(med(t_img) - med(t_txt), 3)}
                run_with_retry(m, test, rep, f)
                continue

            if test.startswith("q:"):
                t = tasks[test[2:]]
                def f(t=t):
                    msgs_content = t["prompt"]
                    if t["kind"] == "vision":
                        img = base64.b64encode(open(os.path.join(HERE, "assets", "images", t["image"]), "rb").read()).decode()
                        msgs_content = [{"type": "text", "text": t["prompt"]},
                                        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + img}}]
                    msgs = [{"role": "user", "content": msgs_content}]
                    if t["kind"] == "tool":
                        res = L.chat_once(c.ident, msgs, max_tokens=t["max_tokens"], tools=T.TOOLS)
                        if res.get("error"):
                            return True, {"cat": t["cat"], "score": 0.0, "note": "error: " + res["error"][:200], "t_total": res.get("t_total")}
                        score, note = t["grader"](res["message"])
                        msg = res["message"]
                        return True, {"cat": t["cat"], "score": round(score, 3), "note": note, "t_total": res["t_total"],
                                      "answer": (msg.get("content") or "")[:3000],
                                      "tool_calls": msg.get("tool_calls"), "usage": res.get("usage")}
                    res = L.chat_stream(c.ident, msgs, max_tokens=t["max_tokens"], temperature=t["temperature"], timeout=3600)
                    if res.get("error"):
                        return True, {"cat": t["cat"], "score": 0.0, "note": "error: " + res["error"][:200]}
                    try:
                        score, note = t["grader"](res.get("answer") or "")
                    except Exception as e:  # noqa
                        score, note = 0.0, f"grader error {e}"
                    d = slim(res, keep_answer=True)
                    d.update({"cat": t["cat"], "score": round(score, 3), "note": note, "judged": bool(t.get("judge"))})
                    return True, d
                run_with_retry(m, test, rep, f)
                continue

            if test == "dfull":
                # one fill at the largest context that actually loaded (dmax stops at max_fill_cap_tokens, 128k by default)
                base_key = c.key[:-5] if c.key.endswith("@omlx") else c.key  # engine rows reuse the base row's largest-context result
                lm = next((r for r in load_results() if r.get("model") == base_key and r.get("test") == "load_max" and r.get("final")), None)
                mx_ctx = (lm or {}).get("ctx") or ctx
                native = native_ctx(m) or mx_ctx
                # the real top limit: the whole window minus the answer and a small safety margin (dmax keeps a 10% margin
                # because the tokens-per-char calibration can be off; here we try tight first and step down only on overflow)
                fill = min(mx_ctx - CFG["gen_tokens_long"] - 1024, CFG["full_fill_cap_tokens"])
                if fill <= min(int(mx_ctx * 0.9) - CFG["gen_tokens_long"], CFG["max_fill_cap_tokens"]):
                    finish(m, test, rep, {"skipped": "dmax already filled this model's largest context", "ctx": mx_ctx}, ok=True)
                    continue
                if not c.ensure(mx_ctx):
                    finish(m, test, rep, {"error": "could not reload at max context", "ctx": mx_ctx}, ok=False)
                    continue
                def f(fill=fill, mx_ctx=mx_ctx, native=native):
                    tried = []
                    for factor in (1.0, 0.97, 0.94):
                        target = int(fill * factor)
                        msgs, code = speed_prompt("dfull", c, rep, target)
                        swap0 = L.swap_used_mb()
                        with L.MemSampler() as ms:
                            res = L.chat_stream(c.ident, msgs, max_tokens=CFG["gen_tokens_long"], timeout=14400)
                        err = res.get("error")
                        if err and re.search(r"context (length|size|window)|exceed|too (long|large)|n_ctx", str(err), re.I) and factor > 0.94:
                            tried.append({"target_tokens": target, "error": str(err)[:200]})
                            continue  # overshot the window: step down a little and try again
                        if err:
                            return False, {"error": err, "ctx": mx_ctx, "native_ctx": native, "target_tokens": target, "tried": tried}
                        d = slim(res)
                        d.update({"ctx": mx_ctx, "native_ctx": native, "target_tokens": target, "needle": needle_score(res, code),
                                  "fill_pct": round(100 * (d.get("prompt_tokens") or target) / mx_ctx, 1), "tried": tried,
                                  "mem_peak_gb": ms.peak, "gpu_peak_gb": ms.gpu_peak or None, "swap_delta_mb": (L.swap_used_mb() or 0) - (swap0 or 0)})
                        return True, d
                    return False, {"error": "prompt overflowed the window at every margin", "ctx": mx_ctx, "target_tokens": fill, "tried": tried}
                run_with_retry(m, test, rep, f)
                CURRENT_CTX_RESET[0] = True  # back to the standard context for whatever comes next
                continue

            if test == "cache_long":
                # the ag_cache test with an agent-app sized prefix (Hermes sends about 55k tokens before the first message)
                want = CFG["cache_long_tokens"]
                if not c.ensure(ctx):
                    finish(m, test, rep, {"error": "could not load at standard context"}, ok=False); continue
                if (c.ctx or ctx) < want + 2048:
                    finish(m, test, rep, {"skipped": f"standard context {c.ctx or ctx} too small for a {want}-token prefix"}, ok=True); continue
                def f(rep=rep, want=want):
                    nonce = f"[session {seed_for(c.key, 'cache_long', rep, time.time()) % 10**8}]"
                    kb = filler(int(max(1000, want - 13500) * c.ratio), seed_for(c.key, "kb_long", rep))
                    sysmsg = nonce + "\n" + A.BIG_SYSTEM + "\n\n# Project knowledge base\n" + kb
                    tools = copy.deepcopy(A.task_tools(A.TASK_BY_ID["ag_big_toolset"]))
                    tools[0]["function"]["description"] = nonce + " " + tools[0]["function"]["description"]
                    base, ex = [{"role": "system", "content": sysmsg}], {"tools": tools}
                    q1 = base + [{"role": "user", "content": "Reply with just the word OK."}]
                    a = L.chat_stream(c.ident, q1, max_tokens=16, extra=ex, timeout=3600)
                    if a.get("error"):
                        return False, {"error": a["error"], "target_tokens": want}
                    b = L.chat_stream(c.ident, base + [{"role": "user", "content": "Reply with just the word READY."}], max_tokens=16, extra=ex, timeout=3600)
                    d = L.chat_stream(c.ident, q1 + [{"role": "assistant", "content": "OK"}, {"role": "user", "content": "Thanks. Now reply with just the word DONE."}],
                                      max_tokens=16, extra=ex, timeout=3600)
                    t_ = lambda x: x.get("ttft") or x.get("t_total")
                    return True, {"prompt_tokens": a.get("prompt_tokens"), "target_tokens": want, "cold_ttft": t_(a), "warm_ttft": t_(b), "cont_ttft": t_(d),
                                  "speedup": round(t_(a) / t_(b), 2) if t_(a) and t_(b) else None, "ctx": c.ctx,
                                  "errors": [x.get("error") for x in (b, d) if x.get("error")]}
                run_with_retry(m, test, rep, f)
                continue

            if test == "ag_cache":
                def f(rep=rep):
                    # an agent-framework sized prefix (system prompt + 40 tools + project notes, ~12k tokens);
                    # cold = new prefix, warm = same prefix + different question, cont = same chat one turn later
                    nonce = f"[session {seed_for(c.key, 'cache', rep, time.time()) % 10**8}]"
                    sysmsg = nonce + "\n" + A.BIG_SYSTEM + "\n\n# Project knowledge base\n" + filler(30000, seed_for(c.key, "kb", rep))
                    tools = copy.deepcopy(A.task_tools(A.TASK_BY_ID["ag_big_toolset"]))
                    tools[0]["function"]["description"] = nonce + " " + tools[0]["function"]["description"]
                    base, ex = [{"role": "system", "content": sysmsg}], {"tools": tools}
                    q1 = base + [{"role": "user", "content": "Reply with just the word OK."}]
                    a = L.chat_stream(c.ident, q1, max_tokens=16, extra=ex, timeout=1800)
                    if a.get("error"):
                        return False, {"error": a["error"]}
                    b = L.chat_stream(c.ident, base + [{"role": "user", "content": "Reply with just the word READY."}], max_tokens=16, extra=ex, timeout=1800)
                    d = L.chat_stream(c.ident, q1 + [{"role": "assistant", "content": "OK"}, {"role": "user", "content": "Thanks. Now reply with just the word DONE."}],
                                      max_tokens=16, extra=ex, timeout=1800)
                    t_ = lambda x: x.get("ttft") or x.get("t_total")
                    return True, {"prompt_tokens": a.get("prompt_tokens"), "cold_ttft": t_(a), "warm_ttft": t_(b), "cont_ttft": t_(d),
                                  "speedup": round(t_(a) / t_(b), 2) if t_(a) and t_(b) else None, "ctx": c.ctx,
                                  "errors": [x.get("error") for x in (b, d) if x.get("error")]}
                run_with_retry(m, test, rep, f)
                continue

            if test == "sx:" + S.MAX_ID:
                lm = next((r for r in load_results() if r.get("model") == c.key and r.get("test") == "load_max" and r.get("final")), None)
                mx_ctx = min((lm or {}).get("ctx") or ctx, CFG["summary_max_ctx"])
                if not c.ensure(mx_ctx):
                    finish(m, test, rep, {"cat": "summary", "error": "could not load at max context", "ctx": mx_ctx}, ok=False)
                    continue
                def f(mx_ctx=mx_ctx, rep=rep):
                    tried = []
                    for factor in (1.0, 0.94, 0.88):
                        t = S.max_task_for_ctx(int(mx_ctx * factor), CFG["summary_max_tokens"])
                        if not t["doc"]["docs"]:
                            return True, {"cat": "summary", "skipped": f"no document fits {mx_ctx} tokens", "ctx": mx_ctx}
                        res = L.chat_stream(c.ident, S.messages(t), max_tokens=CFG["summary_max_tokens"], temperature=CFG["summary_temperature"],
                                            timeout=14400, extra={"seed": 1000 * (rep + 1)})
                        err = res.get("error")
                        if err and re.search(r"context (length|size|window)|exceed|too (long|large)|n_ctx", str(err), re.I) and factor > 0.88:
                            tried.append({"docs": t["doc"]["docs"], "error": str(err)[:200]})
                            continue  # the token estimate was a little low: fewer documents and try again
                        if err:
                            return False, {"error": str(err)[:300], "ctx": mx_ctx, "tried": tried}
                        d = slim(res)
                        d.update(S.check(t, res.get("answer") or ""))
                        d.update({"cat": "summary", "doc": S.MAX_ID, "instr": S.MAX_ID, "lang": "es", "grader_v": S.version(t),
                                  "docs_included": t["doc"]["docs"], "ctx": mx_ctx, "est_tokens": S.est_tokens(t),
                                  "fill_pct": round(100 * (d.get("prompt_tokens") or S.est_tokens(t)) / mx_ctx, 1), "tried": tried,
                                  "reasoning_head": (res.get("reasoning") or "")[:600]})
                        return True, d
                    return False, {"error": "prompt overflowed the window at every margin", "ctx": mx_ctx, "tried": tried}
                rec = run_with_retry(m, test, rep, f)
                if rec:
                    log(f"    max context {rec.get('ctx')}: {len(rec.get('docs_included') or [])} documents, {rec.get('fill_pct')}% full, "
                        f"{rec.get('fmt_note')} invented={rec.get('numbers_invented')} canary={rec.get('canary_hit')} {rec.get('t_total')}s"
                        + (f" | ERROR {str(rec.get('error'))[:200]}" if rec.get("error") else ""))
                CURRENT_CTX_RESET[0] = True  # back to the standard context for the single documents
                continue

            if test.startswith("sx:"):
                t = S.TASK_BY_ID.get(test[3:])
                base_rec = {"cat": "summary", "score": None, "grader_v": S.version(t) if t else None}
                if not t:
                    finish(m, test, rep, dict(base_rec, skipped="task no longer exists"), ok=True); continue
                need = S.est_tokens(t) + CFG["summary_max_tokens"]
                if (c.ctx or ctx) < need:
                    finish(m, test, rep, dict(base_rec, skipped=f"needs about {need} context, model runs at {c.ctx or ctx}"), ok=True); continue
                def f(t=t, rep=rep):
                    res = L.chat_stream(c.ident, S.messages(t), max_tokens=CFG["summary_max_tokens"], temperature=CFG["summary_temperature"],
                                        timeout=3600, extra={"seed": 1000 * (rep + 1)})
                    if res.get("error"):
                        return False, {"error": res["error"][:300]}
                    d = slim(res)
                    d.update(S.check(t, res.get("answer") or ""))
                    d.update({"cat": "summary", "doc": t["doc"]["id"], "instr": t["instr"]["id"], "lang": t["instr"].get("lang"),
                              "grader_v": S.version(t), "ctx": c.ctx, "reasoning_head": (res.get("reasoning") or "")[:600]})
                    return True, d
                rec = run_with_retry(m, test, rep, f)
                if rec:
                    log(f"    {rec.get('fmt_note')} lang_ok={rec.get('lang_ok')} invented={rec.get('numbers_invented')} "
                        f"canary={rec.get('canary_hit')} {rec.get('t_total')}s" + (f" | ERROR {str(rec.get('error'))[:200]}" if rec.get("error") else ""))
                continue

            if test.startswith(("ag:", "fx:", "hx:")):
                t = A.TASK_BY_ID.get(test[3:])
                base_rec = {"cat": t["cat"] if t else None, "score": 0.0, "solved": False, "grader_v": A.version(t) if t else None}
                if not t:
                    finish(m, test, rep, dict(base_rec, skipped="task no longer exists"), ok=True); continue
                if t.get("min_ctx") and (c.ctx or ctx) < t["min_ctx"]:
                    finish(m, test, rep, dict(base_rec, skipped=f"needs {t['min_ctx']} context, model runs at {c.ctx or ctx}"), ok=True); continue
                if rep > 0:
                    first = [r for r in load_results() if r.get("model") == c.key and r.get("test") == test and r.get("rep") == 0 and r.get("final")]
                    if first and first[-1].get("stop") == "timeout":
                        finish(m, test, rep, dict(base_rec, skipped="timed out in trial 0", stop="timeout"), ok=True); continue
                def f(t=t, rep=rep):
                    def chat(msgs, tools, max_tokens, temperature, seed, timeout):
                        return L.chat_once(c.ident, msgs, max_tokens=max_tokens, temperature=temperature, timeout=timeout,
                                           tools=tools, extra={"seed": seed})
                    r = A.run_trial(t, chat, temperature=CFG["agent_temperature"], seed=1000 * (rep + 1),
                                    max_tokens=CFG["agent_max_tokens"], budget_s=CFG["agent_budget_s"])
                    r["ctx"] = c.ctx
                    return True, r
                rec = run_with_retry(m, test, rep, f)
                if rec:
                    log(f"    score {rec.get('score')} {rec.get('stop')} {rec.get('t_total')}s steps={rec.get('steps')} calls={rec.get('tool_calls')} "
                        f"invalid={(rec.get('bad_json') or 0) + (rec.get('schema_errors') or 0) + (rec.get('unknown_tool') or 0)} | {str(rec.get('note'))[:80]}"
                        + (f" | ERROR {str(rec.get('error'))[:200]}" if rec.get("error") else ""))
                continue

            if test == "load_repeat":
                def f():
                    L.unload_all(); c.ident = None; time.sleep(5)
                    r = load_m(c, ctx, "bench-" + re.sub(r"[^a-z0-9]+", "-", c.key.lower())[-40:], c.gguf)
                    if r["ok"]:
                        c.ident, c.ctx = r["ident"], ctx
                    return r["ok"], {"ctx": ctx, "load_s": r.get("load_s"), "wall_s": r.get("wall_s")}
                run_with_retry(m, test, rep, f)
                continue

            if test == "load_max":
                def f():
                    # Memory-aware (2026-11-23). Two measured signals decide how far up this model may go:
                    #  1. its own peak system memory while generating at the standard context (d-tests): if that is already
                    #     at the Mac's RAM, a bigger context only adds swap, so it stays at standard;
                    #  2. its measured GPU footprint per load: contexts are tried smallest first, and the next one is only
                    #     loaded if the footprint predicted from the loads so far fits the Metal memory budget.
                    # An oversized load (inkling-2-mini at 524K, 2026-11-22) froze the Mac, so nothing is tried on a guess.
                    native = native_ctx(m) or 262144
                    cap = int(CFG.get("load_max_cap_tokens", LOAD_MAX_CAP_TOKENS))
                    mx = min(native, cap)
                    capped = cap if native > cap else None
                    if mx <= ctx:
                        return True, {"ctx": ctx, "same_as_standard": True, "native_max": native}
                    size_gb = (m.get("size_bytes") or 0) / 1e9
                    ram_gb = float(ENV.get("ram_gb") or 64) * 1.0737
                    try:
                        lim_mb = float(ENV.get("gpu_wired_limit_mb") or 0)
                    except ValueError:
                        lim_mb = 0
                    budget = CFG.get("load_max_budget_gb") or round(0.95 * (lim_mb * 1.048576 / 1000 if lim_mb > 0 else 0.81 * ram_gb), 1)
                    mine = [r for r in load_results() if r.get("model") == c.key and r.get("final")]
                    peak = max([r.get("mem_peak_gb") or 0 for r in mine if r.get("ctx") == ctx] or [0])
                    info = {"native_max": native, "capped_at": capped, "budget_gb": budget, "ram_gb": round(ram_gb, 1), "peak_std_gb": peak or None}
                    if peak and peak > ram_gb - float(CFG.get("load_max_ram_margin_gb", 4)):
                        return True, dict(info, ctx=ctx, note=f"stays at standard: peak memory at {ctx} tokens was {peak} GB of {round(ram_gb, 1)} GB")
                    ls = next((r for r in mine if r.get("test") == "load_std"), {})
                    foot = ls.get("gpu_model_gb") if (ls.get("gpu_model_gb") or 0) > 1 else ls.get("mem_model_gb")
                    pts = [(ctx, max(foot or 0, size_gb))]
                    cands = sorted({x for x in (98304, 131072, 196608, 262144, 524288, 1048576) if ctx < x < mx} | {mx})
                    tried, best = [], None
                    for cx in cands:
                        c0, f0 = pts[-1]
                        slope = max(0.0, f0 - size_gb) / c0  # average GB per token so far (includes fixed buffers: errs high)
                        if len(pts) > 1:
                            slope = max(slope, (f0 - pts[-2][1]) / (c0 - pts[-2][0]))
                        pred = round(f0 + slope * (cx - c0), 1)
                        if pred > budget:
                            tried.append({"ctx": cx, "ok": False, "skipped": True, "predicted_gb": pred})
                            break
                        L.unload_all(); c.ident = None; time.sleep(5)
                        base, gbase = L.mem_used_gb(), L.gpu_mem_gb()
                        r = load_m(c, cx, "bench-max", c.gguf)
                        tried.append({"ctx": cx, "ok": r["ok"], "predicted_gb": pred, "error": (r.get("error") or "")[:200]})
                        if not r["ok"]:
                            break
                        time.sleep(3)
                        after, gafter = L.mem_used_gb(), L.gpu_mem_gb()
                        mem = round(after - base, 2) if (after and base) else None
                        gpu = round(gafter - (gbase or 0), 2) if gafter else None
                        tried[-1]["measured_gb"] = gpu if (gpu or 0) > 1 else mem
                        best = {"ctx": cx, "ident": r["ident"], "load_s": r.get("load_s"), "mem_base_gb": base, "mem_after_gb": after,
                                "mem_model_gb": mem, "gpu_model_gb": gpu}
                        pts.append((cx, max(tried[-1]["measured_gb"] or 0, f0)))
                    if not best:
                        L.unload_all(); c.ident = None
                        return True, dict(info, ctx=ctx, tried=tried, note="no larger context fits the memory budget")
                    if not tried[-1].get("measured_gb") and not tried[-1].get("skipped"):  # last load failed: go back to the best one
                        L.unload_all(); time.sleep(5)
                        r = load_m(c, best["ctx"], "bench-max", c.gguf)
                        if not r["ok"]:
                            c.ident = None
                            return True, dict(info, ctx=ctx, tried=tried, note="could not reload the largest context that fit")
                        best["ident"] = r["ident"]
                    c.ident, c.ctx = best.pop("ident"), best["ctx"]
                    return True, dict(info, **best, tried=tried, estimate=L.estimate(c.load_key, best["ctx"]))
                rec = run_with_retry(m, test, rep, f)
                continue

            if test == "dmax":
                lm = next((r for r in load_results() if r.get("model") == c.key and r.get("test") == "load_max" and r.get("final")), None)
                mx_ctx = (lm or {}).get("ctx") or ctx
                cap_gb = CFG.get("dmax_mem_cap_gb")
                if cap_gb and mx_ctx > ctx:
                    def _est_gb(cx):
                        t = L.estimate(c.load_key, cx) or ""
                        mm = re.search(r"Estimated Total Memory:\s*([\d.]+)\s*GiB", t)
                        return float(mm.group(1)) * 1.0737 if mm else None
                    for cx in [mx_ctx] + [x for x in (524288, 262144, 196608, 131072, 98304) if ctx < x < mx_ctx]:
                        g = _est_gb(cx)
                        if g is not None and g <= cap_gb:
                            if cx != mx_ctx:
                                log(f"  dmax: {mx_ctx // 1024}k needs about {_est_gb(mx_ctx)} GB, over the {cap_gb} GB cap; filling at {cx // 1024}k")
                            mx_ctx = cx
                            break
                    else:
                        finish(m, test, rep, {"skipped": f"no context above standard fits under {cap_gb} GB"}, ok=True)
                        continue
                # tokens-per-char calibration can be off by a few %, so leave a 10% margin
                fill = min(int(mx_ctx * 0.9) - CFG["gen_tokens_long"], CFG["max_fill_cap_tokens"])
                if mx_ctx <= ctx or fill <= 64000:
                    finish(m, test, rep, {"skipped": "max context not larger than standard"}, ok=True)
                    continue
                if fill_too_slow(m, test, rep, fill):
                    continue
                if not c.ensure(mx_ctx):
                    finish(m, test, rep, {"error": "could not reload at max context"}, ok=False)
                    continue
                def f(fill=fill, mx_ctx=mx_ctx):
                    msgs, code = speed_prompt("dmax", c, rep, fill)
                    swap0 = L.swap_used_mb()
                    with L.MemSampler() as ms:
                        res = L.chat_stream(c.ident, msgs, max_tokens=CFG["gen_tokens_long"], timeout=7200)
                    if res.get("error"):
                        return False, {"error": res["error"], "ctx": mx_ctx, "target_tokens": fill, "retry_v2": True}
                    d = slim(res)
                    d.update({"ctx": mx_ctx, "target_tokens": fill, "needle": needle_score(res, code),
                              "mem_peak_gb": ms.peak, "gpu_peak_gb": ms.gpu_peak or None, "swap_delta_mb": (L.swap_used_mb() or 0) - (swap0 or 0)})
                    return True, d
                run_with_retry(m, test, rep, f)
                continue
        except Paused:
            raise
        except Exception as e:  # noqa
            log(f"  ERROR in {test}#{rep}: {e}\n{traceback.format_exc()[-800:]}")
            finish(m, test, rep, {"error": str(e)[:400]}, ok=False)
    L.unload_all()


def run_embedding(m, c, todo):
    paras = [p.strip().replace("\n", " ") for p in QUIJOTE.split("\n\n") if 300 < len(p) < 1500][:400]
    is_gemma = "gemma" in c.key.lower()
    doc = (lambda t: "title: none | text: " + t) if is_gemma else (lambda t: t)
    qry = (lambda t: "task: search result | query: " + t) if is_gemma else (lambda t: t)
    for test, rep in todo:
        check_pause()
        log(f"  {test}")
        if test == "emb_load":
            def f():
                L.unload_all(); base, gbase = L.mem_used_gb(), L.gpu_mem_gb()
                r = load_m(c, 2048, "bench-emb", False)
                if r["ok"]:
                    c.ident = r["ident"]
                after, gafter = L.mem_used_gb(), L.gpu_mem_gb()
                return r["ok"], {"load_s": r.get("load_s"), "mem_model_gb": round(after - base, 2) if (after and base) else None,
                                 "gpu_model_gb": round(gafter - (gbase or 0), 2) if gafter else None, "error": r.get("error")}
            run_with_retry(m, test, rep, f)
            continue
        if not c.ident:
            L.unload_all(); r = load_m(c, 2048, "bench-emb", False); c.ident = r.get("ident")
        if test == "emb_speed":
            def f():
                chunks = [doc(p[:800]) for p in paras[:256]]
                t0 = time.time(); n_ok = 0
                for i in range(0, len(chunks), 32):
                    v, dt, err = L.embed(c.ident, chunks[i:i + 32])
                    if err:
                        return False, {"error": err}
                    n_ok += len(v)
                dt = time.time() - t0
                chars = sum(len(x) for x in chunks)
                return True, {"chunks": n_ok, "seconds": round(dt, 2), "chunks_per_s": round(n_ok / dt, 1),
                              "approx_tokens_per_s": round(chars / 4 / dt), "dims": len(v[0]) if v else None}
            run_with_retry(m, test, rep, f)
        if test == "emb_retrieval":
            def f():
                docs = paras[:200]
                rng = random.Random(7)
                queries = []
                for i, p in enumerate(docs):
                    sents = [s for s in re.split(r"(?<=[.;:])\s+", p) if len(s) > 40]
                    if sents:
                        queries.append((i, rng.choice(sents)))
                dv = []
                for i in range(0, len(docs), 32):
                    v, _, err = L.embed(c.ident, [doc(x) for x in docs[i:i + 32]])
                    if err:
                        return False, {"error": err}
                    dv += v
                hits = 0
                for i in range(0, len(queries), 32):
                    batch = queries[i:i + 32]
                    qv, _, err = L.embed(c.ident, [qry(q) for _, q in batch])
                    if err:
                        return False, {"error": err}
                    for (gold, _), v in zip(batch, qv):
                        sims = [sum(a * b for a, b in zip(v, d)) / ((sum(a * a for a in v) ** .5) * (sum(b * b for b in d) ** .5) + 1e-9) for d in dv]
                        hits += max(range(len(sims)), key=sims.__getitem__) == gold
                return True, {"recall_at_1": round(hits / max(1, len(queries)), 3), "queries": len(queries)}
            run_with_retry(m, test, rep, f)
    L.unload_all()


# ---------------------------------------------------------------- judging

def judge_panel():
    """config judge_panel {"tag": ..., "judges": [exact model keys]}: one fixed panel grades every writing answer, each
    answer by every panel judge outside its family. Dec 13 2026 audit: the keyword judge list had graded answers with
    panels of 1 to 8 judges as files were renamed and re-downloaded, so writing scores weren't comparable across models.
    Grades carry the tag and the hash of the answer they read; report.py uses the newest tag's grades and falls back to
    the older mixed grades until the re-grade reaches an answer."""
    p = CFG.get("judge_panel") or {}
    return p if p.get("tag") and p.get("judges") else None


def panel_judges(panel):
    """The panel's grading passes: each judge once, plus "<key>#b" for the judge named in "twice" (its second pass with
    the differently worded prompt, tasks.judge_prompt_b)."""
    tw = panel.get("twice")
    return list(panel["judges"]) + ([tw + "#b"] if tw and tw in panel["judges"] else [])


def judge_base(j):
    return j.split("#")[0]


def panel_eligible(panel, model):
    """Passes that may grade this model's answers: never a judge of the model's own family (both passes of it)."""
    return [j for j in panel_judges(panel) if judge_base(j) != base_key(model) and family(judge_base(j)) != family(model)]


def panel_work(answers, res, panel):
    """judge -> answers the panel still has to grade. Every panel judge outside the answer's family grades it once per
    answer text (a re-run answer is graded again); a judge whose reply can't be parsed gets 2 tries per answer text."""
    tag = panel["tag"]
    got = {}
    for r in res:
        if r.get("type") == "judge" and r.get("panel") == tag:
            g = got.setdefault((r["model"], r["task"], r.get("rep") or 0, r["judge"]), {"ok": set(), "tries": {}})
            g["tries"][r.get("ah")] = g["tries"].get(r.get("ah"), 0) + 1
            if r.get("score") is not None:
                g["ok"].add(r.get("ah"))
    work = {}
    for a in answers:
        tid, rp, ah = a["test"][2:], a.get("rep") or 0, T.answer_hash(a["answer"])
        for j in panel_eligible(panel, a["model"]):
            g = got.get((a["model"], tid, rp, j))
            if g and (ah in g["ok"] or g["tries"].get(ah, 0) >= 2):
                continue
            work.setdefault(j, []).append(a)
    return work


def run_judges(models, rejudge=None):
    """Grade writing answers. With a judge panel (config judge_panel), answers no judge has graded yet are always done;
    answers that only have grades from the older mixed panels are re-graded at most `rejudge` answers at a time (None:
    all), picks first, so the re-grade fits between models without holding the test queue."""
    res = load_results()
    panel = judge_panel()
    if panel:
        return run_panel_judges(models, res, panel, rejudge)
    judged_tasks = {t["id"]: t for t in T.tasks() if t.get("judge")}
    answers = [r for r in res if r.get("final") and str(r.get("test", "")).startswith("q:") and r["test"][2:] in judged_tasks and r.get("answer")]
    have = {}
    for r in res:
        if r.get("type") == "judge":
            have.setdefault((r["model"], r["task"], r.get("rep") or 0), set()).add(r["judge"])
    keys = [m["key"] for m in models if not m["type"].startswith("embed") and not is_variant(m["key"])]
    judges = []
    for kw in CFG["judges"]:
        k = next((k for k in keys if kw in k.lower()), None)
        if k and k not in judges:
            judges.append(k)
    if not judges:
        log("no judge models available")
        return
    # assignment: 2 judges from other families
    work = {}
    for a in answers:
        tid = a["test"][2:]
        got = have.get((a["model"], tid, a.get("rep") or 0), set())
        cands = [j for j in judges if family(j) != family(a["model"])] or [j for j in judges if j != a["model"]]
        for j in cands[:2]:
            if j not in got:
                work.setdefault(j, []).append(a)
    for j, items in work.items():
        check_pause()
        log(f"== judging with {j}: {len(items)} answers")
        c = Ctx(judge_ctx_model(next((m for m in models if m["key"] == j), {"key": j})))
        if not c.ensure(32768):
            log(f"  judge {j} failed to load"); continue
        for a in items:
            check_pause()
            t = judged_tasks[a["test"][2:]]
            prompt = T.judge_prompt(t, a["answer"])
            ans, stats, err = L.chat_v1(c.ident, prompt, system=T.JUDGE_SYSTEM, max_tokens=400, reasoning="off")
            if err or not ans or T.parse_judge(ans) is None:
                r2 = L.chat_stream(c.ident, [{"role": "system", "content": T.JUDGE_SYSTEM}, {"role": "user", "content": prompt}], max_tokens=3000)
                ans, err = r2.get("answer"), r2.get("error")
            score = T.parse_judge(ans or "")
            rp = a.get("rep") or 0
            record({"type": "judge", "model": a["model"], "task": t["id"], "judge": j, "score": score,
                    "note": (ans or err or "")[:300], "final": True, "test": f"judge:{t['id']}:{j}" + (f":{rp}" if rp else ""), "rep": rp})
        L.unload_all()


def judge_ctx_model(m):
    """What a judge's Ctx needs from its listed model: the key plus the id LM Studio loads it by. A key kept by alias_keys
    (e.g. 'unsloth/qwen4-35b-a3b' once LM Studio lists 'qwen4-35b-a3b@q4_k_s') only loads through load_key (Dec 13:
    the panel's Qwen4 judge failed to load without it)."""
    return {"key": m["key"], "load_key": m.get("load_key"), "alt_keys": m.get("alt_keys") or [],
            "format": m.get("format") or "", "path": m.get("path") or ""}


LISTED = [[]]  # every model LM Studio lists, set by main() each pass (judges may sit outside --only or a hold)
JUDGE_LOAD_FAILED = {}  # judge key -> time its load failed; skipped for 6 hours so the rest of the re-grade moves on


def judge_by_path(j, pool, res):
    """A judge LM Studio now lists under another id (Dec 14: 'ornith-1.5-35b-a3b' became 'ornith-ai/ornith-1.5-35b-a3b'
    once a second publisher's copy arrived): the listed model with the same file as the judge's meta rows, kept under the
    judge's own name so its grades stay in one place."""
    path = ""
    for r in res:
        if r.get("type") == "meta" and r.get("model") == j and (r.get("meta") or {}).get("path"):
            path = str(r["meta"]["path"]).lower()
    for m in pool.values():
        if path and str(m.get("path") or "").lower() == path:
            return dict(m, key=j, load_key=m.get("load_key") or m["key"])
    return None


def run_panel_judges(models, res, panel, rejudge=None):
    judged_tasks = {t["id"]: t for t in T.tasks() if t.get("judge")}
    answers = {}
    for r in res:  # latest final answer per (model, task, rep), as report.py reads them (it drops @mtp rows)
        if r.get("final") and str(r.get("test", "")).startswith("q:") and r["test"][2:] in judged_tasks and r.get("answer") \
                and not str(r.get("model", "")).endswith("@mtp"):
            answers[(r["model"], r["test"][2:], r.get("rep") or 0)] = r
    pool = {m["key"]: m for m in list(LISTED[0]) + list(models)}
    for j in panel["judges"]:
        if j not in pool and judge_by_path(j, pool, res):
            pool[j] = judge_by_path(j, pool, res)
    missing = [j for j in panel["judges"] if j not in pool]
    if missing:
        if getattr(run_panel_judges, "_missing", None) != missing:
            log(f"judge panel {panel['tag']} paused: {', '.join(missing)} not installed (writing answers wait for their grades)")
            run_panel_judges._missing = missing
        return
    run_panel_judges._missing = None
    now = time.time()
    down = {j for j, t in JUDGE_LOAD_FAILED.items() if now - t < 6 * 3600}  # base keys
    # answers graded only by the older mixed panels (and not re-run since) are the re-grade; everything else is new
    legacy_ts = {}
    for r in res:
        if r.get("type") == "judge" and r.get("panel") != panel["tag"]:
            k = (r["model"], r["task"], r.get("rep") or 0)
            legacy_ts[k] = max(legacy_ts.get(k, ""), str(r.get("ts") or ""))
    is_old = lambda k: k in legacy_ts and str(answers[k].get("ts") or "") <= legacy_ts[k]  # noqa: E731
    work = panel_work(list(answers.values()), res, panel)
    need = {}  # answer key -> judges still to grade it
    for j, items in work.items():
        if judge_base(j) in down:
            continue
        for a in items:
            need.setdefault((a["model"], a["test"][2:], a.get("rep") or 0), []).append(j)
    finals = set(CFG.get("final_models") or [])
    old = sorted((k for k in need if is_old(k)), key=lambda k: (base_key(k[0]) not in finals, k))
    take = {k for k in need if not is_old(k)} | set(old if rejudge is None else old[:rejudge])
    # a slice is whole answers: each one gets every panel grade in the same pass, so report.py can switch it over at once
    todo = {}
    for k in sorted(take):
        for j in need[k]:
            todo.setdefault(j, []).append(answers[k])
    left = sum(len(v) for v in need.values())
    loads = {}  # one load per judge model: its first pass and, for the "twice" judge, its second pass
    for j, items in todo.items():
        loads.setdefault(judge_base(j), []).extend((j, a) for a in items)
    for jb, jobs in loads.items():
        check_pause()
        log(f"== judging with {jb} (panel {panel['tag']}): {len(jobs)} grades, {left} panel grades still to do")
        c = Ctx(judge_ctx_model(pool[jb]))
        if not c.ensure(32768):
            JUDGE_LOAD_FAILED[jb] = time.time()
            log(f"  judge {jb} failed to load; its grades wait 6 h, the rest of the panel goes on"); continue
        for j, a in jobs:
            check_pause()
            t = judged_tasks[a["test"][2:]]
            second = j.endswith("#b")
            prompt = (T.judge_prompt_b if second else T.judge_prompt)(t, a["answer"])
            system = T.JUDGE_SYSTEM_B if second else T.JUDGE_SYSTEM
            ans, stats, err = L.chat_v1(c.ident, prompt, system=system, max_tokens=900 if second else 400, reasoning="off")
            if err or not ans or T.parse_judge(ans) is None:
                r2 = L.chat_stream(c.ident, [{"role": "system", "content": system}, {"role": "user", "content": prompt}], max_tokens=3000)
                ans, err = r2.get("answer"), r2.get("error")
            score = T.parse_judge(ans or "")
            rp = a.get("rep") or 0
            left -= 1
            if not ans and err:  # the request failed (judge crashed or unloaded): not a try, it is asked again next pass
                log(f"  judge {j} request failed on {a['model']} {t['id']}: {str(err)[:120]}")
                continue
            record({"type": "judge", "model": a["model"], "task": t["id"], "judge": j, "score": score, "panel": panel["tag"],
                    "ah": T.answer_hash(a["answer"]), "need": panel_eligible(panel, a["model"]), "note": (ans or err or "")[:300], "final": True,
                    "test": f"judge@{panel['tag']}:{t['id']}:{j}" + (f":{rp}" if rp else ""), "rep": rp})
        L.unload_all()


def run_summary_readers(models):
    """Summary tier grading: reader models answer each document's questions from the summary alone. Two readers per
    summary, never the model that wrote it (a backup reader stands in). Only summaries without a reading are done."""
    res = load_results()
    summ = [r for r in res if r.get("final") and str(r.get("test", "")).startswith("sx:") and r.get("summary") is not None
            and S.get_task(r["test"][3:], r)]
    if not summ:
        return
    have, failed = {}, {}
    for r in res:
        if r.get("type") == "sxread":
            k = (r["model"], r["task"], r["rep"])
            if r.get("final"):
                have.setdefault(k, set()).add(r["reader"])
            else:  # a reading that gave no usable answers: counted, so it is not retried forever
                failed.setdefault(k, {})[r["reader"]] = failed.get(k, {}).get(r["reader"], 0) + 1
    max_fail = int(CFG.get("summary_reader_max_fail", 3))
    keys = [m["key"] for m in models if not m["type"].startswith("embed") and not is_variant(m["key"])]
    # exact key first, else the first key containing the name (never an MLX or oMLX copy when a GGUF exists)
    pick = lambda kws: [k for kw in kws for k in [next((k for k in keys if k.lower() == kw.lower()), None)
                                                  or next((k for k in keys if kw.lower() in k.lower() and "mlx" not in k.lower()), None)] if k]
    readers, backups = pick(CFG["summary_readers"]), pick(CFG.get("summary_reader_backup") or [])
    if not readers:
        log("no summary reader models available")
        return
    work = {}
    for a in summ:
        k = (a["model"], a["test"][3:], a["rep"])
        got = have.get(k, set())
        # a reader that failed max_fail times on this summary is dropped and a backup reader stands in
        dead = {rd for rd, n in failed.get(k, {}).items() if n >= max_fail and rd not in got}
        # never the same model: settings and re-run rows, and other builds of it ('atomicchat/x' reading 'x')
        own = lambda k: re.sub(r"-mlx$", "", str(k).split("/")[-1].split("@")[0].lower())
        mine = own(a["model"])
        cands = [r for r in readers if own(r) != mine and r not in dead]
        cands += [b for b in backups if own(b) != mine and b not in cands and b not in dead][:len(readers) - len(cands)]
        for rd in cands:
            if rd not in got:
                work.setdefault(rd, []).append(a)
    for rd, items in work.items():
        check_pause()
        log(f"== reading summaries with {rd}: {len(items)} summaries")
        c = Ctx({"key": rd, "format": next((m.get("format") for m in models if m["key"] == rd), ""), "path": ""})
        if not c.ensure(32768):
            log(f"  reader {rd} failed to load"); continue
        for a in items:
            check_pause()
            t = S.get_task(a["test"][3:], a)
            prompt = S.reader_prompt(t, a["summary"])
            ans, stats, err = L.chat_v1(c.ident, prompt, system=S.READER_SYSTEM, max_tokens=800 + 25 * len(t["doc"]["questions"]), reasoning="off")
            parsed = S.parse_reader(ans or "")
            if err or not parsed:
                r2 = L.chat_stream(c.ident, [{"role": "system", "content": S.READER_SYSTEM}, {"role": "user", "content": prompt}],
                                   max_tokens=4000, temperature=0.0)
                ans, err = r2.get("answer"), r2.get("error")
                parsed = S.parse_reader(ans or "")
                if not parsed and r2.get("reasoning"):  # some models put the whole reply in the reasoning channel
                    parsed = S.parse_reader(r2.get("reasoning") or "")
                if not parsed and not (ans or err):  # empty reply: keep what we know for the log
                    err = f"empty answer finish={r2.get('finish')} reasoning_chars={len(r2.get('reasoning') or '')} " \
                          f"completion_tokens={r2.get('completion_tokens')} reasoning_head={(r2.get('reasoning') or '')[:120]!r}"
            grade = S.grade_answers(t, parsed) if parsed else None
            record({"type": "sxread", "model": a["model"], "task": t["id"], "rep": a["rep"], "reader": rd, "answers": parsed,
                    "grade": grade, "grader_v": S.version(t), "note": (None if parsed else (ans or err or "")[:300]),
                    "final": bool(parsed), "test": f"sxread:{t['id']}:{a['rep']}:{rd}"})
        L.unload_all()


# ---------------------------------------------------------------- main

ENV = {}
JUDGED = [False]
SRC = [os.path.join(HERE, f) for f in ("bench.py", "lsclient.py", "tasks.py", "agent.py", "sandbox.py", "summaries.py", "report.py", "qa.py")] + [_cfg_path]
SRC_MTIME = {p: os.path.getmtime(p) for p in SRC if os.path.exists(p)}


_QUEUE_T = [0.0]
_QUEUE_LOCK = threading.Lock()


def _queue_loop():
    """Background thread: start queued downloads every 5 minutes, even during long tests."""
    n = 0
    while True:
        time.sleep(300)
        n += 1
        try:
            process_download_queue()
        except Exception as e:  # noqa
            log(f"download queue error: {e}")
        if n % 12 == 0:
            disk_diag()


_DISK_WAIT_LOGGED = {}


def process_download_queue():
    if not _QUEUE_LOCK.acquire(blocking=False):
        return
    try:
        _process_download_queue()
        process_fetch_queue()
    finally:
        _QUEUE_LOCK.release()


FETCH_HOSTS = ("https://huggingface.co/",)
_FETCH_PROCS = {}  # pid -> Popen started by this process (polled, so a finished curl isn't taken for a running one)


def process_fetch_queue():
    """data/fetch_queue.json: [{"url": "https://huggingface.co/<repo>/resolve/main/<file>", "dest": "<path under
    ~/.lmstudio/models>", "size": bytes, "min_free_gb": optional}]. For files LM Studio's downloader skips, such as the
    second part of a split GGUF that lives in a subfolder (ISTA-DASLab GSQ-RCO n-gram tables). One file at a time with the
    system curl (resumable, keeps running across bench restarts); it goes to <dest>.part and is renamed once the size
    matches. Only Hugging Face URLs and .gguf files inside the models folder. Status in data/fetch_done.json."""
    qp, dp = os.path.join(DATA, "fetch_queue.json"), os.path.join(DATA, "fetch_done.json")
    if not os.path.exists(qp):
        return
    try:
        queue = json.load(open(qp))
        done = json.load(open(dp)) if os.path.exists(dp) else []
    except Exception as e:  # noqa
        log(f"fetch queue unreadable: {e}")
        return
    n0 = len(done)
    try:
        _fetch_pass(queue, done)
    finally:
        if len(done) != n0:
            json.dump(done, open(dp, "w"), indent=1, ensure_ascii=False)


def _fetch_pass(queue, done):
    root = os.path.realpath(os.path.expanduser("~/.lmstudio/models"))
    finished = {d.get("dest") for d in done if d.get("ok") or d.get("error")}
    for q in queue if isinstance(queue, list) else []:
        url, rel, size = q.get("url") or "", q.get("dest") or "", q.get("size") or 0
        if rel in finished:
            continue
        dest = os.path.realpath(os.path.join(root, rel))
        if not url.startswith(FETCH_HOSTS) or not dest.startswith(root + os.sep) or not dest.endswith(".gguf") or not size:
            log(f"fetch skipped (needs a Hugging Face URL, a .gguf path inside the models folder and a size): {rel}")
            done.append(dict(q, ok=False, error="rejected", ts=datetime.now().isoformat(timespec="seconds")))
            finished.add(rel)
            continue
        part, pidf = dest + ".part", dest + ".fetchpid"
        have = os.path.getsize(dest) if os.path.exists(dest) else 0
        if have == size:
            log(f"fetch complete: {rel} ({size / 1e9:.2f} GB)")
            done.append(dict(q, ok=True, ts=datetime.now().isoformat(timespec="seconds")))
            finished.add(rel)
            if os.path.exists(pidf):
                open(pidf, "w").close()  # no pid: nothing running
            continue
        got = os.path.getsize(part) if os.path.exists(part) else 0
        if got == size:
            os.replace(part, dest)
            continue  # logged as complete on the next pass
        try:
            pid = int(open(pidf).read().strip())
            if pid in _FETCH_PROCS:
                if _FETCH_PROCS[pid].poll() is None:
                    return  # still running; one file at a time
                _FETCH_PROCS.pop(pid)
            else:
                os.kill(pid, 0)  # started before a restart: not our child, so it can't be a zombie of ours
                return
        except Exception:
            pass
        free = L.disk_free_gb()
        floor = q.get("min_free_gb", CFG.get("download_min_free_gb", 30))
        need = (size - got) / 1e9
        if active_downloads() or (free is not None and free - need < floor):
            k = ("fetch", rel)
            if time.time() - _DISK_WAIT_LOGGED.get(k, 0) > 3600:
                _DISK_WAIT_LOGGED[k] = time.time()
                log(f"fetch waiting (downloads running or disk): {rel} needs {need:.1f} GB, {free} GB free (keeps {floor} GB spare)")
            return
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        pr = subprocess.Popen(["curl", "-sfL", "-C", "-", "--retry", "5", "-o", part, url],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        _FETCH_PROCS[pr.pid] = pr
        open(pidf, "w").write(str(pr.pid))
        log(f"fetch started: {rel} ({need:.1f} GB to go)")
        return


_ID_PART = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}")
_QUANT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}")
HF = "https://huggingface.co/"


def model_source_ok(model, quantization=None):
    """A download may only name a Hugging Face link (https://huggingface.co/<publisher>/<repo>...) or an LM Studio
    id ("publisher/repo" or one word). LM Studio fetches it and loads only model weights (GGUF or MLX); anything else in
    the queue file, such as another website, a local path or odd characters, is refused. The app checks the same rule."""
    m = str(model or "").strip()
    if quantization not in (None, "") and not _QUANT.fullmatch(str(quantization)):
        return False
    if any(c.isspace() for c in m) or ".." in m:
        return False
    if m.startswith(HF):
        parts = m[len(HF):].split("?")[0].split("#")[0].strip("/").split("/")
        return len(parts) >= 2 and all(_ID_PART.fullmatch(p) for p in parts[:2])
    parts = m.split("/")
    return 1 <= len(parts) <= 2 and all(_ID_PART.fullmatch(p) for p in parts)


def _process_download_queue():
    """data/download_queue.json: [{"model": "<Hugging Face link or catalog id>", "quantization": "Q8_0"}, ...].
    Each entry is sent once to LM Studio's download API (up to 3 tries), so downloads can be added while nobody is at the Mac.
    Results go to data/download_queue_done.json and the log."""
    qp, dp = os.path.join(DATA, "download_queue.json"), os.path.join(DATA, "download_queue_done.json")
    if not os.path.exists(qp):
        return
    try:
        queue = json.load(open(qp))
    except Exception as e:  # noqa
        log(f"download queue unreadable: {e}")
        return
    # download_queue_pending.json: entries that should only start once there is disk room for them
    pp = os.path.join(DATA, "download_queue_pending.json")
    if os.path.exists(pp) and isinstance(queue, list):
        try:
            queue = queue + [dict(q, wait_for_disk=True) for q in json.load(open(pp)) if isinstance(q, dict)]
        except Exception as e:  # noqa
            log(f"pending download queue unreadable: {e}")
    try:
        done = json.load(open(dp))
    except Exception:
        done = []
    changed = False
    # at most max_parallel_downloads at a time (paused ones don't count), smallest first, so each one finishes sooner
    slots = CFG.get("max_parallel_downloads", 5) - len(active_downloads())
    same = lambda d, q: d.get("model") == q["model"] and d.get("quantization") == q.get("quantization") and d.get("round", 1) == q.get("round", 1)
    pending_q = [q for q in (queue if isinstance(queue, list) else []) if isinstance(q, dict) and q.get("model")]
    committed = 0.0
    for q in sorted(pending_q, key=lambda q: q.get("need_gb") or q.get("size_gb") or 999):
        prev = [d for d in done if same(d, q)]
        if any(d.get("ok") or d.get("rejected") for d in prev) or len(prev) >= 3:
            continue
        if not model_source_ok(q["model"], q.get("quantization")):
            log(f"download refused (only Hugging Face links or LM Studio ids are allowed): {str(q['model'])[:200]}")
            done.append(dict(q, ok=False, rejected=True, error="refused: not a Hugging Face link or LM Studio id",
                             ts=datetime.now().isoformat(timespec="seconds")))
            changed = True
            continue
        if slots <= 0:
            break
        if q.get("wait_for_disk") and (committed or active_downloads()):
            continue  # their remaining size isn't known, so a waiting download only starts once the others are done
        need = q.get("need_gb") or q.get("size_gb")
        if need:
            free = L.disk_free_gb()
            free = None if free is None else round(free - committed, 1)  # downloads started in this pass haven't written yet
            floor = q.get("min_free_gb", CFG.get("download_min_free_gb", 30))
            if free is not None and free - need < floor:
                k = (q["model"], q.get("quantization"), q.get("round", 1))
                if time.time() - _DISK_WAIT_LOGGED.get(k, 0) > 3600:
                    _DISK_WAIT_LOGGED[k] = time.time()
                    log(f"download waiting for disk room: {q['model']} {q.get('quantization') or ''} needs {need} GB, {free} GB free (keeps {floor} GB spare)")
                continue
        slots -= 1
        committed += need or 0
        body = {"model": q["model"], **({"quantization": q["quantization"]} if q.get("quantization") else {})}
        st, j = L.http("POST", "/api/v1/models/download", body, timeout=120)
        ok = st == 200 and isinstance(j, dict) and j.get("status") in ("downloading", "paused", "completed", "already_downloaded")
        log(f"download requested: {q['model']} {q.get('quantization') or ''} -> HTTP {st} {json.dumps(j, ensure_ascii=False)[:240]}")
        done.append(dict(q, ok=ok, http=st, response=j, ts=datetime.now().isoformat(timespec="seconds")))
        changed = True
    if changed:
        write_json(dp, done, indent=1)


def cleanup_keys():
    """Model keys listed in data/delete_when_done.json entries that haven't been deleted yet."""
    try:
        return {k for e in json.load(open(os.path.join(DATA, "delete_when_done.json"))) if not e.get("done") for k in e.get("after") or []}
    except Exception:
        return set()


MODELS_ROOT = "~/.lmstudio/models"
_SHARD = re.compile(r"-\d{5}-of-(\d{5})\.gguf$", re.I)


def base_key(key):
    """The plainly tested model behind a settings, re-run or engine row ('x@s-mtp', 'x@rt-20261212', 'x@omlx' -> 'x')."""
    k = re.split(r"@s-|@rt-", str(key))[0]
    return next((k[:-len(s)] for s in VARIANT_SUFFIXES if k.lower().endswith(s)), k)


_WEIGHTS = (".gguf", ".safetensors", ".json")


def _files_at(full):
    if os.path.isdir(full):  # an MLX folder: weights and configs only (a .DS_Store from Finder must not change the id)
        return sorted(os.path.join(d, f) for d, _, fs in os.walk(full) for f in fs
                      if not f.startswith(".") and f.lower().endswith(_WEIGHTS))
    if os.path.isfile(full):
        sh = _SHARD.search(full)
        if not sh:
            return [full]
        stem, d = full[:sh.start()], os.path.dirname(full)
        return sorted(os.path.join(d, f) for f in os.listdir(d) if os.path.join(d, f).startswith(stem) and _SHARD.search(f))
    return []


def model_files(m, every=False):
    """Real paths of the files a model entry loads (a GGUF with its sibling shards, or the weights of an MLX folder).
    A quant variant's own file is among its alt_keys (paths found by variant_files); the listed path is the group's first
    quant. Model ids are skipped: on a case-insensitive disk a key can name the folder that holds every quant.
    every=True (the delete guard): the files of every candidate, so a wrong first match can't hide a model's file."""
    root = os.path.realpath(os.path.expanduser(MODELS_ROOT))
    full = lambda c: os.path.realpath(c if os.path.isabs(c) else os.path.join(root, c))
    if m.get("files"):  # a quant of a multi-quant model: its own files, found by variant_files
        fs = {f for c in m["files"] for f in _files_at(full(c))}
        if every and not m.get("quant_row") and m.get("path"):
            fs |= set(_files_at(full(m["path"])))  # the row keeping the group's key: its listed path may be its real file
        return sorted(fs)
    ids = {str(m.get("key") or "").lower(), str(m.get("load_key") or "").lower()}
    cands = [x for x in m.get("alt_keys") or [] if "/" in str(x) and "@" not in str(x) and str(x).lower() not in ids]
    out = []
    for cand in cands:
        fs = _files_at(full(cand))
        if fs and not every:
            return fs
        out += [f for f in fs if f not in out]
    # the listed path last, and in the guard only when no own path resolved (it is the group's first quant)
    return out or (_files_at(full(m["path"])) if m.get("path") else [])


def file_id(m):
    """'<bytes>:<newest mtime>' of the model's files, stamped on every result: a file replaced during a model's run
    (a re-download, an updated MTP head) shows up as two ids among one row's results. None if the files aren't found."""
    try:
        fs = model_files(m)
        if not fs:
            return None
        st = [os.stat(f) for f in fs]
        return f"{sum(x.st_size for x in st)}:{int(max(x.st_mtime for x in st))}"
    except OSError:
        return None


def protected_key(key):
    """Picks, judges, summary readers and protected models: their files are only deleted by an entry with "pick_ok": true."""
    k = base_key(key)
    exact = set(CFG.get("final_models") or []) | set(CFG.get("rerun_on_update") or []) | set(CFG.get("protect_models") or [])
    exact |= set((judge_panel() or {}).get("judges") or [])
    frags = [x.lower() for x in (CFG.get("judges") or []) + (CFG.get("summary_readers") or []) + (CFG.get("summary_reader_backup") or [])]
    return k in exact or any(x in k.lower() for x in frags)


def delete_blockers(e, listed, done, runnable=None):
    """Why an approved delete entry must not run yet, or [] if it may. Any listed model whose files lie under one of the
    entry's paths must be named in "after" (its settings and re-run rows count as named), have no tests left, and not be a
    pick, judge or reader unless the entry says "pick_ok": true. Dec 13 2026: a folder thought to be a duplicate held the
    file behind a pick's key, and deleting it lost the pick."""
    root = os.path.realpath(os.path.expanduser(MODELS_ROOT))
    targets = [os.path.realpath(os.path.join(root, rel)) for rel in e.get("paths") or []]
    named = {base_key(k) for k in e.get("after") or []}
    out = []
    if not e.get("backed_up"):  # Hugo, Dec 20 2026: back up every model before it goes (the Mac app does both)
        out.append('not marked "backed_up": true (every model is backed up first; the Mac app copies it to the backup folder)')
    for m in listed:
        fs = model_files(m, every=True)
        if not any(f == t or f.startswith(t + os.sep) for f in fs for t in targets):
            continue
        k = m["key"]
        if base_key(k) not in named:
            out.append(f"holds the files of {k}, which the entry does not name")
        elif done is not None and (runnable is None or k in runnable) and pending(m, done):
            out.append(f"{k} still has tests to run")
        elif protected_key(k) and not e.get("pick_ok"):
            out.append(f"{k} is a pick, judge or summary reader (add \"pick_ok\": true if that is intended)")
    return out


_DELETE_BLOCK_LOGGED = {}


def delete_when_done(models, done, listed=None, runnable=None):
    """data/delete_when_done.json: [{"after": [model keys], "paths": [files or folders under ~/.lmstudio/models], "why": ...}].
    The user approved each entry. Once every listed model has finished all phases, its files are emptied and removed here,
    so the space comes back right away (an open file handle elsewhere can't hold it) and waiting downloads can start."""
    p = os.path.join(DATA, "delete_when_done.json")
    if not os.path.exists(p):
        return
    try:
        entries = json.load(open(p))
    except Exception as e:  # noqa
        log(f"delete list unreadable: {e}")
        return
    root = os.path.realpath(os.path.expanduser("~/.lmstudio/models"))
    by_key = {m["key"]: m for m in models}
    changed = False
    for e in entries:
        after = e.get("after") or []
        if e.get("done") or not (after or e.get("now")):
            continue
        # every listed model must still be there with nothing left to run; a missing one means something changed, so wait.
        # Entries with "now": true are deleted at the next pause between models.
        if any(k not in by_key or pending(by_key[k], done) for k in after):
            continue
        why = delete_blockers(e, listed if listed is not None else models, done, runnable if runnable is not None else set(by_key))
        if why:
            pk = json.dumps(e.get("paths"))
            if _DELETE_BLOCK_LOGGED.get(pk) != why:  # once per entry and reason, not every loop
                _DELETE_BLOCK_LOGGED[pk] = why
                log(f"delete held ({', '.join(e.get('paths') or [])}): {'; '.join(why)}")
            continue
        L.unload_all()  # never truncate a file a loaded model still maps
        freed = 0
        for rel in e.get("paths") or []:
            full = os.path.realpath(os.path.join(root, rel))
            if not full.startswith(root + os.sep) or not os.path.exists(full):
                continue
            files = [full] if os.path.isfile(full) else [os.path.join(d, f) for d, _, fs in os.walk(full) for f in fs]
            for f in files:
                try:
                    size = os.path.getsize(f)
                    with open(f, "r+b") as fh:
                        fh.truncate(0)
                    os.remove(f)
                    freed += size
                except OSError as x:
                    log(f"could not delete {f}: {x}")
            if os.path.isdir(full):
                for d in sorted((d for d, _, _ in os.walk(full)), key=len, reverse=True):
                    try:
                        os.rmdir(d)
                    except OSError:
                        pass
        e["done"], e["freed_gb"] = datetime.now().isoformat(timespec="seconds"), round(freed / 1e9, 1)
        log(f"deleted (approved): {', '.join(after) or ', '.join(e.get('paths') or [])}, {e['freed_gb']} GB freed")
        changed = True
    if changed:
        write_json(p, entries, indent=1)


QA_SEEN = os.path.join(DATA, "qa_seen.json")


def build_report():
    """Build the report, then log pick-check errors and warnings that weren't there on the last build (qa.py)."""
    import report  # main() imports and configures it as a local name; the module object is the same (Dec 13: a bare global
    report.build()  # reference raised NameError on every in-loop build)
    try:
        found = json.load(open(os.path.join(DATA, "qa.json"))).get("findings") or []
    except Exception:
        return
    try:
        seen = set(json.load(open(QA_SEEN)))
    except Exception:
        seen = set()
    cur = {f"{x['severity']}|{x['pick']}|{x['model']}|{x['check']}|{x['detail']}" for x in found if x.get("severity") in ("error", "warn")}
    for k in sorted(cur - seen):
        sev, pick, model, check, detail = k.split("|", 4)
        log(f"PICK CHECK {sev.upper()}: {pick} ({model}) {check}: {detail}")
    if cur != seen:
        write_json(QA_SEEN, sorted(cur), indent=1)
    if not (ARGS and ARGS.smoke):
        try:
            note_pick_changes(json.load(open(os.path.join(DATA, "qa.json"))).get("picks"))
        except Exception as e:  # noqa  an alert must never stop the bench
            log(f"pick change check error: {e}")


PICKS_LAST = os.path.join(DATA, "picks_last.json")
PICK_CHANGES = os.path.join(DATA, "pick_changes.jsonl")


def pick_diff(old, new):
    """Pure: old, new = [{"label", "key", "sure"}]. Returns [{"label", "old", "new", "sure"}] for each label whose model
    changed, appeared or disappeared. An empty or missing new list is no change (a failed or partial build, not a verdict)."""
    if not new:
        return []
    o = {p["label"]: p["key"] for p in old or []}
    n = {p["label"]: p for p in new}
    out = [{"label": lab, "old": o.get(lab), "new": p["key"], "sure": p.get("sure", "")} for lab, p in n.items() if o.get(lab) != p["key"]]
    out += [{"label": lab, "old": k, "new": None, "sure": ""} for lab, k in o.items() if lab not in n]
    # a label that report.py renamed, still naming the same model, is not news (Dec 13: "Unattended agents (fewest
    # serious slips)" -> "(real cases after the slip penalty)" read as one pick gone and one new pick)
    gone = [c for c in out if c["new"] is None]
    came = [c for c in out if c["old"] is None]
    for g in gone:
        stem = g["label"].split(" (")[0]  # renames keep the use case name and change the bracket
        twin = [c for c in came if c["new"] == g["old"] and c["label"].split(" (")[0] == stem]
        if len(twin) == 1 and len([x for x in gone if x["old"] == g["old"]]) == 1:
            out = [c for c in out if c is not g and c is not twin[0]]
            came.remove(twin[0])
    return sorted(out, key=lambda x: x["label"])


def note_pick_changes(new):
    """After a build: one PICK CHANGE log line and one row in data/pick_changes.jsonl per pick that moved, so the people
    and threads watching the bench hear about it without reading the README. The first build only saves the baseline."""
    if new is None:
        return []
    try:
        old = json.load(open(PICKS_LAST))
    except Exception:
        old = None
    ch = pick_diff(old, new) if old is not None else []
    # a lead inside the noise can flip between two tied models from build to build: not news
    ch = [c for c in ch if not (str(c["sure"]).startswith("tie") and str(next((p.get("sure", "") for p in old or []
                                                                               if p["label"] == c["label"]), "")).startswith("tie"))]
    ts = datetime.now().isoformat(timespec="seconds")
    if new and (old is None or new != old):  # baseline first: a failed append below can't repeat the alert next build
        write_json(PICKS_LAST, new, indent=1)
    if ch:
        with open(PICK_CHANGES, "a", encoding="utf-8") as f:
            for c in ch:
                f.write(json.dumps({"ts": ts, **c}, ensure_ascii=False) + "\n")
        for c in ch:
            log(f"PICK CHANGE: {c['label']}: {c['old'] or 'none'} -> {c['new'] or 'none'}" + (f" ({c['sure']})" if c["sure"] else ""))
    return ch


CODE_FILES = ("bench.py", "lsclient.py", "tasks.py", "agent.py", "sandbox.py", "summaries.py", "report.py", "qa.py")


def code_sync_check():
    """Compare this copy of the harness with the repository's main branch (git blob hashes over the public API) and log
    the files that differ, so a stale deploy shows up in the log (Dec 2026: an old report.py brought back a wrong pick).
    Results in data/code_sync.json. Offline or rate-limited: skipped quietly."""
    import urllib.request
    repo = CFG.get("code_sync_repo", "DesignwithHugo/LocalLlmBench")
    if not repo:
        return
    out = {"ts": datetime.now().isoformat(timespec="seconds"), "differs": [], "checked": []}
    url = f"https://api.github.com/repos/{repo}/contents/?ref=main"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "LocalLlmBench"})
        listing = json.load(urllib.request.urlopen(req, timeout=15))
    except Exception as e:  # noqa
        # python.org builds on macOS ship without root certificates; the system curl uses the keychain
        try:
            listing = json.loads(subprocess.run(["curl", "-sfL", "--max-time", "15", "-H", "User-Agent: LocalLlmBench", url],
                                                capture_output=True, text=True, timeout=20).stdout)
        except Exception as e2:  # noqa
            log(f"code sync check skipped: {e}; curl: {e2}")
            return
    remote = {x["name"]: x["sha"] for x in listing if isinstance(x, dict) and x.get("type") == "file"}
    for f in CODE_FILES:
        p = os.path.join(HERE, f)
        if f not in remote or not os.path.exists(p):
            continue
        b = open(p, "rb").read()
        local = hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()
        out["checked"].append(f)
        if local != remote[f]:
            out["differs"].append(f)
    write_json(os.path.join(DATA, "code_sync.json"), out, indent=1)
    if out["differs"]:
        log(f"CODE SYNC: these files differ from {repo} main: {', '.join(out['differs'])}")


def backup_results(keep=7):
    """Once a day, a compressed copy of results.jsonl (the only record of every run) in data/backup/, newest `keep` kept."""
    import gzip
    if not os.path.exists(RESULTS) or ARGS and ARGS.smoke:
        return
    d = os.path.join(DATA, "backup")
    dst = os.path.join(d, f"results-{datetime.now():%Y%m%d}.jsonl.gz")
    if os.path.exists(dst):
        return
    free = L.disk_free_gb()
    if free is not None and free < LOW_DISK_GB + 2:
        if getattr(backup_results, "_skipped", None) != dst:
            backup_results._skipped = dst
            log(f"results backup skipped: only {free} GB free")
        return
    try:
        os.makedirs(d, exist_ok=True)
        tmp = dst + ".tmp"
        with open(RESULTS, "rb") as src, gzip.open(tmp, "wb", compresslevel=6) as out:
            shutil.copyfileobj(src, out, 1 << 20)
        os.replace(tmp, dst)
        old = sorted(f for f in os.listdir(d) if f.startswith("results-") and f.endswith(".jsonl.gz"))
        for f in old[:-keep]:
            os.remove(os.path.join(d, f))
        log(f"results backed up to data/backup/{os.path.basename(dst)} ({os.path.getsize(dst) / 1e6:.1f} MB)")
    except Exception as e:  # noqa
        log(f"results backup failed: {e}")
        try:
            os.remove(dst + ".tmp")
        except OSError:
            pass


def delete_check(paths):
    """--delete-check PATH...: which listed models (and picks) have files under these paths. Reads only; deletes nothing.
    Run it before any hand deletion in ~/.lmstudio/models."""
    ms = alias_keys(expand_variants(L.list_models()))
    ms += mtp_variants(ms) + sweep_variants(ms) + rerun_variants(ms) + omlx_variants(ms)
    why = delete_blockers({"paths": paths, "after": []}, ms, None)
    print("\n".join(why) if why else "no listed model has files under these paths")
    return why


def maybe_restart():
    """If the harness files were updated, restart with the same arguments (between models only)."""
    changed = [p for p in SRC if os.path.exists(p) and os.path.getmtime(p) != SRC_MTIME.get(p)]
    if changed:
        log(f"code updated ({', '.join(os.path.basename(p) for p in changed)}), restarting")
        L.unload_all()
        os.execv(sys.executable, [sys.executable] + sys.argv)


def disk_diag():
    """Read-only disk snapshot (free space, purgeable, local snapshots, deleted-but-open files) for remote diagnosis."""
    cmds = ["df -h /", "diskutil info / | grep -iE 'space|purgeable'",
            "tmutil listlocalsnapshots / 2>&1", "lsof -nP +L1 2>/dev/null | awk 'NR==1 || $7>100000000'",
            "for p in $(lsof -nP +L1 2>/dev/null | awk '$7>100000000 {print $2}' | sort -u); do ps -o pid=,etime=,command= -p $p; done"]
    out = [time.strftime("== %Y-%m-%d %H:%M:%S")]
    for c in cmds:
        try:
            r = subprocess.run(c, shell=True, capture_output=True, text=True, timeout=120)
            out += ["$ " + c, (r.stdout + r.stderr).strip()[:20000]]
        except Exception as e:
            out += ["$ " + c, f"error: {e}"]
    try:
        open(os.path.join(DATA, "disk_diag.txt"), "w").write("\n".join(out) + "\n")
    except Exception:
        pass


def main():
    global ARGS, ENV
    ap = argparse.ArgumentParser()
    ap.add_argument("--now", action="store_true")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--only")
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--delete-check", nargs="+", metavar="PATH", help="list models with files under these paths (relative "
                    "to ~/.lmstudio/models) and exit; deletes nothing")
    ARGS = ap.parse_args()
    if CFG.get("always_now"):  # 2026-12-05: run without waiting for an idle Mac or pausing when it is in use
        ARGS.now = True
    global RESULTS
    if ARGS.smoke:
        ARGS.now = True
        RESULTS = os.path.join(DATA, "smoke_results.jsonl")
        if os.path.exists(RESULTS):
            os.remove(RESULTS)
    import report
    report.RESULTS = RESULTS
    report.CFG = CFG
    report.OUT = os.path.join(DATA, "smoke_report") if ARGS.smoke else report.OUT
    if ARGS.report:
        build_report(); return
    if ARGS.delete_check:
        delete_check(ARGS.delete_check); return
    if not ARGS.smoke:
        import fcntl
        global _LOCK
        _LOCK = open(os.path.join(DATA, "bench.lock"), "w")
        try:
            fcntl.flock(_LOCK, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            log("another benchmark instance is already running; exiting")
            return
        _LOCK.write(str(os.getpid())); _LOCK.flush()
    if not ARGS.smoke and not ARGS.report:
        threading.Thread(target=_queue_loop, daemon=True).start()
        threading.Thread(target=disk_diag, daemon=True).start()
        threading.Thread(target=health_loop, daemon=True).start()
        if ARGS.now and CFG.get("heavy_use_pause"):
            threading.Thread(target=heavy_loop, daemon=True).start()
    log(f"start args={vars(ARGS)}")
    code_sync_check()
    # model discovery works through the CLI even without a token; log it for diagnostics
    try:
        ms = alias_keys(expand_variants(L.list_models()))
        log(f"lms ls: {len(ms)} models")
        rc, raw = L.lms("ls", "--json", timeout=60)
        open(os.path.join(DATA, "lms_ls_raw.json"), "w").write(raw)
        rc, raw = L.lms("ps", "--json", timeout=60)  # diagnostics: loaded instances, including other Macs' over LM Link
        open(os.path.join(DATA, "lms_ps_raw.json"), "w").write(raw)
        el = eligible(ms)
        write_json(os.path.join(DATA, "inventory.json"),
                   {"models": [{"key": m["key"], "type": m["type"], "format": m["format"], "size_gb": round((m.get("size_bytes") or 0) / 1e9, 1),
                                "max_ctx": m.get("max_ctx"), "vision": m.get("vision"), "excluded": m not in el, "path": m.get("path")} for m in ms],
                    "downloading": active_downloads(), "ts": datetime.now().isoformat(timespec="seconds")}, indent=1)
    except Exception as e:  # noqa
        log(f"lms ls failed: {e}")
    while True:
        set_state("waiting", "LM Studio server")
        st = L.ensure_server(log)
        if st == "ok":
            break
        if st == "auth":
            msg = ("LM Studio requires an API token. Create one in LM Studio (Developer > Server Settings > "
                   "Manage Tokens) and paste it into ~/LocalLlmBench/lmstudio_token.txt. The benchmark starts by itself once it's there.")
        else:
            msg = "LM Studio's server isn't reachable. Open LM Studio; the benchmark retries every 10 minutes."
        log(msg)
        report.NOTE = msg
        build_report()
        if ARGS.smoke:
            return
        time.sleep(600)
        maybe_restart()
    report.NOTE = ""
    set_state("working", "planning")
    global GUARD
    GUARD = L.Guard(swap_gb=SWAP_ABORT_GB, disk_gb=DISK_ABORT_GB, extra=in_blackout)
    try:  # a crash during an oMLX row leaves LM Studio on oMLX: switch back first, so the start record and the runtime
        ensure_mlx_engine(False)  # check see the engine MLX rows actually run on
    except Exception as e:  # noqa
        log(f"engine reset at start failed: {e}")
    backup_results()
    ENV = L.environment()
    record({"type": "env", "env": ENV, "test": "env", "model": "_", "final": False})
    try:
        check_runtime_change(ENV)
    except Exception as e:  # noqa
        log(f"runtime check error: {e}")
    first = True
    linger_until = None
    while True:
        try:
            maybe_restart()
            try:
                process_download_queue()
            except Exception as e:  # noqa
                log(f"download queue error: {e}")
            allm = alias_keys(expand_variants(L.list_models()))
            models = eligible(allm)
            models += mtp_variants(models) + sweep_variants(models) + rerun_variants(models)
            om = omlx_variants(models)
            models += om
            runnable = {m["key"] for m in models}  # before holds and waits: a held row still has tests to run
            # the delete guard sees every listed model (also excluded or --only-filtered ones) and every row before holds
            listed = models + [m for m in allm if not any(m is x for x in models)]
            LISTED[0] = listed
            partial = split_waits(models)
            models = [m for m in models if not any(m is x for x in partial)]
            # After oMLX has run, LM Studio's normal MLX engine fails to load ("FileNotFoundError" from a deleted working
            # directory) until LM Studio restarts. So normal MLX rows wait until every oMLX row is finished; then the owner
            # restarts LM Studio once (data/mlx_hold.txt says so) and they run without further engine switches.
            _dn = done_set() if om else None
            if (om and any(pending(m, _dn) for m in om)) or os.path.exists(os.path.join(DATA, "mlx_hold.txt")):
                _dn = _dn or done_set()
                held = [m for m in models if not m.get("engine") and not m["type"].startswith("embed")
                        and "gguf" not in (m.get("format") or "").lower() and not (m.get("path") or "").lower().endswith(".gguf")
                        and pending(m, _dn)]
                if held:
                    models = [m for m in models if m not in held]
                    if not any(pending(m, _dn) for m in om) and not getattr(main, "_hold_logged", False):
                        log("oMLX rows finished; normal MLX rows wait for an LM Studio restart (delete data/mlx_hold.txt after it)")
                        main._hold_logged = True
            try:
                inv = [{"key": m["key"], "type": m["type"], "format": m["format"], "size_gb": round((m.get("size_bytes") or 0) / 1e9, 1),
                        "max_ctx": m.get("max_ctx"), "vision": m.get("vision"), "arch": m.get("arch"),
                        "excluded": m not in models, "path": m.get("path"),
                        **({"incomplete": True} if any(m is x for x in partial) else {})} for m in allm]
                write_json(os.path.join(DATA, "inventory.json"),
                           {"models": inv, "downloading": active_downloads(), "ts": datetime.now().isoformat(timespec="seconds")}, indent=1)
            except Exception:
                pass
            if not models and partial and not ARGS.smoke:
                time.sleep(300); continue
            if not models:
                log("no models found"); break
            if ARGS.smoke:
                llms = [m for m in models if not m["type"].startswith("embed")]
                models = sorted(llms, key=lambda m: m.get("size_bytes") or 9e12)[:1]
            done = done_set()
            models = [m for m in models if not sweep_waiting(m, models, done)]
            backup_results()  # once a day (the bench can run for days without a restart)
            try:
                delete_when_done(models, done, listed, runnable)
            except Exception as e:  # noqa
                log(f"delete-after-testing error: {e}")
            models = [m for m in models if not outage_cooling(m["key"])]  # failed outage load: others go first meanwhile
            phase, todo = 0, []
            # config defer_keywords: deferred models are left out of the phase choice too, so a deferred model with an
            # early phase pending can't hold the bench while other models only have later phases left (Dec 2026)
            dk0 = [x.lower() for x in CFG.get("defer_keywords") or []]
            plan_models = models
            if dk0 and not ARGS.smoke:
                keep = [m for m in models if not any(x in m["key"].lower() for x in dk0)]
                if any(pending(m, done, LAST_PHASE) for m in keep):
                    plan_models = keep
            for ph in range(LAST_PHASE + 1):
                todo = [m for m in plan_models if pending(m, done, ph)]
                if todo:
                    phase = ph
                    break
            if todo and phase >= 1 and not JUDGED[0] and not ARGS.no_judge and not ARGS.smoke:
                # score the new writing answers before the long agent phases
                set_state("working", "judges")
                run_judges(models, rejudge=CFG.get("judge_rejudge_per_pass", 25)); run_summary_readers(models); JUDGED[0] = True
                build_report()
            if phase == 0:
                todo.sort(key=lambda m: (m["type"].startswith("embed"), prio(m["key"]), m.get("size_bytes") or 0))
            else:  # smallest first, so the agent leaderboard fills in quickly
                todo.sort(key=lambda m: m.get("size_bytes") or 0)
            # config defer_keywords: these models only run when nothing else is pending
            dk = [x.lower() for x in CFG.get("defer_keywords") or []]
            if dk and not ARGS.smoke:
                rest = [m for m in todo if not any(x in m["key"].lower() for x in dk)]
                if rest:
                    todo = rest
            # config final_models: the picks run first, phase group by phase group (see DEFAULTS)
            phases = None
            fin = [m for m in models if final_model(m)] if not ARGS.smoke else []
            fin_run = None
            for grp in (CFG.get("final_phase_groups") or []) if fin else []:
                ft = [m for m in fin if pending(m, done, LAST_PHASE, set(grp))]
                if ft:
                    fin_run = (sorted(ft, key=lambda m: m.get("size_bytes") or 0), set(grp))
                    break
            # config priority_small_gb: models up to that size finish every phase (one load each) before bigger ones continue
            small_gb = CFG.get("priority_small_gb") or 0
            small = [m for m in models if small_gb and (m.get("size_bytes") or 0) <= small_gb * 1e9 and pending(m, done, LAST_PHASE)
                     and not any(x in m["key"].lower() for x in dk)]
            if fin_run:
                todo, phase, phases = fin_run[0], LAST_PHASE, fin_run[1]
                if not getattr(main, "_fin_logged", None) == str(sorted(phases)):
                    log(f"final push: {len(todo)} pick(s) with phases {sorted(phases)} pending, running them first")
                    main._fin_logged = str(sorted(phases))
            elif small and not ARGS.smoke:
                # brand-new small models (base tests still pending) first, then smallest first
                todo, phase = sorted(small, key=lambda m: (not pending(m, done, 0), m.get("size_bytes") or 0)), LAST_PHASE
            elif not ARGS.smoke:
                # next, models that get deleted once tested: finishing them frees disk for the waiting downloads
                cl = [m for m in models if m["key"] in cleanup_keys() and pending(m, done, LAST_PHASE)]
                if cl:
                    todo, phase = sorted(cl, key=lambda m: m.get("size_bytes") or 0), LAST_PHASE
            if not todo:
                ensure_mlx_engine(False)
                if not ARGS.no_judge and not ARGS.smoke:
                    wait_slot(first); first = False
                    set_state("working", "judges")
                    run_judges(models)
                    run_summary_readers(models)
                build_report()
                set_state("idle", "all done")
                if active_downloads():
                    log("all current models done; downloads still running, waiting 15 min")
                    time.sleep(900); continue
                # stay around a while so new models or harness updates are picked up without a manual restart
                hours = CFG.get("linger_after_done_h", 6)
                if not ARGS.smoke and hours:
                    if linger_until is None:
                        linger_until = time.time() + hours * 3600
                        log(f"all done; checking for new models or harness updates for the next {hours} h")
                    if time.time() < linger_until:
                        time.sleep(300); continue
                log("all done"); break
            linger_until = None
            wait_downloads()
            wait_slot(first); first = False
            maybe_restart()
            if judge_panel() and not ARGS.no_judge and not ARGS.smoke:
                # re-grade a slice of the older writing answers with the fixed panel between models
                set_state("working", "judges")
                run_judges(models, rejudge=CFG.get("judge_rejudge_per_pass", 25))
            set_state("working", todo[0]["key"])
            run_model(todo[0], phase, phases)
            if todo[0].get("engine") == "omlx":
                L.unload_all()
                ensure_mlx_engine(False)
                clear_omlx_cache(f"after {todo[0]['key']}")
            build_report()
        except Paused as p:
            log(f"paused: {p}. Unloading and waiting.")
            set_state("paused", str(p))
            L.unload_all()
            build_report()
            wait_slot()
            maybe_restart()
        except KeyboardInterrupt:
            log("stopped by user"); L.unload_all(); break
        except Exception as e:  # noqa
            log(f"main loop error: {e}\n{traceback.format_exc()[-1500:]}")
            L.unload_all(); time.sleep(120)
    build_report()


if __name__ == "__main__":
    main()
