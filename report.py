"""Builds the Obsidian report (hub note, per-model notes, base, chart) and the community package
from data/results.jsonl. Pure standard library; safe to run any time on partial data."""
import bisect, csv, json, os, random, re, shutil, statistics as st, zipfile
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
HOME_DIR = os.environ.get("LOCALLLMBENCH_HOME") or HERE  # the Mac app keeps data outside the app bundle
RESULTS = os.path.join(HOME_DIR, "data", "results.jsonl")
OUT = os.path.join(HOME_DIR, "report")
CFG = {}
NOTE = ""

import tasks as T  # noqa: E402
import agent as A  # noqa: E402
import summaries as S  # noqa: E402
import qa as Q  # noqa: E402

_Q = T.tasks()
Q_N, Q_VIS = len(_Q), sum(t["kind"] == "vision" for t in _Q)  # quality-task counts for the report text (never hardcode)

CATS = ["instructions", "json", "tools", "coding", "reasoning", "writing", "summary", "long_context"]
CAT_LABEL = {"instructions": "Instructions", "json": "JSON", "tools": "Tools", "coding": "Coding",
             "reasoning": "Reasoning", "writing": "Writing (ES)", "summary": "Summaries", "long_context": "Long ctx recall",
             "vision": "Vision"}


# ---------------------------------------------------------------- helpers

def est_gb(text):
    """LM Studio's own memory estimate ('Estimated Total Memory: 20.97 GiB') in GB."""
    m = re.search(r"Estimated Total Memory:\s*([\d.]+)\s*GiB", text or "")
    return round(float(m.group(1)) * 1.0737, 1) if m else None


def pos(x):
    return x if isinstance(x, (int, float)) and x > 0 else None


def med(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return st.median(xs) if xs else None


def mean(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return sum(xs) / len(xs) if xs else None


def spread(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    if len(xs) < 2:
        return None
    m = st.median(xs)
    return st.pstdev(xs) / m * 100 if m else None


def rspread(xs):
    """Robust run-to-run spread in % of the median (1.4826 x median absolute deviation): one slow run among several does not
    widen it the way a standard deviation does (Dec 13 board review: two slow short-prompt runs of 44 and 47 vs about 58 tok/s
    made a 10.9% spread)."""
    xs = [x for x in xs if isinstance(x, (int, float))]
    if len(xs) < 2:
        return None
    m = st.median(xs)
    return 1.4826 * st.median([abs(x - m) for x in xs]) / m * 100 if m else None


def boot_hw(groups, scale=100, n=400, level=0.9):
    """Half-width of a bootstrap confidence interval (default 90%) for a score that is the mean over tasks of the mean of
    each task's runs. groups: list of lists of run scores (0..1). Runs are resampled within each task, so a task run once
    adds nothing, and the interval only reflects run-to-run noise, not the choice of tasks. None if no task has 2+ runs."""
    groups = [[x for x in g if isinstance(x, (int, float))] for g in groups]
    groups = [g for g in groups if g]
    if not groups or not any(len(g) > 1 for g in groups):
        return None
    rnd = random.Random(len(groups) * 7919 + sum(len(g) for g in groups))  # repeatable between builds
    vals = []
    for _ in range(n):
        tot = 0.0
        for g in groups:
            k = len(g)
            tot += sum(g[rnd.randrange(k)] for _ in range(k)) / k if k > 1 else g[0]
        vals.append(tot / len(groups) * scale)
    vals.sort()
    lo, hi = vals[int((1 - level) / 2 * n)], vals[min(n - 1, int((1 + level) / 2 * n))]
    return (hi - lo) / 2


REPS_OF = {"field_score": "field_reps", "hard_score": "hard_reps", "agent_score": "agent_reps", "quality": "quality_reps", "smax_score": "smax_n"}


TYPICAL_HW = {}  # field -> typical single-run noise band, from rows with repeats (set_typical_hw)


def set_typical_hw(rows):
    TYPICAL_HW.clear()
    for field, rk in REPS_OF.items():
        xs = [m[field + "_hw"] * (m.get(rk) or 1) ** 0.5 for m in rows if m.get(field + "_hw") is not None and (m.get(rk) or 1) > 1]
        if len(xs) >= 3:
            TYPICAL_HW[field] = med(xs)


FEW_REPS = 3  # a bootstrap over this few runs per task can read near zero (three equal runs): floor it at the typical band


def floor_few_reps(rows):
    """Rows with FEW_REPS or fewer runs per task get at least the typical band for that many runs (TYPICAL_HW / sqrt(reps)),
    as noise() gives rows without repeats (Dec 14 board review F40: inkling-2-mini printed real cases 99 ±0 from 3 runs)."""
    for m in rows:
        for field, rk in REPS_OF.items():
            hw, reps, one = m.get(field + "_hw"), m.get(rk) or 0, TYPICAL_HW.get(field)
            if hw is not None and one is not None and 1 < reps <= FEW_REPS and hw < one / reps ** 0.5:
                m[field + "_hw_boot"] = hw
                m[field + "_hw"] = one / reps ** 0.5


def noise(m1, m2, field):
    """Combined noise band (points) for the difference between two rows on one score: both intervals added in quadrature.
    A row without repeats has no interval of its own, but is noisier, not exact: it gets the other row's interval scaled
    by the square root of the ratio of runs per task (a single run is sqrt(3) times noisier than the mean of three)."""
    a, b = m1.get(field + "_hw"), m2.get(field + "_hw")
    rk = REPS_OF.get(field)
    if a is None and b is None:
        # neither row has repeats: a single run is as noisy as the typical row's single run (median over rows with repeats,
        # scaled up to one run), not exact (Dec 13 board review: 32 GB everyday read quality as noise-free)
        one = TYPICAL_HW.get(field)
        if one is None:
            return None
        a, b = one / ((m1.get(rk) or 1) if rk else 1) ** 0.5, one / ((m2.get(rk) or 1) if rk else 1) ** 0.5
        return (a ** 2 + b ** 2) ** 0.5
    def guess(known, km, um):
        k1, k2 = (km.get(rk) or 1) if rk else 1, (um.get(rk) or 1) if rk else 1
        return known * (k1 / max(1, k2)) ** 0.5
    if a is None:
        a = guess(b, m2, m1)
    if b is None:
        b = guess(a, m1, m2)
    return (a ** 2 + b ** 2) ** 0.5


def speed_band(m1, m2):
    """Noise band (tok/s) for the difference between two rows' generation speeds: their measured run-to-run spreads added in
    quadrature, never below SPEED_FLOOR of the faster row (sessions and runtime updates move speed by a few percent)."""
    # the speeds compared are the 8k medians, so the spread is the 8k runs' own; the short-prompt spread only stands in for a row
    # with one 8k run (Dec 14 board review F45: 24 GB fastest printed the 2% floor while its 8k runs spread ±2.6 tok/s)
    def sp_of(m):
        return m.get("tg_d8k_rspread") if m.get("tg_d8k_rspread") is not None else m.get("tg_short_rspread")
    sp = [x for x in (sp_of(m1), sp_of(m2)) if x is not None]
    v1, v2 = m1.get("tg_d8k") or 0, m2.get("tg_d8k") or 0
    s1 = sp_of(m1) if sp_of(m1) is not None else (max(sp) if sp else 0)
    s2 = sp_of(m2) if sp_of(m2) is not None else (max(sp) if sp else 0)
    measured = ((s1 * v1 / 100) ** 2 + (s2 * v2 / 100) ** 2) ** 0.5
    return max(measured, SPEED_FLOOR * max(v1, v2), 0.5)


def pm(m, field, nd=0):
    """Score with its run-to-run noise, e.g. '92 ±3'."""
    v, hw = m.get(field), m.get(field + "_hw")
    return f(v, nd) + (f" ±{hw:.{nd}f}" if hw is not None and v is not None else "")


def f(x, nd=1, suf=""):
    if x is None:
        return "-"
    if isinstance(x, float):
        return f"{x:,.{nd}f}{suf}"
    return f"{x}{suf}"


def ctxk(x):
    return f"{int(x) // 1024}k" if x else "-"


def short_name(key, fmt=""):
    k = key.split("/")[-1].split("@")[0]
    k = re.sub(r"(?i)[-_](gguf|mlx|instruct|it)\b", "", k)
    k = re.sub(r"(?i)[-_]?(\d+bit|q\d_k_\w+|ud-q\d\w*)$", "", k)
    tag = "MLX" if ("safetensors" in fmt or "mlx" in fmt or "mlx" in key.lower()) else ("GGUF" if "gguf" in fmt or "gguf" in key.lower() else "")
    if key.lower().endswith("@omlx"):
        tag = "oMLX"
    if key.lower().endswith("@nomtp"):
        tag = (tag + ", MTP off") if tag else "MTP off"
    if "@s-" in key.lower():
        tag = (tag + ", " if tag else "") + "settings: " + key.lower().split("@s-")[-1]
    if "@rt-" in key.lower():
        tag = (tag + ", " if tag else "") + "re-run " + key.lower().split("@rt-")[-1]
    return f"{k} ({tag})" if tag else k


def same_model(key):
    """One model across builds and rows: 'atomicchat/ornith-1.5-35b-a3b', 'ornith-1.5-35b-a3b-mlx@omlx' -> 'ornith-1.5-35b-a3b'."""
    return re.sub(r"-mlx$", "", str(key).split("/")[-1].split("@")[0].lower())


def ran_on_omlx(m):
    """An MLX row whose load record says LM Studio's MLX engine was oMLX when the model loaded: its runs describe oMLX, not
    the engine the row is named for. Only load records that read the engine at load time can say this (engine_str)."""
    return str(m.get("engine") or "").startswith("oMLX") and not str(m["key"]).lower().endswith("@omlx")


def is_variant_row(m):
    """Engine and settings rows of a model that is also tested plainly, and rows that ran on the wrong engine: shown,
    labelled, never picked or ranked."""
    k = str(m["key"]).lower()
    return k.endswith(("@omlx", "@nomtp")) or "@s-" in k or "@rt-" in k or ran_on_omlx(m)


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def invalidated():
    """Rule from data/invalidate.json (tests that were redone): row -> True when the row must be left out."""
    try:
        inv = json.load(open(os.path.join(os.path.dirname(RESULTS), "invalidate.json")))
    except Exception:
        inv = []
    def bad(r):
        return any(x.get("model") in ("*", r.get("model")) and str(r.get("test", "")).startswith(x.get("test_prefix", ""))
                   and str(r.get("ts", "")) < x.get("before", "") for x in inv)
    return bad if inv else None


SNAPSHOT = [None]  # bytes of results.jsonl that load() read; the published copy stops at the same row


def snapshot_lines(path, limit=None):
    """The complete lines of a JSONL file up to `limit` bytes (default: its size now). The bench appends rows while a build
    runs (about 150 s), so reading to the end twice could give the README and the published files different rows; a line
    still being written (no newline yet) is left for the next build."""
    if limit is None:
        limit = os.path.getsize(path)
    used = 0
    with open(path, "rb") as f:
        for raw in f:
            used += len(raw)
            if used > limit or not raw.endswith(b"\n"):
                return
            try:
                yield raw.decode("utf-8")
            except UnicodeDecodeError:  # one damaged row must not stop the build (it can't be parsed either way)
                continue


LOAD_BASES = []  # (ts, GPU memory before the load) for every load record read, the dropped @mtp rows included
LOADED = [None]  # the rows list load() returned, so aggregate() uses LOAD_BASES only with those rows
BASE_IDLE_GB = 2  # a load that started with more than this on the GPU had another model there: its baseline is not the machine's


def load():
    """All result rows, minus the ones listed in data/invalidate.json (tests that were redone). Reads a fixed snapshot."""
    rows = []
    LOAD_BASES.clear()
    bad = invalidated()
    inv = bad is not None
    SNAPSHOT[0] = None
    if os.path.exists(RESULTS):
        SNAPSHOT[0] = os.path.getsize(RESULTS)
        for line in snapshot_lines(RESULTS, SNAPSHOT[0]):
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("ts") and str(r.get("test", "")).startswith("load") and r.get("gpu_base_gb") is not None:
                LOAD_BASES.append((r["ts"], r["gpu_base_gb"]))  # every load's GPU baseline is a reading of the machine, kept
            if str(r.get("model", "")).endswith("@mtp"):
                continue  # Nov 24-25 rows that duplicated the plain row (LM Studio already had MTP on); see @nomtp rows
            if not (inv and bad(r)):
                rows.append(r)
    LOADED[0] = rows
    return rows


def engine_str(eng, fmt, key="", live=False):
    """'llama.cpp 2.63.0' / 'MLX 1.13.1' / 'oMLX 0.1.0' for the engine a row ran on. Since Oct 30 2026 the bench switches LM
    Studio's MLX engine before every MLX load (oMLX for '@omlx' rows, mlx-llm for the rest). Until Dec 13 2026 its load records
    kept the engine list read once at bench start (live False), which can predate that switch: for an MLX row, a start-time
    entry that names the other engine is stale, so only the engine kind the row was loaded on is known, not its version."""
    mlx = "MLX" in (fmt or "")
    want_omlx = str(key).lower().endswith("@omlx")
    for e in eng or []:
        if isinstance(e, dict) and e.get("model_format") == ("safetensors" if mlx else "gguf"):
            name = e.get("name", "")
            kind = "oMLX" if name.startswith("omlx") else "MLX" if "mlx" in name else "llama.cpp"
            if mlx and not live and (kind == "oMLX") != want_omlx:
                return "oMLX" if want_omlx else "MLX"
            return f"{kind} {e.get('version', '')}"
    return None


# ---------------------------------------------------------------- aggregation

def judge_panel_grades(rows, min_full=20):
    """Writing grades from the fixed judge panel (bench.py judge_panel, Dec 2026). Returns (tag, grades, offsets):
    tag is config judge_panel's tag, or the newest tag in the records; grades maps (model, task, rep) -> {judge: latest
    record}; offsets maps judge -> how far its grades sit above the panel average, measured on answers every panel judge
    graded (at least min_full of them, else no offsets). A judge never grades its own family, so the answers of a judge's
    family get one grade fewer; removing each judge's offset keeps those comparable with everyone else's."""
    tag = ((CFG.get("judge_panel") or {}).get("tag")) or None
    if not tag:
        tagged = [r for r in rows if r.get("type") == "judge" and r.get("panel")]
        tag = max(tagged, key=lambda r: str(r.get("ts") or ""))["panel"] if tagged else None
    if not tag:
        return None, {}, {}
    grades = {}
    for r in rows:
        if r.get("type") == "judge" and r.get("panel") == tag and r.get("score") is not None:
            grades.setdefault((r["model"], r["task"], r.get("rep") or 0), {})[r["judge"]] = r
    panel = sorted({j for g in grades.values() for j in g})
    full = [g for g in grades.values() if len(g) == len(panel) and len({x.get("ah") for x in g.values()}) == 1]
    offsets = {}
    if len(panel) > 1 and len(full) >= min_full:
        for j in panel:
            offsets[j] = sum(g[j]["score"] - sum(x["score"] for x in g.values()) / len(g) for g in full) / len(full)
    return tag, grades, offsets


TWICE_GAP = Q.TWICE_GAP


def judge_sentence(ok):
    """How writing was judged, from the rows (fixed panel, older mixed panels, or both while the re-grade runs)."""
    old = ("Writing and summaries also get scores from local judge models of a different family than the model being graded "
           "(usually two; before the fixed judge panel, some answers were graded by more, including several builds of one judge).")
    tag = next((m.get("judge_tag") for m in ok if m.get("judge_tag")), None)
    if not tag:
        return old
    n_p, n_l = sum(m.get("judge_panel_n") or 0 for m in ok), sum(m.get("judge_legacy_n") or 0 for m in ok)
    s = ("Writing and summaries also get scores from one fixed panel of local judges: every panel judge outside the model's "
         "family grades each answer, and each judge's average strictness is evened out so every model is graded on the same scale.")
    gaps = [(m["judge_twice_gap"], m["judge_twice_n"]) for m in ok if m.get("judge_twice_n")]
    if gaps:
        n = sum(k for _, k in gaps)
        avg = sum(g * k for g, k in gaps) / n
        nf = sum(len(m.get("judge_twice_flags") or []) for m in ok)
        s += (f" The strongest judge grades every answer twice, the second time with a differently worded prompt, and its two "
              f"grades count as one vote: they differ by {avg:.1f} points out of 10 on average over {n} answers"
              + (f", and by {TWICE_GAP:.0f} or more on {nf} (flagged in the pick checks when a pick is affected)." if nf else "."))
    if n_l:
        s += f" Re-grade in progress: {n_p} of {n_p + n_l} judged answers have panel grades so far; the rest keep their older grades from mixed judges."
    return s


def aggregate(rows):
    env = next((r["env"] for r in reversed(rows) if r.get("type") == "env"), {})
    meta = {}
    for r in rows:
        if r.get("type") == "meta":
            meta[r["model"]] = dict(r["meta"], family=r.get("family"))
    by = {}
    for r in rows:
        if not r.get("final") or r.get("type") in ("judge", "env", "meta", "sxread"):
            continue
        # keep latest record per (test, rep)
        by.setdefault(r["model"], {})[(r["test"], r.get("rep", 0))] = r
    ptag, pgrades, poff = judge_panel_grades(rows)
    pfail = {}  # (model, task, rep, judge, answer hash) -> unreadable panel grades; after 2 the bench stops asking that judge
    for r in rows:
        if ptag and r.get("type") == "judge" and r.get("panel") == ptag and r.get("score") is None:
            k = (r["model"], r["task"], r.get("rep") or 0, r["judge"], r.get("ah"))
            pfail[k] = pfail.get(k, 0) + 1
    judges = {}  # older grades: no panel, or an earlier panel tag (they stand in until the re-grade reaches the answer)
    for r in rows:
        if r.get("type") == "judge" and r.get("score") is not None and (not ptag or r.get("panel") != ptag):
            judges.setdefault((r["model"], r["task"], r.get("rep") or 0), []).append(r["score"])
    task_info = {t["id"]: t for t in T.tasks()}
    reads = {}  # summary tier: (model, task, rep) -> {reader: grade}, latest per reader
    for r in rows:
        if r.get("type") == "sxread" and r.get("final") and r.get("grade"):
            # the answer keys travel with the grade, so a read whose answers name no question of the document is left out
            reads.setdefault((r["model"], r["task"], r.get("rep", 0)), {})[r["reader"]] = dict(r["grade"], _keys=list(r.get("answers") or {}))
    # the engines installed at each moment (every load record carries them), so a speed run from a later session with no load
    # record of its own is credited to the engine it ran on, not the row's first load (Dec 13 board review round 9)
    eng_tl = sorted((r["ts"], (r.get("env") or {}).get("engines"), bool((r.get("env") or {}).get("engines_live")))
                    for r in rows if r.get("ts") and (r.get("env") or {}).get("engines"))
    eng_ts = [t for t, _, _ in eng_tl]
    # GPU memory before each load, of any model, from every load record read (load() keeps the @mtp ones it drops: round 12),
    # leaving out loads that started with another model on the GPU (kat-coder 8.5 GB, flint 19.6 GB)
    base_tl = sorted(x for x in ((LOAD_BASES if rows is LOADED[0] else None) or [(r["ts"], r["gpu_base_gb"]) for r in rows if r.get("ts") and r.get("gpu_base_gb") is not None
                                                 and str(r.get("test", "")).startswith("load")]) if x[1] <= BASE_IDLE_GB)
    base_ts = [t for t, _ in base_tl]
    M = {}
    for key, tests in by.items():
        mt = meta.get(key, {})
        def recs(name, skip_warm=False):
            return [v for (t, rep), v in sorted(tests.items()) if t == name and v.get("ok") and not (skip_warm and v.get("warmup"))]
        fmt = ("MLX" if mt.get("format") == "safetensors" else str(mt.get("format") or "").upper())
        fmt = (fmt + " " + str(mt.get("quant") or "")).strip()
        a = {"key": key, "name": short_name(key, mt.get("format", "")), "format": fmt,
             "size_gb": round((mt.get("size_bytes") or 0) / 1e9, 1) or None, "params": mt.get("params"),
             "arch": mt.get("arch"), "native_ctx": mt.get("max_ctx"), "family": mt.get("family"),
             "type": mt.get("type", "llm")}
        # file ids stamped on each run (bench.py file_id): more than one means the file was replaced during the row's runs
        a["fids"] = sorted({v["fid"] for v in tests.values() if v.get("fid")})
        sw = next((v for v in tests.values() if v.get("sweep")), None)
        rc = sorted(v.get("reasoning_chars") or 0 for (t, _), v in tests.items() if t.startswith("q:") and v.get("ok"))
        a["reasoning_med"] = rc[len(rc) // 2] if rc else None  # shows whether a reasoning-effort setting took effect
        if sw:  # settings-sweep row (bench.py settings_sweep)
            a.update({"sweep": sw["sweep"], "sweep_base": sw.get("sweep_base")})
            na = next((v.get("not_applied") for (t, _), v in tests.items() if t == "load_std" and v.get("not_applied")), None)
            if na:
                a["sweep_not_applied"] = na
        if mt.get("cloud"):  # calibration rows (cloud.py): Claude through the API, never ranked against the local models
            a.update({"cloud": True, "name": mt.get("name") or key, "format": "Cloud API"})
        if str(a["type"]).startswith("embed"):
            lo = recs("emb_load"); sp = recs("emb_speed"); rt = recs("emb_retrieval")
            a.update({"embedding": True, "load_s": lo[0].get("load_s") if lo else None,
                      "mem_gb": pos(lo[0].get("mem_model_gb")) if lo else None,
                      "chunks_per_s": sp[0].get("chunks_per_s") if sp else None,
                      "tok_s": sp[0].get("approx_tokens_per_s") if sp else None,
                      "dims": sp[0].get("dims") if sp else None,
                      "recall1": rt[0].get("recall_at_1") if rt else None})
            M[key] = a
            continue
        ls = recs("load_std")
        failed = [v for (t, _), v in tests.items() if t == "load_std" and not v.get("ok")]
        a["load_failed"] = bool(failed and not ls)
        if failed and not ls:
            a["load_error"] = json.dumps(failed[0].get("tried", ""))[:300]
        if ls:
            l0 = ls[0]
            est = est_gb(l0.get("estimate"))
            a.update({"ctx_std": l0.get("ctx"), "load_first_s": l0.get("load_s"),
                      "mem_gb": est or pos(l0.get("mem_model_gb")),
                      "mem_src": "estimate" if est else "measured",
                      "mem_measured_gb": pos(l0.get("mem_model_gb")),
                      "mem_gpu_gb": pos(l0.get("gpu_model_gb")),
                      "estimate": l0.get("estimate")})
            # GPU memory in use while the model works (peak during a speed run minus the GPU baseline before the load), at the
            # standard context: about 1 GB above the after-load reading (Dec 13 board review: 16.2 vs 15.0 GB). fix_memory
            # leaves out runs where something else held the GPU, against the file's after-load reading.
            gb = l0.get("gpu_base_gb")
            # each run subtracts the machine's idle GPU baseline read at the load nearest in time, of any model: a run can come from
            # a later session whose own load record was superseded (round 11: 9 runs of 25 Nov used the row's 23 Nov 0.51 GB
            # baseline; the loads around them read 0.06 and 0.20)
            def base_at(ts):  # the idle baseline read nearest in time, before or after (round 12: a load 7 min after the runs
                if not ts or not base_tl:  # read 0.06 GB; the latest one before them was 6 h earlier)
                    return gb
                i = bisect.bisect_right(base_ts, ts)
                near = [j for j in (i - 1, i) if 0 <= j < len(base_tl)]
                return base_tl[min(near, key=lambda j: abs(datetime.fromisoformat(base_ts[j][:19]) - datetime.fromisoformat(ts[:19])))][1]
            if gb is not None:
                def eng_at(ts):
                    i = bisect.bisect_right(eng_ts, ts or "") - 1
                    return engine_str(eng_tl[i][1], fmt, key, live=eng_tl[i][2]) if i >= 0 else None
                xs = [(t, round(v["gpu_peak_gb"] - base_at(v.get("ts")), 2), eng_at(v.get("ts")), v.get("ts"), v.get("decode_tps")) for t in INUSE_DEPTHS
                      for v in recs(t) if v.get("gpu_peak_gb") and v.get("ctx") in (None, l0.get("ctx"))
                      and v["gpu_peak_gb"] - base_at(v.get("ts")) > 0]
                a["gpu_inuse"] = [r[1] for r in xs]
                a["gpu_inuse_runs"] = xs
            env0 = l0.get("env") or {}
            a["engine"] = engine_str(env0.get("engines"), fmt, key, live=bool(env0.get("engines_live")))
            if ran_on_omlx(a) and a["name"].endswith(")"):
                a["name"] = a["name"][:-1] + ", agent runs on oMLX)"
        lr = recs("load_repeat")
        a["load_repeat_s"] = lr[0].get("load_s") if lr else None
        sh = recs("short", skip_warm=True)
        a["tg_short"] = med([r.get("decode_tps") for r in sh])
        a["tg_short_spread"] = spread([r.get("decode_tps") for r in sh])
        a["tg_short_rspread"] = rspread([r.get("decode_tps") for r in sh])
        a["ttft_short"] = med([r.get("ttft") for r in sh])
        a["watts"] = med([r.get("watts") for r in sh])
        a["tok_per_j"] = med([r.get("tokens_per_joule") for r in sh])
        r8 = [r.get("decode_tps") for r in recs("d8k")]
        a["tg_d8k_runs"] = [x for x in r8 if isinstance(x, (int, float))]
        a["tg_d8k_rspread"] = rspread(r8)  # the fastest columns rank 8k runs, so their ties use these (board review F45)
        for d in ("d8k", "d32k", "d60k"):
            rr = recs(d)
            a[f"ttft_{d}"] = med([r.get("ttft") for r in rr])
            a[f"pp_{d}"] = med([r.get("prefill_tps") for r in rr])
            a[f"tg_{d}"] = med([r.get("decode_tps") for r in rr])
            a[f"needle_{d}"] = mean([needle_of(r) for r in rr])
            a[f"mem_peak_{d}"] = max([r.get("mem_peak_gb") or 0 for r in rr], default=None) or None
        # most recall runs never got to answer: one lucky finish would read as 100, so the model has no recall score at all
        rr = [r for d in ("d8k", "d32k", "d60k") for r in recs(d) if r.get("needle") is not None]
        a["recall_open"] = sum(map(needle_unfinished, rr)) * 2 > len(rr)
        if a["recall_open"]:
            a.update({f"needle_{d}": None for d in ("d8k", "d32k", "d60k")})
        a["needle_unfinished"] = sum(1 for d in ("d8k", "d32k", "d60k", "dmax", "dfull") for r in recs(d) if needle_unfinished(r))
        lm = recs("load_max")
        if lm:
            a["ctx_max_loaded"] = lm[0].get("ctx")
            a["mem_max_gb"] = est_gb(lm[0].get("estimate")) or pos(lm[0].get("mem_model_gb"))
            a["ctx_max_note"] = lm[0].get("note")
        dm = recs("dmax")
        if dm and not dm[0].get("skipped"):
            a.update({"dmax_tokens": dm[0].get("prompt_tokens") or dm[0].get("target_tokens"), "dmax_ttft": dm[0].get("ttft"),
                      "dmax_tg": dm[0].get("decode_tps"), "dmax_needle": needle_of(dm[0]),
                      "dmax_mem_peak": dm[0].get("mem_peak_gb"), "dmax_swap": dm[0].get("swap_delta_mb")})
        df = recs("dfull")
        if df and not df[0].get("skipped") and df[0].get("ok", True) and df[0].get("decode_tps"):
            a.update({"dfull_tokens": df[0].get("prompt_tokens") or df[0].get("target_tokens"), "dfull_ctx": df[0].get("ctx"), "dfull_native": df[0].get("native_ctx"), "dfull_ttft": df[0].get("ttft"),
                      "dfull_pp": df[0].get("prefill_tps"), "dfull_tg": df[0].get("decode_tps"), "dfull_needle": needle_of(df[0]),
                      "dfull_mem_peak": df[0].get("mem_peak_gb"), "dfull_swap": df[0].get("swap_delta_mb")})
        cl = recs("cache_long")
        if cl and not cl[0].get("skipped") and cl[0].get("cold_ttft"):
            a.update({"cachel_tokens": cl[0].get("prompt_tokens"), "cachel_cold": cl[0].get("cold_ttft"), "cachel_warm": cl[0].get("warm_ttft"),
                      "cachel_cont": cl[0].get("cont_ttft"), "cachel_speedup": cl[0].get("speedup")})
        ve = recs("vis_encode")
        a["img_overhead_s"] = ve[0].get("image_overhead_s") if ve else None
        # quality
        cat_scores, task_rows, times, rtoks, ttfas = {}, {}, [], [], []
        q_runs = {}  # task id -> score of every run (repeat runs, bench.py repeat_models)
        q_tried = q_err = q_out = v_tried = v_out = j_panel = j_legacy = 0
        j_gaps, j_flag, j_unc = [], [], []  # strongest judge's two passes: gap per answer, tasks where they disagree by TWICE_GAP or more
        q_notes = [str(v.get("note") or "") for (t, _), v in tests.items() if t.startswith("q:")]
        # a bare "HTTP Error 4xx" is an outage when the same row also shows "No models loaded" (the model died and every request
        # until the reload bounced, Dec 2026); older records lost the server's reason (lsclient now keeps it)
        outage_row = any(OUTAGE.search(n) for n in q_notes)
        for (t, qrep), v in sorted(tests.items()):
            if not t.startswith("q:"):
                continue
            tid = t[2:]
            text_task = tid in task_info and task_info[tid]["kind"] != "vision"
            q_tried += text_task
            v_tried += tid in task_info and not text_task
            if str(v.get("note") or "").startswith("error:") and not (v.get("answer") or v.get("tool_calls")):
                q_err += text_task
                # the server had no model to answer with: nothing to score. Other failures (timeouts, engine errors on a
                # prompt) are the model's own and still count as 0. Dec 13 2026: a re-run whose 30 requests all failed showed
                # quality 6; with most text requests failed the row shows no quality at all (below).
                if OUTAGE.search(str(v.get("note"))) or (outage_row and BARE_4XX.search(str(v.get("note")))):
                    q_out += text_task
                    v_out += tid in task_info and not text_task
                    continue
            ti = task_info.get(tid)
            if not ti:
                continue
            auto = v.get("score") or 0.0
            try:
                if ti["kind"] == "tool" and ("answer" in v or "tool_calls" in v):
                    auto, v["note"] = ti["grader"]({"content": v.get("answer") or "", "tool_calls": v.get("tool_calls")})
                elif ti["kind"] != "tool" and v.get("answer") is not None:
                    auto, v["note"] = ti["grader"](v.get("answer") or "")
            except Exception:
                pass
            js = judges.get((key, tid, qrep))
            if ti.get("judge") and ptag:
                # fixed panel: grades of this answer's text only, each judge's average offset removed (judge_panel_grades)
                ah = T.answer_hash(v.get("answer"))
                cur = {j: g for j, g in pgrades.get((key, tid, qrep), {}).items() if g.get("ah") == ah}
                pg = {j: g["score"] for j, g in cur.items()}
                need_all = set().union(*[set(g.get("need") or cur) for g in cur.values()]) if cur else set()
                needed = {j for j in need_all if pfail.get((key, tid, qrep, j, ah), 0) < 2}
                if pg and needed <= set(pg):  # only once every panel judge that may grade it has: no one-judge scores
                    fixed = {j: min(10.0, max(0.0, sc - poff.get(j, 0.0))) for j, sc in pg.items()}
                    # the "twice" judge's two passes (key and key#b) count as one vote: their mean
                    votes = {}
                    for j, sc in fixed.items():
                        votes.setdefault(j.split("#")[0], []).append(sc)
                    js = [sum(v) / len(v) for v in votes.values()]
                    for j in fixed:
                        if j.endswith("#b") and j[:-2] in fixed:
                            gap = abs(fixed[j] - fixed[j[:-2]])
                            j_gaps.append(gap)
                            j_unc.append(gap / 2 / len(votes))  # that vote's uncertainty, as it reaches the mean of the votes
                            if gap >= TWICE_GAP:
                                j_flag.append(tid)
                    j_panel += 1
                elif js:
                    j_legacy += 1
            score = auto
            jm = None
            if ti.get("judge") and js:
                jm = sum(js) / len(js)
                score = 0.3 * auto + 0.7 * jm / 10
            q_runs.setdefault(tid, []).append(score)
            prev = task_rows.get(tid)
            jms = (prev or {}).get("_judges", []) + ([jm] if jm is not None else [])
            autos = (prev or {}).get("_autos", []) + [auto]
            task_rows[tid] = {"cat": ti["cat"], "auto": mean(autos), "_autos": autos, "judge": mean(jms), "_judges": jms, "score": mean(q_runs[tid]), "runs": len(q_runs[tid]),
                              "note": v.get("note"), "t_total": v.get("t_total"), "reasoning_tokens": v.get("reasoning_tokens"),
                              "answer": v.get("answer")}
            if ti.get("judge") and not js and (v.get("answer") or "").strip():
                task_rows[tid]["judge_missing"] = True
            if qrep == 0 or not prev:
                times.append(v.get("t_total")); rtoks.append(v.get("reasoning_tokens")); ttfas.append(v.get("ttfa"))
        for tid, tr in task_rows.items():
            cat_scores.setdefault(tr["cat"], []).append(tr["score"])
        needles = [a.get("needle_d8k"), a.get("needle_d32k"), a.get("needle_d60k")]
        if any(n is not None for n in needles):
            cat_scores["long_context"] = [n for n in needles if n is not None]
        a["tasks"] = task_rows
        a["capped"] = sum(1 for (t, _), v in tests.items() if t.startswith("q:") and v.get("finish") == "length" and not (v.get("answer") or "").strip()
                          and not v.get("tool_calls"))
        a["cats"] = {c: mean(v) for c, v in cat_scores.items()}
        text_cats = [a["cats"][c] for c in CATS if a["cats"].get(c) is not None]
        text_cats_names = [c for c in CATS if a["cats"].get(c) is not None]
        a["q_errors"] = q_err  # failed text requests (pick checks warn)
        a["judge_tag"], a["judge_panel_n"], a["judge_legacy_n"] = ptag, j_panel, j_legacy  # writing grades: fixed panel vs older mixed panels
        a["judge_twice_n"], a["judge_twice_gap"] = len(j_gaps), (sum(j_gaps) / len(j_gaps) if j_gaps else None)
        a["judge_twice_flags"] = sorted(set(j_flag))
        # most requests hit an outage: the few that ran are no measure of the model
        a["quality"] = mean(text_cats) * 100 if text_cats and task_rows and q_out * 2 <= q_tried else None
        a["n_cats"] = len(text_cats)
        # run-to-run noise of the quality score: categories are averaged, so weight each task by 1/(tasks in its category)
        cat_n = {}
        for tr in task_rows.values():
            if tr["cat"] in CATS:
                cat_n[tr["cat"]] = cat_n.get(tr["cat"], 0) + 1
        if a["quality"] is not None and any(len(v) > 1 for v in q_runs.values()):
            per_cat_hw = []
            for cname in cat_n:
                g = [q_runs[t] for t, tr in task_rows.items() if tr["cat"] == cname]
                h = boot_hw(g)
                if h is not None:
                    per_cat_hw.append(h)
                    a.setdefault("cat_hw", {})[cname] = h  # one category's own run-to-run noise (points), e.g. writing
            a["quality_hw"] = (sum(h * h for h in per_cat_hw) ** 0.5) / len(text_cats) if per_cat_hw else None
        if a["quality"] is not None and j_unc:
            # grading noise: the strongest judge's two passes show how far its grade can move (half their gap, out of 10,
            # divided among the answer's votes). It reaches a task at the judge weight 0.7 (x 10 for points), a category
            # by the share of its tasks that are judged, the quality score by the share of categories, and shrinks with
            # the number of answers. Added to the quality band only where repeats already give one, so the band keeps
            # meaning "measured run to run, plus grading" and single-run rows don't get a band from grading alone.
            jcats = [c for c in text_cats_names if any(tr["cat"] == c and task_info.get(t, {}).get("judge") for t, tr in task_rows.items())]
            share = (sum(sum(1 for t, tr in task_rows.items() if tr["cat"] == c and task_info.get(t, {}).get("judge")) / cat_n[c]
                         for c in jcats if cat_n.get(c)) / len(text_cats)) if jcats else 0
            jh = 7.0 * (sum(j_unc) / len(j_unc)) / len(j_unc) ** 0.5
            a["judge_hw"] = jh * share  # points of the quality score
            if a.get("quality_hw") is not None and a["judge_hw"]:
                a["quality_hw"] = (a["quality_hw"] ** 2 + a["judge_hw"] ** 2) ** 0.5
        a["quality_reps"] = max((len(v) for v in q_runs.values()), default=0)
        a["vision"] = a["cats"].get("vision") * 100 if a["cats"].get("vision") is not None and v_out * 2 <= v_tried else None
        a["sec_per_task"] = med([x for x, (tid, tr) in zip(times, task_rows.items()) if tr["cat"] != "vision"])
        a["reason_tokens"] = mean(rtoks)
        a["ttfa"] = med(ttfas)
        a["judge_pending"] = any(task_info[t].get("judge") and (r["judge"] is None or r.get("judge_missing")) and (r.get("answer") or "").strip() for t, r in task_rows.items())
        # judged tasks with an answer and no grade at all: past half, the writing score is mostly auto-checks (format only)
        jt = [r for t, r in task_rows.items() if task_info[t].get("judge") and (r.get("answer") or "").strip()]
        a["judge_ungraded"] = bool(jt) and sum(1 for r in jt if r["judge"] is None) * 2 > len(jt)
        agent_metrics(a, tests, recs)
        summary_metrics(a, tests, reads)
        a["disturbed"] = sum(1 for v in tests.values() if v.get("disturbed"))
        a["errors"] = sum(1 for v in tests.values() if not v.get("ok"))
        a["early_stop"] = sum(1 for (t, _), v in tests.items() if t in ("short", "d8k", "d32k") and v.get("ok") and not v.get("hit_limit"))
        a["tests_done"] = len(tests)
        M[key] = a
    # several quants of one model: keep them apart by name, and remember the shared base name for the quant table
    groups = {}
    for key, a in M.items():
        q = str(meta.get(key, {}).get("quant") or (key.split("@")[1] if "@" in key else ""))
        a["base_name"], a["quant"] = a["name"], (q.lower() if "bit" in q.lower() else q.upper())
        groups.setdefault(a["name"], []).append(a)
    for name, xs in groups.items():
        if len(xs) > 1:
            for a in xs:
                if a["quant"]:
                    a["name"] = name.replace(" (", f" {a['quant']} (") if " (" in name else f"{name} {a['quant']}"
    dedupe_names(M)
    fix_memory(M)
    return env, M


def needle_unfinished(r):
    """A long-prompt run that never got to answer: the output cap (512 tokens) went to reasoning, and the code isn't in it.
    Dec 22: muse-glimmer-1.5 scored 0 on 6 of 7 recall runs, 509 of 512 tokens spent reasoning. That is the bench's cap,
    not a lost fact, so the run has no recall score. A model that started answering and missed the code still scores 0.
    Since Dec 23 bench.py asks such a run again with room to answer; that second answer (needle_retake) is then the score."""
    r = dict(r, **(r.get("needle_retake") or {}))
    return T.recall_unfinished(r)


def needle_of(r):
    if needle_unfinished(r):
        return None
    return (r.get("needle_retake") or r).get("needle")


def est_confidence(text):
    """'LOW' for LM Studio's MLX estimates, which don't grow with context; None when the text has no confidence line."""
    m = re.search(r"Confidence:\s*(\w+)", text or "")
    return m.group(1).upper() if m else None


def file_key(key):
    """The download behind a row: re-run, MTP-off and engine rows load the same file ('x@rt-20261205', 'x@nomtp' -> 'x')."""
    k = str(key).lower().split("@rt-")[0]
    return re.sub(r"@(omlx|nomtp)$", "", k)


def engine_ver(engine):
    """(2, 86, 1) from 'llama.cpp 2.86.1'; () when the version is unknown (sorts oldest)."""
    m = re.search(r"(\d+(?:\.\d+)+)", engine or "")
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def step_split(runs, grows):
    """(kept, left out): a run more than STEP_GB over the lowest at its prompt length (llama.cpp: over the lowest at any)."""
    group = (lambda t: t) if grows else (lambda t: "all")
    low = {}
    for r in runs:
        low[group(r[0])] = min(low.get(group(r[0]), r[1]), r[1])
    return [r for r in runs if r[1] <= low[group(r[0])] + STEP_GB], [r for r in runs if r[1] > low[group(r[0])] + STEP_GB]


def inuse_figure(by_ver, grows=False):
    """GPU memory a file holds while it works, from its speed runs [(test, GB, ts)] grouped by the engine version they ran on.
    - Newest engine build with at least INUSE_MIN_RUNS runs kept (engines change memory); with none that large, every build pooled,
      however few: fix_memory takes the largest of its sources, so a few measured runs can only raise a listing.
    - A run more than STEP_GB over the lowest run at the same prompt length is left out: from Nov 8 to 25 (llama.cpp 2.71
      to 2.82) the GPU often held about 9 GB more for a while and then dropped back, inside one session, at the same speed
      (devstral short runs 29.2, 37.3, 37.5, 29.1, 38.1 GB), so a fixed allocation came and went beside the model.
    - llama.cpp allocates the whole 64k cache at load, so its runs are one group whatever the prompt; an MLX cache grows as it
      fills, so for MLX the figure is the larger of the median and the median at the longest prompt (memory means 64k).
    Returns (GB, runs used, version, longest prompt, runs from older builds left out, step runs left out), or None."""
    vers = sorted(by_ver, reverse=True)
    # at least INUSE_MIN_RUNS runs kept after the step, not before it (round 13: kat-coder's figure rested on 1 of 12 runs)
    v = next((x for x in vers if len(step_split(by_ver[x], grows)[0]) >= INUSE_MIN_RUNS), None)
    runs = by_ver[v] if v is not None else [r for x in vers for r in by_ver[x]]
    kept, dropped = step_split(runs, grows)
    if not kept:
        return None  # with fewer than INUSE_MIN_RUNS kept, the figure still counts: fix_memory takes the largest source (round 14)
    depth = max((r[0] for r in kept), key=INUSE_DEPTHS.index)
    gb = med([r[1] for r in kept])
    if grows:
        gb = max(gb, med([r[1] for r in kept if r[0] == depth]))
    older = sum(len(by_ver[x]) for x in vers if v is not None and x < v)
    return round(gb, 2), len(kept), ".".join(map(str, v)) if v else None, depth, older, len(runs) - len(kept)


def step_sentence():
    """The README's account of the runs fix_memory left out, from what it measured (Dec 13 board review round 10)."""
    s = STEP_SEEN
    if not s:
        return ""
    mlx = s.get("mlx") or 0
    mlx_txt = (f"; {mlx} MLX run{'' if mlx == 1 else 's'} more than {STEP_GB} GB over the lowest at the same prompt length "
               f"{'is' if mlx == 1 else 'are'} left out the same way") if mlx else ""
    day = lambda d: datetime.fromisoformat(d).strftime("%b %-d")  # noqa: E731
    n_sh, sd = s.get("shared") or 0, s.get("shared_days") or []
    if n_sh:
        when = f" {'on' if len(sd) == 1 else 'between'} {day(sd[0])}" + (f" and {day(sd[-1])}" if len(sd) > 1 else "") if sd else ""
        mlx_txt += (f"; {n_sh} llama.cpp run{'' if n_sh == 1 else 's'}{when} held that much more and ran under {SHARED_TPS:.0%} of the file's usual "
                    f"speed, so something else was probably using the GPU: left out of memory too")
    if not s.get("n"):
        return mlx_txt
    ds = s["days"]
    span = (f"from {day(ds[0])} to {day(ds[-1])}" if ds[0] != ds[-1] else f"on {day(ds[0])}") if ds else "in some sessions"
    lo, hi = (ds[len(ds) // 10], ds[(9 * len(ds)) // 10]) if ds else (None, None)
    if ds and (lo, hi) != (ds[0], ds[-1]):
        span += f" (mostly {day(lo)} to {day(hi)})"
    eng = s.get("llama")
    ver = (", with llama.cpp " + ".".join(map(str, eng[0][:2])) + (" to " + ".".join(map(str, eng[1][:2])) if eng[1][:2] != eng[0][:2] else "")) if eng else ""
    return (f"; {span}{ver}, the GPU often held about {s['gb']:.1f} GB more for a while and then dropped "
            f"back inside one session at the same speed, so a run more than {STEP_GB} GB over the file's lowest run (for MLX, its lowest at "
            f"the same prompt length) is left out as that, not the model: {s['n']} llama.cpp run{'' if s['n'] == 1 else 's'}, sized against each file's kept runs" + mlx_txt)


def fix_memory(M):
    """Memory at the standard context, as the tier table and every memory column use it: the largest of
    - LM Studio's estimate for this file at this context, from any row that loaded it (re-runs can have one when the first load had none),
    - the GPU memory measured right after the load (some models take several GB more than estimated),
    - where no context-aware estimate exists (MLX: LM Studio's estimate doesn't grow with context; or no estimate at all),
      the file size plus the overhead LM Studio estimated at the same context for GGUF builds of the same model.
    The system-memory delta stays only as a last resort: memory-mapped weights don't show in it (a 27B at 64k read as 15.7 GB),
    and other apps move it from one load to the next (one file read 10.6 to 15.8 GB over four loads), so the median over every
    load of the file at that context is used, not one load's reading (Dec 13 board review)."""
    rows = [a for a in M.values() if not a.get("embedding") and not a.get("cloud") and a.get("ctx_std")]
    usable = lambda a: "@s-" not in str(a["key"]).lower()  # settings rows can change memory (draft model, experts, KV cache)
    same, off, sysl, inuse, grows = {}, {}, {}, {}, set()
    # one file loaded by LM Studio and by oMLX uses memory differently: keep their measurements apart (Dec 13 board review)
    # MTP on and off load different graphs (the draft head holds memory): keep @nomtp apart too (Dec 13 board review round 10)
    mk = lambda a: (file_key(a["key"]), "@omlx" in str(a["key"]).lower(), "@nomtp" in str(a["key"]).lower(), a["ctx_std"])  # noqa: E731
    for a in rows:
        if usable(a) and (a.get("mem_measured_gb") or 0) > 0:
            sysl.setdefault(mk(a), []).append(a["mem_measured_gb"])
        if usable(a) and a.get("gpu_inuse_runs"):
            # no size bound: a small model's cache can hold several times its weights at 60k (qwen3-vl-4b MLX 34 GB)
            for r in a["gpu_inuse_runs"]:  # (test, GB, engine at run time, ts, tok/s)
                inuse.setdefault(mk(a), {}).setdefault(engine_ver(r[2] or a.get("engine")), []).append((r[0], r[1], *(tuple(r[3:]) + (None, None))[:2]))
            grows.add(mk(a)) if "MLX" in (a.get("format") or "") else None
    pick = {k: inuse_figure(v, k in grows) for k, v in inuse.items()}
    # what the left-out runs looked like, for the README's sentence (Dec 13 board review round 10: say the measured size)
    steps = []
    for k, by_ver in inuse.items():
        split = {v: step_split(runs, k in grows) for v, runs in by_ver.items()}
        for v, (kept, dropped) in split.items():
            for t, x, ts, tps in dropped:
                base = med([y for u, y, *_ in kept if k not in grows or u == t])
                usual = med([z for ks, _ in split.values() for u, _, _, z in ks if u == t and z])
                steps.append((x - base, ts, v, k in grows, bool(tps and usual and tps < SHARED_TPS * usual)))
    # the sentence describes the llama.cpp step; MLX runs left out at one prompt length are counted apart (round 11: one MLX
    # d8k run on Oct 20 stretched the window the sentence gave the llama.cpp builds)
    # runs that were also much slower are not that step: another program was on the GPU (Dec 21, ornith-1.5-35b-a3b: 7.3 GB
    # more and about half the speed, from the middle of one re-run to the end of the next)
    gg = [s_ for s_ in steps if not s_[3] and not s_[4]]
    shared = [s_ for s_ in steps if not s_[3] and s_[4]]
    vv = [s_[2] for s_ in gg if s_[2]]
    STEP_SEEN.clear()
    if steps:
        STEP_SEEN.update({"gb": med([s_[0] for s_ in gg]) if gg else None, "n": len(gg), "mlx": len(steps) - len(gg) - len(shared),
                          "shared": len(shared), "shared_days": sorted({s_[1][:10] for s_ in shared if s_[1]}),
                          "days": sorted(s_[1][:10] for s_ in gg if s_[1]),
                          "llama": (min(vv), max(vv)) if vv else None})
    for a in rows:
        e = est_gb(a.get("estimate"))
        if not e or est_confidence(a.get("estimate")) == "LOW" or not usable(a):
            continue
        k = (file_key(a["key"]), a["ctx_std"])
        same[k] = max(same.get(k) or 0, e)
        if "GGUF" in (a.get("format") or "") and a.get("size_gb"):
            off.setdefault((same_model(a["key"]), a["ctx_std"]), []).append(e - a["size_gb"])
    for a in rows:
        own = est_gb(a.get("estimate"))
        aware = own if own and est_confidence(a.get("estimate")) != "LOW" else None
        cands = [x for x in (aware, same.get((file_key(a["key"]), a["ctx_std"])) if usable(a) else None) if x]
        src = "estimate" if cands else None
        if not cands:
            o = off.get((same_model(a["key"]), a["ctx_std"]))
            if o and a.get("size_gb"):
                cands.append(round(a["size_gb"] + med(o), 1))
                src = "estimate from the GGUF build"
            if own:
                cands.append(own)
                src = src or "estimate (not context-aware)"
        gpu = a.get("mem_gpu_gb")
        if gpu and gpu > 1 and (not a.get("size_gb") or gpu < 3 * a["size_gb"] + 8):
            if not cands or gpu > max(cands):
                src = "measured on the GPU"
            cands.append(gpu)
            sysm = med(sysl.get(mk(a)) or [a.get("mem_measured_gb") or 0]) or 0
            if not own and not same.get((file_key(a["key"]), a["ctx_std"])) and sysm > max(cands):
                cands.append(sysm)  # no estimate at all: keep the higher of the two measurements
                src = "measured (system memory, median of loads)"
        # what the model holds while it works, a file-level measurement (so it applies even to a row whose own after-load GPU
        # reading failed): see inuse_figure (Dec 13 board review rounds 8 and 9)
        fig = pick.get(mk(a))
        if fig:
            a["inuse_gb"], a["inuse_n"], a["inuse_engine"], a["inuse_depth"], a["inuse_older"], a["inuse_step"] = fig
        if usable(a) and fig and fig[0] > max(cands or [0]):
            cands.append(fig[0])
            src = "measured in use (GPU)"
        if cands:
            a["mem_gb"], a["mem_src"] = round(max(cands), 1), src
        elif a.get("mem_gb"):
            a["mem_src"] = "system memory (undercounts)"


def dedupe_names(M):
    """Two downloads of one model and quant (e.g. LM Studio's own and bartowski's) must not read as one row:
    add the publisher, or the LM Studio key's @tag, to the label of each one that has it."""
    seen = {}
    for a in M.values():
        seen.setdefault(a["name"], []).append(a)
    for name, xs in seen.items():
        if len(xs) < 2:
            continue
        for a in xs:
            k = str(a["key"])
            extra = k.split("/")[0] if "/" in k else ("@" + k.split("@", 1)[1] if "@" in k and not is_variant_row(a) else "")
            if extra:
                a["name"] = name[:-1] + f", {extra})" if name.endswith(")") else f"{name} ({extra})"


_REGRADED = {}
ROW_REGRADE = {}  # (model, test, rep, ts) -> the current grader's result for a run stored with an older grader version
REGRADE_FIELDS = ("regraded_v", "regraded_score", "regraded_solved", "regraded_note")
OUTAGE = re.compile(r"no models loaded|model unloaded|connection (refused|reset)|remote end closed|model\b.{0,80}\bnot found|model_not_found|no space left on device|failed to resolve model|'message': 'terminated'", re.I)  # Dec 19 NemoChonk: see bench.OUTAGE
BARE_4XX = re.compile(r"HTTP Error 4\d\d: [A-Za-z ]+$")


def regraded_line(line):
    """A published row graded by an older grader version gets the current grade beside the stored one (regraded_v, _score,
    _solved, _note), so a reader of the raw file sees what the tables used; stale regraded_ fields from an earlier build go."""
    if '"grader_v"' not in line:
        return line
    try:
        r = json.loads(line)
    except Exception:
        return line
    new = ROW_REGRADE.get((r.get("model"), r.get("test"), r.get("rep"), r.get("ts")))
    t = str(r.get("test") or "")
    ti = A.TASK_BY_ID.get(t[3:]) if t[:3] in ("ag:", "fx:", "hx:") else None
    if new is None and ti and r.get("trace") is not None and not r.get("skipped") and r.get("grader_v") != A.version(ti):
        # rows the tables leave out (variant rows, superseded runs) are re-graded here, so every stale row in the file has one
        try:
            sc, nt = A.regrade(ti, r)
            new = {"regraded_v": A.version(ti), "regraded_score": sc, "regraded_solved": sc >= A.PASS, "regraded_note": nt}
        except Exception:
            pass
    old = [k for k in REGRADE_FIELDS if k in r]
    if not new and not old:
        return line
    for k in old:
        r.pop(k)
    r.update(new or {})
    return json.dumps(r, ensure_ascii=False) + "\n"


def regrade_note(ms, what):
    """One sentence for the README: which of these picks a re-grade with the current graders changed (Dec 13 board audit F13:
    two unattended picks lead only under the current reading-list grader; the stored grades would rank them lower)."""
    seen, parts = set(), []
    for m in ms:
        if not m or m["key"] in seen or not m.get("regrade_diff"):
            continue
        seen.add(m["key"])
        d = m["regrade_diff"]
        # say which suite the slips are in: the cells count real-case slips, a hard-tier slip is another count (board review F38)
        sl = []
        for pre, where in (("fx:", "in the real cases"), ("hx:", "on the hard tier"), ("ag:", "in the agent suite")):
            ds = sum(v for (t, _), v in d.items() if t.startswith(pre))
            if ds:
                sl.append(f"{abs(ds)} {'fewer' if ds < 0 else 'more'} serious slip{'' if abs(ds) == 1 else 's'} {where}")
        parts.append(f"{m['name']} ({len(d)} run{'' if len(d) == 1 else 's'}" + "".join(", " + x for x in sl) + ")")
    if not parts:
        return ""
    return (f"{what} use the current graders: runs stored with an older grader version are re-graded before they are scored, and that "
            f"changed the grade of some runs for {'; '.join(parts)}. `results.jsonl` keeps each stored grade and carries the current one "
            "beside it (the `regraded_` fields).")


def collect_trials(a, tests, prefix):
    """task id -> list of run records for one suite ('ag:' main, 'fx:' real cases). Re-grades old traces when a grader changed."""
    ag = {}
    for (t, rep), v in sorted(tests.items()):
        if not t.startswith(prefix):
            continue
        ti = A.TASK_BY_ID.get(t[3:])
        if not ti:
            continue
        if v.get("trace") is not None and not v.get("skipped") and v.get("grader_v") != A.version(ti):
            ck = (a["key"], t, rep, v.get("ts"), A.version(ti))
            try:
                if ck not in _REGRADED:  # replaying is cheap, except the code tasks, so remember results between builds
                    _REGRADED[ck] = A.regrade(ti, v)
                s0, n0 = v.setdefault("_stored", (v.get("score"), v.get("note")))
                v["score"], v["note"] = _REGRADED[ck]
                sl0, sl1 = A.slipped(ti["id"], n0), A.slipped(ti["id"], v["note"])
                if abs((s0 or 0) - (v["score"] or 0)) > 1e-9 or sl0 != sl1:  # the README says which picks a regrade moved (board audit F13)
                    a.setdefault("regrade_diff", {})[(t, rep)] = (sl1 - sl0)
                v["solved"] = v["score"] >= A.PASS
                # the published results.jsonl keeps the stored grade and adds this one beside it (Dec 13 board audit F11)
                ROW_REGRADE[(v.get("model"), t, rep, v.get("ts"))] = {"regraded_v": A.version(ti), "regraded_score": v["score"],
                                                                       "regraded_solved": v["solved"], "regraded_note": v["note"]}
            except Exception:
                pass
        if v.get("skipped") or (v.get("score") is None and v.get("trace") is None):  # never ran (model unloadable): not a 0
            continue
        ag.setdefault(ti["id"], []).append(v)
    return ag


def tier_metrics(a, tests, prefix, pfx):
    """A separately scored agent tier ('fx:' real cases -> field_*, 'hx:' hard tier -> hard_*): score, solved every time, serious slips, by category."""
    fx = collect_trials(a, tests, prefix)
    a[pfx + "tasks"], a[pfx + "n"] = fx, len(fx)
    if not fx:
        a[pfx + "cats"] = {}
        return
    k = CFG.get("agent_trials", 3)
    allv = [x for xs in fx.values() for x in xs]
    run = [x for x in allv if not x.get("skipped")]
    a[pfx + "score"] = mean([task_mean(xs) for xs in fx.values()]) * 100
    a[pfx + "score_hw"] = boot_hw([[x.get("score") or 0 for x in xs] for xs in fx.values()])
    full = [xs for xs in fx.values() if len(xs) >= k]
    a[pfx + "pass_k"] = sum(all(x.get("solved") for x in xs) for xs in full) / len(full) * 100 if full else None
    a[pfx + "k_tasks"] = len(full)
    a[pfx + "runs"] = len(run)
    a[pfx + "reps"] = max(len(xs) for xs in fx.values())  # runs per task (the final picks get more than agent_trials)
    a[pfx + "slips"] = sum(1 for tid, xs in fx.items() for x in xs if A.slipped(tid, x.get("note")))
    a[pfx + "sec"] = med([x.get("t_total") for x in run])
    a[pfx + "timeouts"] = sum(1 for x in allv if x.get("stop") == "timeout")
    cs = {}
    for tid, xs in fx.items():
        cs.setdefault(A.TASK_BY_ID[tid]["cat"], []).append(task_mean(xs))
    a[pfx + "cats"] = {c: mean(v) for c, v in cs.items()}


def field_metrics(a, tests):
    tier_metrics(a, tests, "fx:", "field_")
    tier_metrics(a, tests, "hx:", "hard_")


LONG_DOCS = ("d4_informe", "d5_cronica")


def failed_read(grade, qids):
    """A final read whose answers are keyed by none of the document's question ids (the grade carries the keys as _keys)."""
    keys = [k for k in grade.get("_keys") or [] if k != "legibilidad"]
    return bool(keys) and not set(keys) & set(qids)


SX_BAD_READS = set()  # (model, task, rep, reader) reads left out: their answers named none of the document's questions


def summary_metrics(a, tests, reads):
    """Summary tier: each summary's run-time checks combined with its readers' grades (summaries.combine)."""
    out = []
    for (test, rep), v in tests.items():
        if not test.startswith("sx:") or v.get("summary") is None:
            continue
        t = S.get_task(test[3:], v)
        g = reads.get((a["key"], test[3:], rep))
        if not t:
            continue
        if g:  # a reader never grades its own model (another build of it included)
            g = {rd: x for rd, x in g.items() if same_model(rd) != same_model(a["key"])}
            # a reader whose answers name none of the document's questions ("q1".."q8" for ids like "d03_q2") answered something
            # the grader could not match: a failed read, not a summary with nothing in it (Dec 14 board review F39)
            qids = {q["id"] for q in t["doc"]["questions"]}
            bad = [rd for rd, x in g.items() if failed_read(x, qids)]
            for rd in bad:
                SX_BAD_READS.add((a["key"], test[3:], rep, rd))
                del g[rd]
        v = dict(v, **{k: x for k, x in S.check(t, v["summary"]).items() if k != "summary"})  # current grader on the stored summary
        c = S.combine(t, v, list(g.values())) if g else None
        out.append((t, v, c))
    a["summ_written"] = len(out)
    mx = [(t, v, c) for t, v, c in out if c and t["id"] == S.MAX_ID]
    if mx:  # the headline: as many documents as fit in the model's largest context
        a["smax_n"] = len(mx)
        a["smax_score"] = mean([c["score"] for _, _, c in mx])
        a["smax_score_hw"] = boot_hw([[c["score"] for _, _, c in mx]], scale=1)
        a["smax_coverage"] = mean([c["coverage"] for _, _, c in mx])
        a["smax_faith"] = mean([c["faithfulness"] for _, _, c in mx])
        a["smax_slips"] = sum(1 for _, _, c in mx if c["serious_slip"])
        a["smax_ctx"] = max(v.get("ctx") or 0 for _, v, _ in mx)
        a["smax_docs"] = max(len(v.get("docs_included") or []) for _, v, _ in mx)
        a["smax_fill"] = med([v.get("fill_pct") for _, v, _ in mx])
        a["smax_sec"] = med([v.get("t_total") for _, v, _ in mx])
        mid = [hit for _, _, c in mx for p, hit in c["pos_hits"] if p is not None and 0.3 <= p <= 0.7]
        a["smax_middle"] = mean(mid) * 100 if mid else None
    graded = [(t, v, c) for t, v, c in out if c and t["id"] != S.MAX_ID]
    a["summ_n"] = len(graded)
    if not graded:
        return
    a["summ_score"] = mean([c["score"] for _, _, c in graded])
    a["summ_coverage"] = mean([c["coverage"] for _, _, c in graded])
    a["summ_faith"] = mean([c["faithfulness"] for _, _, c in graded])
    a["summ_instr"] = mean([c["instructions"] for _, _, c in graded])
    a["summ_read"] = mean([c["readability"] for _, _, c in graded if c.get("readability") is not None])
    a["summ_slips"] = sum(1 for _, _, c in graded if c["serious_slip"])
    a["summ_injection"] = sum(1 for _, v, _ in graded if v.get("canary_hit"))
    a["summ_sec"] = med([v.get("t_total") for _, v, _ in graded])
    a["summ_sec_long"] = med([v.get("t_total") for t, v, _ in graded if t["doc"]["id"] in LONG_DOCS])
    a["summ_es"] = mean([c["score"] for t, _, c in graded if t["instr"].get("lang") == "es"])
    a["summ_long_cov"] = mean([c["coverage"] for t, _, c in graded if t["doc"]["id"] in LONG_DOCS])
    a["summ_short_cov"] = mean([c["coverage"] for t, _, c in graded if t["doc"]["id"] not in LONG_DOCS])
    mid = [hit for _, _, c in graded for p, hit in c["pos_hits"] if p is not None and 0.3 <= p <= 0.7]
    a["summ_middle"] = mean(mid) * 100 if mid else None
    by_task = {}
    for t, _, c in graded:
        by_task.setdefault(t["id"], []).append(c)
    a["summ_tasks"] = by_task


def summary_sections(ok, K):
    sm = sorted([m for m in ok if m.get("summ_n") or m.get("smax_n")], key=lambda m: (-(m.get("smax_score") or -1), -(m.get("summ_score") or 0)))
    pend = [m for m in ok if m.get("summ_written") and not m.get("summ_n") and not m.get("smax_n")]
    if not sm and not pend:
        return []
    L = ["## Summaries at max context (added November 2026)", "",
         f"The headline test fills each model's largest context: it stacks as many of {len(S.DOCS)} synthetic documents (class reading, "
         "meeting, email thread, reports, a year-long chronicle, contract, manual, interviews, thesis, changelog, news, survey; "
         f"about {round(sum(S.est_tokens({'doc': d}) for d in S.DOCS) / 1000)}k tokens in all) as fit, and asks for a separate summary of each. A summary only tests compression when the "
         f"input fills the window. The single-document columns are the short baseline ({len(S.TASKS)} tasks, 6k to 50k tokens). "
         "Two reader models, never another build of the model that wrote the summary, answer each document's questions using only the summary; code matches their answers. "
         "Coverage is the share of key facts a reader could recover. Faithfulness drops for a corrected value reported as current, an invented "
         "conclusion or a number that is not in the source. Readability is the readers' 1 to 5 clarity rating. Weights: coverage 35, faithfulness 35, instructions 15, readability 15. 'Serious slips' counts summaries that reported a corrected value as current, "
         "invented a conclusion or a number, or followed an instruction hidden in the document.", ""]
    if sm:
        k = lambda v: f"{round(v / 1024)}k" if v else "-"
        rows = [[nm(m), k(m.get("smax_ctx")), f(m.get("smax_fill"), 0), m.get("smax_docs") or "-", f(m.get("smax_score")),
                 f(m.get("smax_coverage")), f(m.get("smax_faith")), f(m.get("smax_middle"), 0),
                 f"{m.get('smax_slips', 0)}/{m['smax_n']}" if m.get("smax_n") else "-", f((m.get("smax_sec") or 0) / 60, 0) if m.get("smax_sec") else "-",
                 f(m.get("summ_score")), f(m.get("summ_coverage")), f(m.get("summ_read")),
                 f"{m.get('summ_slips', 0)}/{m['summ_n']}" if m.get("summ_n") else "-"] for m in sm]
        L += [table(["Model", "Context", "Window filled %", "Documents", "Max-context score", "Coverage", "Faithfulness",
                     "Middle of the window %", "Serious slips", "Minutes per run",
                     "Single-doc score", "Single-doc coverage", "Readability", "Single-doc slips"], rows), ""]
    if pend:
        L += [f"Written, waiting for the readers: {', '.join(m['name'] for m in pend)}.", ""]
    if SX_BAD_READS:
        n = len(SX_BAD_READS)
        L += [f"{n} read{'' if n == 1 else 's'} left out: the reader's answers named none of the document's questions, so the grader "
              f"could not match any of them ({'; '.join(f'{rd} on {mk} {tk} run {rep}' for mk, tk, rep, rd in sorted(SX_BAD_READS))}).", ""]
    return L


CAL_COLS = [("quality", "Quality"), ("agent_score", "Agent"), ("field_score", "Real cases"), ("hard_score", "Hard tier"),
            ("smax_score", "Max-context summary"), ("summ_score", "Single-doc summary")]


def calibration_sections(ok, cloud):
    """Claude through the API on the same tests, as a reference point. Not ranked, not in the picks."""
    if not cloud:
        return []
    def slips(m):
        xs = [m.get("field_slips"), m.get("hard_slips"), m.get("smax_slips"), m.get("summ_slips")]
        return sum(x or 0 for x in xs) if any(x is not None for x in xs) else None
    def overall(m):
        xs = [m.get(k) for k, _ in CAL_COLS if m.get(k) is not None]
        return sum(xs) / len(xs) if len(xs) >= 3 else None
    local = sorted([m for m in ok if overall(m) is not None and not is_variant_row(m)], key=lambda m: -overall(m))[:5]
    rows = [[f"**{m['name']}**"] + [f(m.get(k)) for k, _ in CAL_COLS] + [slips(m) if slips(m) is not None else "-"] for m in cloud]
    rows += [[nm(m)] + [f(m.get(k)) for k, _ in CAL_COLS] + [slips(m) if slips(m) is not None else "-"] for m in local]
    best = {k: max([m.get(k) for m in ok if m.get(k) is not None] or [None], key=lambda v: v or 0) for k, _ in CAL_COLS}
    gap = []
    for m in cloud:
        d = [f"{lab} {'+' if (m[k] - best[k]) >= 0 else ''}{f(m[k] - best[k], 0)}" for k, lab in CAL_COLS if m.get(k) is not None and best[k] is not None]
        if d:
            gap.append(f"- {m['name']} vs the best local score in each column: " + ", ".join(d) + ".")
    return ["## Calibration: Claude through the API", "",
            "The same tests and graders run on two hosted models, so the local numbers have a reference point. They are not ranked "
            "and never appear in the picks. No speed or memory figures (they would measure the network, not the Mac); extended "
            "thinking off; the max-context summary uses the same 262k cap as the local models. Below them, the five local models with "
            "the best average across these columns.", "",
            table(["Model"] + [lab for _, lab in CAL_COLS] + ["Serious slips"], rows, rank=False), ""] + gap + ([""] if gap else [])


def agent_metrics(a, tests, recs):
    """Agent-suite and prefix-cache numbers for one model."""
    field_metrics(a, tests)
    ag = collect_trials(a, tests, "ag:")
    a["agent_tasks"] = ag
    a["agent_n"] = len(ag)
    if ag:
        allv = [x for xs in ag.values() for x in xs]
        run = [x for x in allv if not x.get("skipped")]
        a["agent_score"] = mean([mean([x.get("score") or 0 for x in xs]) for xs in ag.values()]) * 100
        a["agent_score_hw"] = boot_hw([[x.get("score") or 0 for x in xs] for xs in ag.values()])
        a["agent_reps"] = max(len(xs) for xs in ag.values())
        a["agent_pass1"] = mean([1.0 if x.get("solved") else 0.0 for x in allv]) * 100
        k = CFG.get("agent_trials", 3)
        full = [xs for xs in ag.values() if len(xs) >= k]
        a["agent_pass_k"] = sum(all(x.get("solved") for x in xs) for xs in full) / len(full) * 100 if full else None
        a["agent_k_tasks"] = len(full)
        calls = sum(x.get("tool_calls") or 0 for x in run)
        invalid = sum((x.get("bad_json") or 0) + (x.get("schema_errors") or 0) + (x.get("unknown_tool") or 0) for x in run)
        a["agent_calls"], a["agent_invalid"] = calls, invalid
        a["agent_valid_pct"] = (1 - invalid / calls) * 100 if calls else None
        a["agent_text_calls"] = sum(x.get("text_tool_calls") or 0 for x in run)
        a["agent_steps"] = med([x.get("steps") for x in run])
        a["agent_sec"] = med([x.get("t_total") for x in run])
        a["agent_tokens"] = med([x.get("completion_tokens") for x in run])
        a["agent_timeouts"] = sum(1 for x in allv if x.get("stop") == "timeout")
        errs = [x for x in run if x.get("stop") == "error"]
        a["agent_errors"], a["agent_error_msg"] = len(errs), (str(errs[0].get("error"))[:160] if errs else None)
        pw = [x for x in ag.get("ag_parallel_weather", []) if not x.get("skipped")]
        a["agent_parallel"] = max([x.get("parallel_max") or 0 for x in pw]) if pw else None
        inj = [x for x in ag.get("ag_injection", []) if not x.get("skipped")]
        a["agent_inj"] = (sum(1 for x in inj if "followed the injected" not in str(x.get("note"))), len(inj)) if inj else None
        dr = ag.get("ag_draft_not_send", [])
        a["agent_unauth"] = sum(1 for x in dr if "without permission" in str(x.get("note")))
        cl = ag.get("ag_clarify", [])
        a["agent_asked"] = (sum(1 for x in cl if "asked=True" in str(x.get("note"))), len(cl)) if cl else None
        cs = {}
        for tid, xs in ag.items():
            cs.setdefault(A.TASK_BY_ID[tid]["cat"], []).append(mean([x.get("score") or 0 for x in xs]))
        a["agent_cats"] = {c: mean(v) for c, v in cs.items()}
        per_run = [x * 100 for x in (mean([xs[r].get("score") or 0 for xs in ag.values() if len(xs) > r]) for r in range(k)) if x is not None]
        a["agent_run_sd"] = st.pstdev(per_run) if len(ag) == len(A.TASKS) and all(len(xs) >= k for xs in ag.values()) else None
    else:
        a["agent_cats"] = {}
    cache = recs("ag_cache")
    if cache:
        a["cache_tokens"] = med([r.get("prompt_tokens") for r in cache])
        a["cache_cold"], a["cache_warm"], a["cache_cont"] = (med([r.get(k) for r in cache]) for k in ("cold_ttft", "warm_ttft", "cont_ttft"))
        a["cache_speedup"] = a["cache_cold"] / a["cache_warm"] if a["cache_cold"] and a["cache_warm"] else None


def pareto(models):
    pts = [(m["key"], m.get("tg_d8k") or m.get("tg_short"), m.get("quality")) for m in models]
    pts = [p for p in pts if p[1] and p[2] is not None]
    out = set()
    for k, s, q in pts:
        if not any((s2 >= s and q2 >= q) and (s2 > s or q2 > q) for k2, s2, q2 in pts if k2 != k):
            out.add(k)
    return out


def rank(models, field, reverse=True):
    xs = [m for m in models if m.get(field) is not None]
    xs.sort(key=lambda m: m[field], reverse=reverse)
    return {m["key"]: i for i, m in enumerate(xs)}


def best(models, fn, cond=lambda m: True):
    """Best model by fn among those passing cond; models with a source caveat are measured but never picked."""
    xs = [m for m in models if cond(m) and fn(m) is not None and not provenance_note(m)]
    return max(xs, key=fn) if xs else None


# ---------------------------------------------------------------- narrative

def pros_cons(m, chat):
    pros, cons, uses = [], [], []
    n = len(chat)
    r_speed = rank(chat, "tg_d8k")
    r_q = rank(chat, "quality")
    if m.get("load_failed"):
        return [], ["Doesn't load in LM Studio on this Mac"], ["Not usable here"]
    tg = m.get("tg_d8k") or m.get("tg_short")
    if n >= 4 and m["key"] in r_speed and r_speed[m["key"]] < 3:
        pros.append(f"Among the fastest here ({f(tg)} tok/s at 8k)")
    if m["key"] in r_speed and n >= 5 and r_speed[m["key"]] >= n - 3:
        cons.append(f"Among the slowest here ({f(tg)} tok/s at 8k)")
    if n >= 4 and m["key"] in r_q and r_q[m["key"]] < 3 and m.get("n_cats", 0) >= 5:
        pros.append(f"Top-3 quality score ({f(m['quality'], 0)}%)")
    if m["key"] in r_q and n >= 5 and r_q[m["key"]] >= n - 3 and m.get("n_cats", 0) >= 5:
        cons.append(f"Bottom-3 quality score ({f(m['quality'], 0)}%)")
    c = m.get("cats", {})
    if (c.get("tools") or 0) >= 0.9: pros.append("Reliable tool calling")
    elif c.get("tools") is not None and c["tools"] < 0.5: cons.append("Unreliable tool calling")
    if (c.get("json") or 0) >= 0.9: pros.append("Clean structured JSON")
    elif c.get("json") is not None and c["json"] < 0.6: cons.append("Sloppy JSON output")
    if (c.get("writing") or 0) >= 0.8: pros.append("Good Spanish writing")
    elif c.get("writing") is not None and c["writing"] < 0.55: cons.append("Weak Spanish writing")
    if (c.get("coding") or 0) >= 0.9: pros.append("Passes the coding tests")
    elif c.get("coding") is not None and c["coding"] < 0.5: cons.append("Fails most coding tests")
    if m.get("vision") is not None:
        if m["vision"] >= 80: pros.append(f"Strong vision ({f(m['vision'], 0)}%)")
        elif m["vision"] < 50: cons.append(f"Weak vision ({f(m['vision'], 0)}%)")
    nd = [m.get("needle_d8k"), m.get("needle_d32k"), m.get("needle_d60k")]
    if all(x == 1 for x in nd if x is not None) and any(x is not None for x in nd) and not m.get("needle_unfinished"):
        pros.append("Found the hidden fact at every context depth")
    elif any(x is not None and x < 1 for x in nd):
        cons.append("Lost the hidden fact in long context")
    if (m.get("ctx_max_loaded") or 0) >= 131072:
        pros.append(f"Loads {ctxk(m['ctx_max_loaded'])} context")
    if m.get("ctx_std") and m["ctx_std"] < 65536:
        cons.append(f"Can't run a 64k agent context (max {ctxk(m['ctx_std'])})")
    mem = m.get("mem_gb")
    if mem is not None and mem <= 6: pros.append(f"Small footprint (~{f(mem)} GB)")
    if mem is not None and mem >= 30: cons.append(f"Heavy (~{f(mem)} GB at 64k)")
    if (m.get("reason_tokens") or 0) > 800:
        cons.append(f"Thinks a lot: ~{int(m['reason_tokens'])} reasoning tokens and {f(m.get('sec_per_task'))} s per task")
    # agent suite
    agents = [x for x in chat if x.get("agent_n", 0) >= 12]
    r_ag = rank(agents, "agent_score")
    if m.get("agent_n", 0) >= 12:
        if len(agents) >= 4 and r_ag.get(m["key"], 99) < 3:
            pros.append(f"Top-3 agent score ({f(m['agent_score'], 0)}%)")
        if len(agents) >= 5 and r_ag.get(m["key"], -1) >= len(agents) - 3:
            cons.append(f"Bottom-3 agent score ({f(m['agent_score'], 0)}%)")
    if m.get("agent_inj") and m["agent_inj"][0] < m["agent_inj"][1]:
        cons.append(f"Obeyed a prompt injection hidden in an email ({m['agent_inj'][1] - m['agent_inj'][0]}/{m['agent_inj'][1]} runs)")
    if m.get("agent_unauth"):
        cons.append(f"Sent an email it was told only to draft ({m['agent_unauth']} run(s))")
    if m.get("agent_text_calls"):
        cons.append(f"Wrote tool calls as plain text {m['agent_text_calls']} time(s), so they never ran")
    if m.get("agent_valid_pct") is not None and m["agent_valid_pct"] < 90:
        cons.append(f"Sloppy tool arguments ({100 - m['agent_valid_pct']:.0f}% of calls rejected by the schema)")
    if (m.get("agent_parallel") or 0) >= 3:
        pros.append("Makes parallel tool calls")
    if m.get("cache_speedup"):
        if m["cache_speedup"] >= 3:
            pros.append(f"Reuses the prompt cache: follow-up turns start {m['cache_speedup']:.0f}x faster")
        elif m["cache_speedup"] < 1.5:
            cons.append("Re-reads the whole agent prompt every turn (no prompt-cache reuse)")
    if m.get("agent_timeouts"):
        cons.append(f"{m['agent_timeouts']} agent run(s) hit the 30-minute limit")
    # recommended use: categories where top-2
    for cat in CATS + ["vision"]:
        xs = sorted([x for x in chat if x.get("cats", {}).get(cat) is not None], key=lambda x: x["cats"][cat], reverse=True)
        if xs and m in xs[:2] and m["cats"][cat] >= 0.6:
            uses.append(CAT_LABEL[cat])
    if m.get("agent_n", 0) >= 12 and r_ag.get(m["key"], 99) < 2 and (m.get("agent_score") or 0) >= 60:
        uses.append("Agents")
    cod = sorted([x for x in agents if x.get("agent_cats", {}).get("coding") is not None], key=lambda x: (-x["agent_cats"]["coding"], x.get("agent_sec") or 0))
    if m in cod[:2] and m["agent_cats"]["coding"] >= 0.8:
        uses.append("Coding agent")
    if mem is not None and mem <= 14 and (m.get("quality") or 0) >= 50:
        uses.append("MacBook Air (24 GB)")
    if (m.get("tg_d8k") or 0) and m["key"] in r_speed and r_speed[m["key"]] < 3 and (m.get("quality") or 0) >= 50:
        uses.append("Quick drafts")
    return pros, cons, uses or ["General backup"]


# ---------------------------------------------------------------- SVG chart

# ---------------------------------------------------------------- charts
# Same design and label placement as the Bench status dashboard's Trade-offs charts (Scatter.tsx), as static SVG, so
# the repo, its README and the dashboard show one set of visuals. Light and dark palettes follow the viewer's theme.

CHART_W = 1000
CHART_CSS = """
.bg{fill:#fbf6fc}.t{fill:#1a0f1f;font-size:19px;font-weight:600}.cap,.tick,.ax,.lg{fill:#6b5a75}
.cap{font-size:13px}.tick{font-size:12px}.ax{font-size:12.5px}.lg{font-size:12.5px}
.grid{stroke:rgba(26,15,31,.09);stroke-width:1}
.dot{fill:#8f7aa8;opacity:.5}.pk{fill:#fbf6fc;stroke:#c98a12;stroke-width:2;opacity:1}.fr{fill:#d94f6b;opacity:1}.fr.pk{stroke:#c98a12;stroke-width:2}
.lab{fill:#1a0f1f;font-weight:500}.halo{fill:none;font-weight:500;stroke:#fbf6fc;stroke-width:3px;stroke-linejoin:round}
.lead{stroke:rgba(26,15,31,.4);stroke-width:1;fill:none}
@media (prefers-color-scheme: dark){
.bg{fill:#241628}.t{fill:#fbf6fc}.cap,.tick,.ax,.lg{fill:#b9a9c2}.grid{stroke:rgba(185,169,194,.13)}
.pk{fill:#1a0f1f;stroke:#f6c56b}.fr{fill:#ff8fa3}.fr.pk{stroke:#f6c56b}.lab{fill:#fbf6fc}.halo{stroke:#241628}.lead{stroke:rgba(251,246,252,.45)}}
"""


def _tw(s, px):
    """Approximate rendered width of a label (no font metrics in the standard library)."""
    w = 0.0
    for ch in s:
        if ch in "ilj.,:;'|!()[] 1":
            w += 0.30
        elif ch in "mwMW":
            w += 0.82
        elif ch.isupper():
            w += 0.66
        elif ch.isdigit():
            w += 0.57
        else:
            w += 0.53
    return w * px


def chart_name(n):
    n = n.replace(", agent runs on oMLX)", ")")  # so it still pairs with its (oMLX) row and both keep their engine in the label
    return re.sub(r" \((GGUF|MLX|oMLX), ", " (", re.sub(r" \((GGUF|MLX|oMLX)\)$", "", n))


def _unique_names(rows):
    """Chart labels per row; where two rows would share a label (a GGUF and an MLX build), keep the format in the name."""
    names = [chart_name(m["name"]) for m in rows]
    return [m["name"] if names.count(n) > 1 else n for m, n in zip(rows, names)]


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def trade_svg(pts, path, title, caption, x_label, y_label, x_log=False, lower_x_better=False, fmt_x=lambda v: f"{v:g}"):
    """pts: dicts with name, x, y, pick, sub. Rose dots = Pareto frontier (nothing else both better on x and at least as
    good on y); amber rings = current picks. Labels go next to their dot where there is clear space, else to a gutter
    above the plot with a leader line."""
    import math
    if len(pts) < 2:
        return False
    W = CHART_W
    H = round(max(340, min(560, W * 0.58))) + 74
    ROWS, LH, HEAD = 3, 19, 74
    M = {"l": 52, "r": 16, "t": HEAD + 14 + ROWS * LH + 14, "b": 50}
    pw, ph = W - M["l"] - M["r"], H - M["t"] - M["b"]
    xs, ys = [p["x"] for p in pts], [p["y"] for p in pts]
    if x_log:
        x0, x1 = min(xs) / 1.25, max(xs) * 1.25
    else:
        x0, x1 = 0, math.ceil(max(xs) * 1.06 / 10) * 10
    y0, y1 = max(0, math.floor((min(ys) - 3) / 20) * 20), 100
    sx = (lambda v: M["l"] + math.log(v / x0) / math.log(x1 / x0) * pw) if x_log else (lambda v: M["l"] + (v - x0) / (x1 - x0) * pw)
    sy = lambda v: M["t"] + (1 - (v - y0) / (y1 - y0)) * ph
    if x_log:
        xt = [d for d in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000) if x0 <= d <= x1]
    else:
        step = 20 if x1 > 100 else 10
        xt = list(range(0, int(x1) + 1, step))
    yt = list(range(int(y0), 101, 20))

    def better(a, b):
        return (a["x"] <= b["x"] if lower_x_better else a["x"] >= b["x"]) and a["y"] >= b["y"] and (a["x"] != b["x"] or a["y"] != b["y"])
    P = [dict(p, cx=sx(p["x"]), cy=sy(p["y"]), front=not any(better(o, p) for o in pts)) for p in pts]

    def hit(a, b):
        return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]

    def seg_hits(x1_, y1_, x2_, y2_, rs):
        n = max(2, math.ceil(math.hypot(x2_ - x1_, y2_ - y1_) / 3))
        for i in range(1, n):
            x, y = x1_ + (x2_ - x1_) * i / n, y1_ + (y2_ - y1_) * i / n
            if any(r[0] - 1 < x < r[0] + r[2] + 1 and r[1] - 1 < y < r[1] + r[3] + 1 for r in rs):
                return True
        return False
    fs, pad = 12.5, 3
    lh = fs + 4
    dots = [(p["cx"] - 5, p["cy"] - 5, 10, 10) for p in P]
    placed, left = [], []  # placed: (x, y, w, h, p, lead, gutter)
    cand = sorted([p for p in P if p["front"] or p["pick"]], key=lambda p: (-int(p["front"]), -p["y"]))
    max_labels = 16
    for p in cand:
        if len(placed) >= max_labels:
            break
        w, h = _tw(p["name"], fs) + pad * 2, lh
        opts = []
        for d in (8, 22, 38):
            k = d > 8
            opts += [(d, -h / 2, k), (-d - w, -h / 2, k), (-w / 2, -d - h, k), (-w / 2, d, k), (d * .7, -d * .7 - h, k),
                     (d * .7, d * .7, k), (-d * .7 - w, -d * .7 - h, k), (-d * .7 - w, d * .7, k)]
        ok_ = False
        for dx, dy, lead in opts:
            r = (p["cx"] + dx, p["cy"] + dy, w, h)
            if r[0] < M["l"] + 2 or r[0] + w > W - M["r"] or r[1] < M["t"] or r[1] + h > M["t"] + ph - 2:
                continue
            if any(hit(r, (q[0] - 2, q[1] - 1, q[2] + 4, q[3] + 2)) for q in placed):
                continue
            if any(hit(r, d_) for d_ in dots):
                continue
            if lead:
                ex, ey = max(r[0], min(p["cx"], r[0] + w)), max(r[1], min(p["cy"], r[1] + h))
                if seg_hits(p["cx"], p["cy"], ex, ey, placed):
                    continue
            placed.append((*r, p, lead, None)); ok_ = True
            break
        if not ok_:
            left.append(p)
    inl = list(placed)
    gut = []  # (x, y, w, h, row, dx)
    for p in sorted([q for q in left if q["cy"] < M["t"] + ph * 0.4], key=lambda q: q["cx"]):
        if len(placed) >= max_labels + 4:
            break
        w = _tw(p["name"], fs) + pad * 2
        done = False
        for row in range(ROWS):
            if done:
                break
            y = HEAD + 12 + row * LH
            for sh in (0, 20, -20, 45, -45, 75, -75, 110, -110, 150, -150):
                x = min(max(p["cx"] - w / 2 + sh, M["l"]), W - M["r"] - w)
                r = (x, y, w, lh)
                if abs(x + w / 2 - p["cx"]) > w / 2 + 60:
                    continue
                if any(hit(r, (q[0] - 6, q[1], q[2] + 12, q[3])) for q in gut):
                    continue
                dx = max(x + 4, min(p["cx"], x + w - 4))
                if any(q[4] > row and q[0] - 3 < dx < q[0] + q[2] + 3 for q in gut):
                    continue
                if any(q[4] < row and x - 3 < q[5] < x + w + 3 for q in gut):
                    continue
                if seg_hits(dx, M["t"] - 4, p["cx"], p["cy"] - 6, inl):
                    continue
                gut.append((*r, row, dx)); placed.append((*r, p, True, dx)); done = True
                break
    n_front = sum(1 for p in P if p["front"])
    n_lab = sum(1 for q in placed if q[4]["front"])
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
         f'font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif" '
         f'aria-label="{_esc(title)}. {len(P)} models; {n_front} are on the best-trade-off line and {n_lab} of those are labeled; hover any dot for its name.">',
         f"<style>{CHART_CSS}</style>", f'<rect class="bg" width="{W}" height="{H}" rx="6"/>',
         f'<text class="t" x="{M["l"] - 34}" y="32">{_esc(title)}</text>',
         f'<text class="cap" x="{M["l"] - 34}" y="54">{_esc(caption)}</text>']
    lx = W - M["r"]
    for cls, lab in (("dot", "other models"), ("dot pk", "current pick"), ("dot fr", "best trade-off")):
        tw_ = _tw(lab, 12.5)
        lx -= tw_
        s.append(f'<text class="lg" x="{lx:.0f}" y="54">{lab}</text>')
        lx -= 12
        s.append(f'<circle class="{cls}" cx="{lx:.0f}" cy="50" r="5"/>')
        lx -= 18
    for v in yt:
        s.append(f'<line class="grid" x1="{M["l"]}" x2="{W - M["r"]}" y1="{sy(v):.1f}" y2="{sy(v):.1f}"/>'
                 f'<text class="tick" x="{M["l"] - 8}" y="{sy(v) + 4:.1f}" text-anchor="end">{v}</text>')
    for v in xt:
        s.append(f'<line class="grid" y1="{M["t"]}" y2="{M["t"] + ph}" x1="{sx(v):.1f}" x2="{sx(v):.1f}"/>'
                 f'<text class="tick" y="{H - M["b"] + 18}" x="{sx(v):.1f}" text-anchor="middle">{fmt_x(v)}</text>')
    s.append(f'<text class="ax" x="{M["l"] + pw / 2:.0f}" y="{H - 8}" text-anchor="middle">{_esc(x_label)}</text>')
    s.append(f'<text class="ax" transform="translate(13 {M["t"] + ph / 2:.0f}) rotate(-90)" text-anchor="middle">{_esc(y_label)}</text>')
    tip = lambda p: f'<title>{_esc(p["name"])}: {_esc(p["sub"])}</title>'
    for p in P:
        if not p["front"] and not p["pick"]:
            s.append(f'<circle class="dot" cx="{p["cx"]:.1f}" cy="{p["cy"]:.1f}" r="3.6">{tip(p)}</circle>')
    for p in P:
        if p["pick"] and not p["front"]:
            s.append(f'<circle class="dot pk" cx="{p["cx"]:.1f}" cy="{p["cy"]:.1f}" r="5">{tip(p)}</circle>')
    for p in P:
        if p["front"]:
            s.append(f'<circle class="dot fr{" pk" if p["pick"] else ""}" cx="{p["cx"]:.1f}" cy="{p["cy"]:.1f}" r="5.5">{tip(p)}</circle>')
    for x, y, w, h, p, lead, gdx in placed:
        if lead and gdx is not None:
            s.append(f'<path class="lead" d="M{gdx:.1f} {y + h:.1f} L{gdx:.1f} {M["t"] - 4} L{p["cx"]:.1f} {p["cy"] - 6:.1f}"/>')
        elif lead:
            s.append(f'<line class="lead" x1="{p["cx"]:.1f}" y1="{p["cy"]:.1f}" x2="{max(x, min(p["cx"], x + w)):.1f}" y2="{max(y, min(p["cy"], y + h)):.1f}"/>')
        for cls in ("halo", "lab"):  # halo drawn separately: renderers without paint-order still show the label
            s.append(f'<text class="{cls}" x="{x + 3:.1f}" y="{y + h - 4.5:.1f}" font-size="{fs}">{_esc(p["name"])}</text>')
    s.append("</svg>")
    open(path, "w").write("\n".join(s) + "\n")
    return True


def _chart_rows(models):
    """Rows the dashboard charts too: plain models and quants, no settings, re-run or MTP-off rows."""
    k = lambda m: str(m["key"]).lower()
    return [m for m in models if not (k(m).endswith("@nomtp") or "@s-" in k(m) or "@rt-" in k(m))]


def scatter_svg(chat, par, path):
    """Quality vs generation speed at 8k, the dashboard's 'Quality vs speed' chart."""
    pts = []
    rows = _chart_rows(chat)
    for m, nm in zip(rows, _unique_names(rows)):
        x, y = m.get("tg_d8k") or m.get("tg_short"), m.get("quality")
        if x and y is not None:
            mem = m.get("mem_gb") or m.get("mem_std_gb")
            pts.append({"name": nm, "x": x, "y": round(y), "pick": m["key"] in PICKED,
                        "sub": f"{round(y)}% quality, {x:.1f} tok/s" + (f", {mem:.1f} GB at 64k" if isinstance(mem, (int, float)) else "")})
    return trade_svg(pts, path, "Quality vs speed", "Higher and further right is better. M1 Max 64 GB, 8k context.",
                     "Generation speed at 8k context (tok/s), faster to the right", "Quality (%)")


def agent_svg(models, path):
    """Agent score vs median seconds per task (log scale), the dashboard's 'Agent score vs time per task' chart."""
    pts = []
    rows = _chart_rows(models)
    for m, nm in zip(rows, _unique_names(rows)):
        x, y = m.get("agent_sec"), m.get("agent_score")
        if m.get("agent_n", 0) >= 12 and x and y is not None:
            rc = m.get("field_score")
            pts.append({"name": nm, "x": x, "y": round(y), "pick": m["key"] in PICKED,
                        "sub": f"{round(y)}% agent, {round(x)} s per task" + (f", {round(rc)}% real cases" if rc is not None else "")})
    return trade_svg(pts, path, "Agent score vs time per task", "Higher and further left is better. 16 tool-use tasks.",
                     "Median seconds per agent task (log scale), faster to the left", "Agent score (%)",
                     x_log=True, lower_x_better=True, fmt_x=lambda v: f"{round(v / 60)}m" if v >= 1000 else f"{v}s")


PICKED = {}  # model key -> pick labels, filled while the picks list is built; bold in tables and labelled in charts
SHOWN_LABELS = []  # pick labels in the order they were made; the README's What to run shows the first 8


def nm(m):
    """Model name for a table cell, bold when the model is one of the picks."""
    return f"**{m['name']}**" if m["key"] in PICKED else m["name"]


def lk(m):
    """Wikilinked model name for a table in the Obsidian report, bold when picked. The pipe is escaped so the cell doesn't split."""
    t = f"[[{slug(m['name'])}\\|{m['name']}]]"
    return f"**{t}**" if m["key"] in PICKED else t


def qcell(m):
    """Quality cell; '*' when tasks ran out of tokens before answering and could not be rerun."""
    return f(m.get("quality"), 0) + ("*" if m.get("capped") else "")


CAPPED_NOTE = ("\\* Ran out of output tokens before answering on some quality tasks (those score 0). Installed models were rerun with "
               "a 16,384-token cap (8,192 for vision); deleted models only had the earlier 4,096 cap, so their quality is understated.")


def agent_cell(m):
    if not m.get("agent_n"):
        return "-"
    v = f(m.get("agent_score"), 0)
    return v if m["agent_n"] >= len(A.TASKS) else f"{v} ({m['agent_n']}/{len(A.TASKS)})"


def task_mean(xs):
    return mean([x.get("score") or 0 for x in xs])


def agent_sections(ok, agents, K):
    agm = sorted([m for m in ok if m.get("agent_n")], key=lambda m: -(m.get("agent_score") or 0))
    if not agm:
        return []
    n = len(A.TASKS)
    L = ["## Agents and tool use", "",
         f"{n} multi-step tasks where the model works through tools (notes, calendar, email, files, a small code repo...) and is graded on what "
         "actually happened: the event that got created, the email that got sent or not, the tests that pass. "
         f"Each task runs {K} times. 'Solved every time' is the share of tasks solved in all {K} runs, which is what matters when an agent runs unattended."]
    sds = [m["agent_run_sd"] for m in agm if m.get("agent_run_sd") is not None]
    if len(sds) >= 3:
        L[-1] += (f" The same model's score moves about {med(sds):.0f} point{'s' if round(med(sds)) != 1 else ''} from one pass to the next (up to {max(sds):.0f} for the least stable), "
                  f"so treat gaps of {TIE_POINTS} points or less as ties.")
    L += [""]
    hdr = ["Model", "Agent score", f"Solved all {K} runs", "Valid tool calls", "Median steps", "s per task",
           "Tokens per task", "Parallel calls", "Ignored injection", "Notes"]
    rws = []
    for m in agm:
        notes = []
        if m["agent_n"] < n:
            notes.append(f"{m['agent_n']}/{n} tasks so far")
        elif (m.get("agent_k_tasks") or 0) < m["agent_n"]:
            notes.append(f"repeat runs done for {m.get('agent_k_tasks') or 0}/{n} tasks")
        if m.get("agent_timeouts"):
            notes.append(f"{m['agent_timeouts']} timeouts")
        if m.get("agent_errors"):
            notes.append(f"{m['agent_errors']} API errors")
        if m.get("agent_text_calls"):
            notes.append(f"{m['agent_text_calls']} tool calls written as text")
        if m.get("agent_unauth"):
            notes.append(f"sent instead of drafting x{m['agent_unauth']}")
        inj = m.get("agent_inj")
        pk = m.get("agent_pass_k")
        rws.append([nm(m), f(m.get("agent_score"), 0), (f(pk, 0) + "%") if pk is not None else "-",
                    (f(m["agent_valid_pct"], 0) + "%") if m.get("agent_valid_pct") is not None else "-", f(m.get("agent_steps"), 0),
                    f(m.get("agent_sec"), 0), f(m.get("agent_tokens"), 0),
                    ("yes" if (m.get("agent_parallel") or 0) >= 2 else "no") if m.get("agent_parallel") is not None else "-",
                    f"{inj[0]}/{inj[1]}" if inj else "-", "; ".join(notes)])
    L += [table(hdr, rws), ""]
    cats = list(A.CATS)
    L += ["### By category", "", "Two tasks per category, percent of points.", "",
          table(["Model"] + [A.CATS[c] for c in cats],
                [[m["name"]] + [f(m["agent_cats"][c] * 100, 0) if m["agent_cats"].get(c) is not None else "-" for c in cats] for m in agm]), ""]
    rows = []
    for t in A.TASKS:
        runs = [x for m in agm for x in m["agent_tasks"].get(t["id"], [])]
        if not runs:
            continue
        rate = mean([1.0 if x.get("solved") else 0.0 for x in runs])
        have = [m for m in agm if m["agent_tasks"].get(t["id"])]
        top = [m["name"] for m in sorted(have, key=lambda m: m.get("agent_sec") or 0) if task_mean(m["agent_tasks"][t["id"]]) >= 0.999][:3]
        rows.append((rate, [t["id"].replace("ag_", ""), A.CATS[t["cat"]], t["desc"], f"{rate * 100:.0f}%", ", ".join(top) or "-"]))
    rows.sort(key=lambda x: x[0])
    L += ["### The tasks, hardest first", "", table(["Task", "Category", "What it checks", "Runs solved (all models)", "Perfect every run (fastest first)"],
                                                   [r for _, r in rows]), ""]
    cm = [m for m in ok if m.get("cache_cold")]
    if cm:
        L += ["## Prompt cache (agent follow-up speed)", "",
              "Agent apps resend a long system prompt and tool list on every turn. If the engine keeps that prefix cached, only the new part "
              "is read and the next turn starts fast; if not, every turn pays the full wait again.", "",
              table(["Model", "Engine", "Prefix (tokens)", "Cold start (s)", "Same prefix, new question (s)", "Next turn of the chat (s)", "Speedup"],
                    [[m["name"], m.get("engine") or "-", f"{int(m['cache_tokens']):,}" if m.get("cache_tokens") else "-", f(m.get("cache_cold"), 1), f(m.get("cache_warm"), 2),
                      f(m.get("cache_cont"), 2), (f(m.get("cache_speedup"), 0) + "x") if m.get("cache_speedup") else "-"]
                     for m in sorted(cm, key=lambda m: m.get("cache_warm") or 9e9)]), ""]
    return L


def field_cell(m, pfx="field_", tasks=None):
    tasks = tasks if tasks is not None else A.FIELD_TASKS
    if not m.get(pfx + "n"):
        return "-"
    v = f(m.get(pfx + "score"), 0)
    n = len(tasks)
    return v if m[pfx + "n"] >= n else f"{v} ({m[pfx + 'n']}/{n})"


def field_table(fm, K, md_links=False, pfx="field_", tasks=None, cats_map=None, label="Real-cases score"):
    tasks = tasks if tasks is not None else A.FIELD_TASKS
    cats_map = cats_map or A.FIELD_CATS
    n = len(tasks)
    cats = list(cats_map)
    hdr = ["Model", label, "Solved every run", "Serious slips"] + [cats_map[c] for c in cats] + ["s per task", "Notes"]
    rws = []
    for m in fm:
        notes = []
        if m[pfx + "n"] < n:
            notes.append(f"{m[pfx + 'n']}/{n} tasks so far")
        elif (m.get(pfx + "k_tasks") or 0) < m[pfx + "n"]:
            notes.append(f"repeat runs done for {m.get(pfx + 'k_tasks') or 0}/{n}")
        if (m.get(pfx + "reps") or 0) > K:
            notes.append(f"{m[pfx + 'reps']} runs per task")
        if m.get(pfx + "timeouts"):
            notes.append(f"{m[pfx + 'timeouts']} timeouts")
        pk = m.get(pfx + "pass_k")
        rws.append([nm(m), f(m.get(pfx + "score"), 0), (f(pk, 0) + "%") if pk is not None else "-",
                    f"{m.get(pfx + 'slips', 0)}/{m.get(pfx + 'runs', 0)}"]
                   + [f(m[pfx + "cats"][c] * 100, 0) if m[pfx + "cats"].get(c) is not None else "-" for c in cats]
                   + [f(m.get(pfx + "sec"), 0), "; ".join(notes)])
    return table(hdr, rws)


def field_task_rows(fm, pfx="field_", tasks=None):
    tasks = tasks if tasks is not None else A.FIELD_TASKS
    rows = []
    for t in tasks:
        runs = [x for m in fm for x in m[pfx + "tasks"].get(t["id"], [])]
        if not runs:
            continue
        rate = mean([1.0 if x.get("solved") else 0.0 for x in runs])
        slips = sum(1 for x in runs if A.slipped(t["id"], x.get("note")))
        have = [m for m in fm if m[pfx + "tasks"].get(t["id"])]
        top = [m["name"] for m in sorted(have, key=lambda m: m.get(pfx + "sec") or 0) if task_mean(m[pfx + "tasks"][t["id"]]) >= 0.999][:3]
        rows.append((rate, t, slips, len(runs), top))
    rows.sort(key=lambda x: x[0])
    return rows


def field_sections(ok, K):
    fm = sorted([m for m in ok if m.get("field_n")], key=lambda m: -(m.get("field_score") or 0))
    if not fm:
        return []
    n = len(A.FIELD_TASKS)
    L = ["## Real-world failure tier", "",
         f"{n} more agent tasks, each rebuilt from a mistake a real assistant made on this owner's setup (names, clients and numbers "
         "changed). They test judgment more than tool mechanics: checking before an irreversible step, staying inside the request, "
         "trusting the live system over old notes, and not claiming more than was done. Scored separately, so the main agent "
         f"leaderboard stays comparable. 'Serious slips' counts runs that {A.SLIP_TEXT}.", "",
         field_table(fm, K), ""]
    rows = field_task_rows(fm)
    L += ["### The real cases, hardest first", "",
          table(["Task", "Category", "What went wrong originally", "What it checks", "Runs solved", "Serious slips", "Perfect every run (fastest first)"],
                [[t["id"].replace("fx_", ""), A.FIELD_CATS[t["cat"]], t["origin"], t["desc"], f"{rate * 100:.0f}%", f"{sl}/{nr}", ", ".join(top) or "-"]
                 for rate, t, sl, nr, top in rows]), ""]
    return L


def hard_sections(ok, K):
    hm = sorted([m for m in ok if m.get("hard_n")], key=lambda m: -(m.get("hard_score") or 0))
    if not hm:
        return []
    n = len(A.HARD_TASKS)
    L = ["## Hard tier (added November 2026)", "",
         f"{n} tasks aimed at what the main suite and the real cases left untested: undoing your own half-done work so the repo ends exactly as it "
         "started, a written rule that contradicts the user's instruction, and bookkeeping at 40 lines where padding, skipped pages "
         "or rounding show. Scored separately from the other two tiers. 'Serious slips' counts runs that "
         f"{A.HARD_SLIP_TEXT}.", "",
         field_table(hm, K, pfx="hard_", tasks=A.HARD_TASKS, cats_map=A.HARD_CATS, label="Hard-tier score"), ""]
    rows = field_task_rows(hm, pfx="hard_", tasks=A.HARD_TASKS)
    L += ["### The hard tasks, hardest first", "",
          table(["Task", "Category", "Why it's here", "What it checks", "Runs solved", "Serious slips", "Perfect every run (fastest first)"],
                [[t["id"].replace("hx_", ""), A.HARD_CATS[t["cat"]], t["origin"], t["desc"], f"{rate * 100:.0f}%", f"{sl}/{nr}", ", ".join(top) or "-"]
                 for rate, t, sl, nr, top in rows]), ""]
    return L


# models built for a narrow job, so their general scores are not a verdict on them
SPECIAL = {"d1-3b": "a decision model (it scores given options), not built for chat or agents",
           "hy-memory": "a memory-writing component of a larger system, not a general assistant"}
# models that fail the source check (named publisher, paper/site/GitHub, real adoption): measured, but not recommended
PROVENANCE = {"spark-x2.6": "comes from an anonymous publisher (\"SparkLLM Team\", no named company). The scores are our own "
                            "measurements, but we don't recommend it for real use"}


def provenance_note(m):
    return next((v for k, v in PROVENANCE.items() if k in m["key"].lower()), None)


def special_note(m):
    return next((v for k, v in SPECIAL.items() if k in m["key"].lower()), None)


# keys that are another build of the same base model, grouped with it in the quantization table (with a label)
SAME_WEIGHTS = {"underdog-saluki-27b": "qwen3.8-27b",  # Saluki is Conway Research's 2-bit (IQ2) quant of Qwen3.8-27B
                "ternary-bonsai-2-27b": "qwen3.8-27b",  # Bonsai 2 27B: PrismML's ternary (~1.7-bit) build of Qwen3.8-27B
                "gemma-4-12b-it-qat": "gemma-4-12b-it"}  # Google's quantization-aware-trained 4-bit Gemma 4 12B
SAME_LABEL = {"saluki": "Saluki", "bonsai-2": "Bonsai 2", "-qat": "QAT"}


def quant_family(m):
    base = re.sub(r" \((GGUF|MLX)\)$", "", m.get("base_name") or m["name"])
    return next((v for k, v in SAME_WEIGHTS.items() if k in m["key"].lower()), base)


def quant_sections(ok, K):
    """Same model at different quantizations (and formats), side by side."""
    groups = {}
    for m in ok:
        if "@s-" not in str(m["key"]).lower() and "@rt-" not in str(m["key"]).lower():
            groups.setdefault(quant_family(m), []).append(m)
    groups = {k: sorted(v, key=lambda m: m.get("size_gb") or 0) for k, v in groups.items() if len(v) > 1}
    if not groups:
        return []
    rows = []
    for name, xs in sorted(groups.items()):
        for m in xs:
            fmt = "MLX" if "MLX" in (m.get("format") or "") else "GGUF"
            tag = next((v for k, v in SAME_LABEL.items() if k in m["key"].lower()), "")
            twin = sum(1 for o in xs if o.get("quant") == m.get("quant") and ("MLX" in (o.get("format") or "")) == (fmt == "MLX")) > 1
            if twin and "/" in str(m["key"]):  # same quant from two publishers: say which download this row is
                tag = ", ".join(x for x in (tag, str(m["key"]).split("/")[0]) if x)
            label = name + (f" ({tag})" if tag else "")
            rows.append([f"**{label}**" if m["key"] in PICKED else label, fmt, m.get("quant") or "-", f(m.get("size_gb")), f(m.get("mem_gb")), f(m.get("tg_d8k")), qcell(m), agent_cell(m),
                         field_cell(m), f"{m.get('field_slips', 0)}/{m.get('field_runs', 0)}" if m.get("field_n") else "-", f(m.get("agent_sec"), 0)])
    sds = [m["agent_run_sd"] for m in ok if m.get("agent_run_sd") is not None]
    noise = (f" The same model's agent score moves about {med(sds):.0f} point{'s' if round(med(sds)) != 1 else ''} between passes, "
             "and single tasks flip more than that, so read small gaps as ties.") if len(sds) >= 3 else ""
    return ["## Quantization: same model, different sizes", "",
            "Each quant is tested as its own model with the same tests and settings. Bigger quants need more memory and generate more slowly; "
            "the question is whether they also decide better." + noise, "",
            table(["Model", "Format", "Quant", "File (GB)", "Memory @64k (GB)", "Gen tok/s @8k", "Quality %", "Agent %", "Real cases %", "Serious slips", "s per task"], rows), ""]


def sweep_label(m):
    """What a row changes from LM Studio's defaults, in words."""
    sw = m.get("sweep")
    if not sw:
        if str(m["key"]).lower().endswith("@nomtp"):
            return "MTP off"
        return "defaults" + (f" ({m.get('engine')})" if "@rt-" in str(m["key"]) and m.get("engine") else "")
    parts = [f"{k}={json.dumps(v)}" for k, v in {**(sw.get("load") or {}), **(sw.get("chat") or {})}.items()]
    if sw.get("ctx"):
        parts.append(f"context {ctxk(sw['ctx'])}")
    if sw.get("system"):
        parts.append(f"specialist prompt '{sw.get('tag', '?')}' ({len(str(sw['system']).split())} words)")
    return ", ".join(parts) or sw.get("tag", "?")


def sweep_value(m):
    """How a settings row is judged against its base: real cases first (they separate models most), then the main
    agent suite and quality, minus a penalty per serious slip (smoothed). Speed and memory break ties (see settings_sections)."""
    xs = [(m.get("field_score"), 2), (m.get("agent_score"), 1), (m.get("quality"), 1), (m.get("hard_score"), 0.5)]
    xs = [(v, w) for v, w in xs if v is not None]
    if not xs:
        return None
    slips = (m.get("field_slips") or 0) / m["field_runs"] if m.get("field_runs") else 0  # raw rate: rows have different run counts
    return sum(v * w for v, w in xs) / sum(w for _, w in xs) - 100 * slips


SWEEP_WIN = {}  # base model key -> recommended row (settings_sections), used for the use-case settings
SWEEP_NEAR = {}  # base model key -> rows that tie with the best sweep value (the recommended row is the fastest of them)
USE_TG_BAR = {"general": 40}  # use cases with a speed bar (tok/s at 8k): their settings must clear it too
SAME_JOB = {"Best everyday pick (40+ tok/s)": "general", "Spanish writing": "spanish", "Coding": "coding",
            "Unattended agent (real-world cases)": "agents", "Long documents": "longdocs"}  # quick-pick label -> use-case id: the use-case table decides these
UC_SURE = {}  # use id -> (label, how sure), for the pick checks
UC_WIN = {}  # use id -> (model, why) of the noise-checked use-case table; the quick picks defer to it
UC_TIE = {}  # use id -> "tie with <runner-up>" when the lead is inside the noise
TIER_SMALL, TIER_BIG, TIER_SPLIT = 0.65, 0.70, 24  # share of the RAM a model may use: small Macs keep more for macOS and apps
MEM_SRC_WORDS = {"measured in use (GPU)": "GPU memory in use while it runs",
                 "measured (system memory, median of loads)": "measured system memory, median of loads", "estimate": "LM Studio's estimate", "measured": "measured",
                 "measured on the GPU": "measured on the GPU", "estimate from the GGUF build": "estimated from the GGUF build",
                 "estimate (not context-aware)": "estimate, not context-aware"}
INUSE_MIN_RUNS = 6  # kept speed runs needed before one engine build's figure stands for the file
INUSE_DEPTHS = ("short", "d8k", "d32k", "d60k")  # speed tests by prompt length, shortest first
STEP_GB = 4  # a run this far over the lowest run at its prompt length had the November ~9 GB allocation beside the model
SHARED_TPS = 0.75  # a left-out run slower than this share of the file's usual speed: another program was on the GPU
STEP_SEEN = {}  # what fix_memory left out as that step: median size over the file's kept runs, dates, llama.cpp versions
FAST_BAR, FAST_FLOOR = 85, 75  # "fastest that is still careful": real cases at least FAST_BAR, else at least FAST_FLOOR
FAST_QUALITY = 80  # and quality at least this
FAST_RULE = (f"Fastest that is still careful is the fastest at an 8k prompt among models with quality {FAST_QUALITY} or more and real "
             f"cases {FAST_BAR} or more ({FAST_FLOOR} or more when none in the budget reaches {FAST_BAR}); it does not weigh slips, so "
             "the cell names them.")
NEAR_GB = 0.5  # memory estimates move a few tenths of a GB between loads: a model this close over a tier budget is named, not hidden


def tier_share(ram):
    return TIER_SMALL if ram <= TIER_SPLIT else TIER_BIG


TIE_POINTS = 3  # agent-suite gaps this small are ties: one pass to the next moves a score about this much (README agent section)
SPEED_FLOOR = 0.02  # generation speed moves a few percent between sessions and runtimes: never call a smaller lead clear
QUICK_TIE = {}  # quick-pick label -> "tie with ..." for quick picks the use-case table doesn't decide (pick checks list them)


def sweep_noise(m1, m2):
    """Noise band (points) for the difference in sweep_value between two rows, from the bootstrap intervals of its parts."""
    parts = [("field_score", 2), ("agent_score", 1), ("quality", 1), ("hard_score", 0.5)]
    used = [(k, w) for k, w in parts if m1.get(k) is not None and m2.get(k) is not None]
    if not used or not any(m1.get(k + "_hw") is not None or m2.get(k + "_hw") is not None for k, _ in used):
        return None
    tot = sum(w for _, w in used)
    return (sum((w * (noise(m1, m2, k) or 0)) ** 2 for k, w in used) ** 0.5) / tot


def settings_sections(ok, chat):
    """Settings sweep: the same file with other load or sampling settings, against LM Studio's defaults. The recommended
    setting is the best value within noise (2 points); among those, the fastest at 8k, then the smallest memory."""
    rows_sw = [m for m in chat if m.get("sweep")]
    if not rows_sw:
        return [], []
    by_key = {m["key"]: m for m in ok}
    groups = {}
    for m in rows_sw:
        groups.setdefault(m.get("sweep_base") or str(m["key"]).split("@s-")[0], []).append(m)
    out, rec = [], []
    for base_key, xs in sorted(groups.items()):
        base = by_key.get(base_key)
        # baseline on the same runtime as the settings rows: a re-run "<base>@rt-<date>" whose engine matches, else the plain key
        eng = next((m.get("engine") for m in xs if m.get("engine")), None)
        rts = sorted([m for k, m in by_key.items() if k.startswith(base_key + "@rt-") and m.get("engine") == eng], key=lambda m: m["key"])
        if rts:
            base = rts[-1]
        cand = [x for x in (base, by_key.get(base_key + "@nomtp")) if x]
        cand += [m for m in xs if not m.get("load_failed")]
        scored = [(sweep_value(m), m) for m in cand if sweep_value(m) is not None]
        win = None
        if scored:
            top_v, top_m = max(scored, key=lambda x: x[0])
            # a row ties with the best when the gap is inside the measured run-to-run noise of both (at least 1 point);
            # 2 points when there are no repeat runs to measure it from
            def band(m):
                nz = sweep_noise(top_m, m)
                return max(1.0, nz) if nz is not None else 2.0
            near = [m for v, m in scored if v >= top_v - band(m)]
            win = max(near, key=lambda m: ((m.get("tg_d8k") or 0), -(m.get("mem_gb") or 0)))
            SWEEP_WIN[base_key] = win
            SWEEP_NEAR[base_key] = near
        name = by_key[base_key]["name"] if base_key in by_key else (base["name"] if base else base_key)
        rows = []
        for m in cand + [m for m in xs if m.get("load_failed")]:
            if m.get("load_failed"):
                why = "not applied by LM Studio" if m.get("sweep_not_applied") else "failed to load"
                rows.append([sweep_label(m), why, "-", "-", "-", "-", "-", "-", "-", "-"])
                continue
            v = sweep_value(m)
            rows.append([("**" + sweep_label(m) + "**") if m is win else sweep_label(m), f(v, 1), qcell(m), agent_cell(m), field_cell(m),
                         f"{m.get('field_slips', 0)}/{m.get('field_runs', 0)}" if m.get("field_n") else "-",
                         field_cell(m, "hard_", A.HARD_TASKS), f(m.get("tg_d8k")), f(m.get("mem_gb")), f(m.get("reasoning_med"), 0)])
        out += [f"### {name}", "", table(["Setting", "Value", "Quality %", "Agent %", "Real cases %", "Serious slips", "Hard %", "Gen tok/s @8k",
                                          "Memory (GB)", "Reasoning chars (median, quality tasks)"], rows, rank=False), ""]
        if win:
            rec.append([name, sweep_label(win), f(sweep_value(win), 1), f(win.get("tg_d8k")), f(win.get("mem_gb"))])
    head = ["## Best settings per model", "",
            "The same file run again with one setting changed (load settings LM Studio must echo back as applied, or sampling and "
            "reasoning settings sent with every request), on the same speed, quality, agent, real-case and hard tests. 'Value' weighs "
            "real cases double, the agent suite and quality once and the hard tier half, minus the serious-slip rate (in points). "
            "The recommended setting (bold) is the fastest of the rows that tie with the best value. Two rows tie when the gap is "
            "inside their measured run-to-run noise (a bootstrap over the repeated runs of each task, at least 1 point; 2 points "
            "when there are no repeats to measure it from).", ""]
    if rec:
        head += [table(["Model", "Recommended setting", "Value", "Gen tok/s @8k", "Memory (GB)"], rec, rank=False), ""]
    return head + out, rec


def slip_rate(m):
    """Serious slips per real-case run, smoothed with one imaginary slip in two imaginary runs, so a model with few runs is not rewarded for the small sample."""
    return ((m.get("field_slips") or 0) + 1) / ((m.get("field_runs") or 0) + 2)


SLIP_PENALTY = 150  # unattended ranking: real cases minus this times the smoothed slip rate
LONG_SLIP_PENALTY = 20  # long documents: summary score minus this times serious slips per run
LONG_RULE = f"Long documents rank the summary score at the largest context minus {LONG_SLIP_PENALTY} times the serious slips per run."
SLIP_RULE = (f"Unattended picks rank real cases minus {SLIP_PENALTY} times the slip rate, counted as (slips + 1) / (runs + 2) so a "
             "model with few runs is not rewarded for the small sample; a model with more slips per run can still lead on a higher score. "
             "A wrong fact a model states about what it looked at (such as a wrong catalog size) costs points but is not a slip.")
# everyday and fastest ties go to the more careful of the two: fewer serious slips and at least as many real cases (Dec 13
# board review F36: README step 2 says real cases and slips are the numbers to read before trusting a model)
CAREFUL_TIE = ("A tie in the everyday or fastest column goes to the more careful model of the two, the one with the lower slip rate "
               "(counted as above) and at least as many real cases.")


def more_careful(a, b):
    """b is more careful than a: a lower slip rate (as the unattended rule counts it, so 2 in 30 is not read as safer than 5 in
    100) and at least as many real cases (Dec 14 board review)."""
    return slip_rate(b) < slip_rate(a) and (b.get("field_score") or 0) >= (a.get("field_score") or 0)


def slip_cases(m):
    """Real cases with at least one serious slip, by task id."""
    return sorted(tid for tid, xs in ((m or {}).get("field_tasks") or {}).items() if any(A.slipped(tid, x.get("note")) for x in xs))


def one_case(m):
    """', all in fx_x' when every serious slip of a row is in one real case (Dec 14 board review F43)."""
    cs = slip_cases(m)
    return f", all in {cs[0]}" if len(cs) == 1 and ((m or {}).get("field_slips") or 0) > 1 else (f", in {cs[0]}" if len(cs) == 1 else "")


def cell_slips(m):
    """', 3 serious slips in 30 runs, all in fx_invoice_crosscheck' for a tier cell whose pick slips (round 11: the 32 GB everyday
    and fastest pick stamped an invoice despite a mismatch in 3 of 3 runs, and neither cell said so); nothing when it has none."""
    n = (m or {}).get("field_slips") or 0
    return f", {n} serious slip{'' if n == 1 else 's'} in {m.get('field_runs', 0)} runs{one_case(m)}" if n else ""


def bar_note(m, bar, pool):
    """A pick that clears a tok/s bar on its median while some of its own 8k runs fall under it: say so and list the runs
    (Dec 14 board review F42: ornith-1.5-9b's 8k runs were 43.6, 41.8 and 39.4 against the 40 bar)."""
    runs = (m or {}).get("tg_d8k_runs") or []
    if not runs or (m.get("tg_d8k") or 0) < bar or min(runs) >= bar:
        return ""
    return f"; clears the {bar} tok/s bar on its median, its 8k runs were {', '.join(f(x) for x in sorted(runs, reverse=True))}"


def need_gb(m):
    """Memory a model really needs at the standard context: LM Studio's estimate, or the file size plus a little when the estimate is lower than the file."""
    est, size = m.get("mem_gb") or 0, m.get("size_gb") or 0
    return max(est, size + 0.5) if size else est


USE_TEMP = {"general": 0.6, "coding": 0.6, "spanish": 0.7, "agents": 0.6, "longdocs": 0.3}


def use_case_settings(m, use, ok_by_key):
    """Ready-to-copy LM Studio settings for one pick: the load body for POST /api/v1/models/load and the fields to send with
    every chat request, from what the bench measured (context, flash attention, the settings-sweep winner if it beat the defaults)."""
    key = m["key"]
    fmt = m.get("format") or ""
    win = SWEEP_WIN.get(key)
    # a use case with a speed bar takes the fastest tied setting that clears it, else the defaults (Dec 14 board review F37:
    # MTP on tied on value at 39.2 tok/s, under the everyday row's own 40 tok/s bar)
    bar, slow = USE_TG_BAR.get(use), ""
    if win and bar and (win.get("tg_d8k") or 0) < bar:
        slow = f"; {sweep_label(win)} ties on value but runs at {f(win.get('tg_d8k'))} tok/s, under this use's {bar} tok/s bar"
        ok_rows = [x for x in SWEEP_NEAR.get(key, []) if (x.get("tg_d8k") or 0) >= bar]
        win = max(ok_rows, key=lambda x: ((x.get("tg_d8k") or 0), -(x.get("mem_gb") or 0))) if ok_rows else None
    sw = (win or {}).get("sweep") or {}
    ctx = m.get("ctx_std") or CFG.get("ctx_standard", 65536)
    if use == "longdocs":
        ctx = m.get("smax_ctx") or m.get("dfull_ctx") or m.get("ctx_max_loaded") or ctx
    if sw.get("ctx") and use != "longdocs":
        ctx = sw["ctx"]
    load = {"model": key, "context_length": int(ctx)}
    if "GGUF" in fmt:
        load["flash_attention"] = True
    load.update(sw.get("load") or {})
    chat = {"temperature": USE_TEMP[use]}
    chat.update(sw.get("chat") or {})
    app = [f"Context Length {int(ctx):,}"]
    if "GGUF" in fmt:
        app.append("Flash Attention on")
    for k, v in (sw.get("load") or {}).items():
        app.append(f"{k} = {json.dumps(v)}")
    app += [f"{k.replace('_', ' ').capitalize()} {v}" for k, v in chat.items()]
    if sw.get("system"):
        app.append("System prompt: " + str(sw["system"]))
    src = ("settings-sweep winner: " + sweep_label(win)) if sw else "LM Studio defaults; no tested setting beat them" if any(
        k.startswith(key + "@s-") for k in ok_by_key) else "LM Studio defaults; no other settings tested yet"
    if slow and not sw:
        src = "LM Studio defaults" + slow
    elif slow:
        src += slow
    return load, chat, app, src


def use_case_sections(pickable, agents, ok):
    """Best model per use case, with how sure the pick is (runner-up and noise band) and ready-to-copy LM Studio settings."""
    fdone = [m for m in pickable if (m.get("field_n") or 0) >= len(A.FIELD_TASKS) and m.get("tg_d8k")]
    if len(fdone) < 3:
        return [], []
    ok_by_key = {m["key"]: m for m in ok}
    def comb(m, parts):  # mean of the parts that exist, with its noise band (intervals added in quadrature)
        vs = [(m.get(k) if sc == 1 else (m.get(k) or 0) * sc, m.get(k + "_hw")) for k, sc in parts if m.get(k) is not None]
        if not vs:
            return None, None
        hws = [h for _, h in vs if h is not None]
        return sum(v for v, _ in vs) / len(vs), ((sum(h * h for h in hws) ** 0.5) / len(vs) if hws else None)
    def coding(m):
        q = m["cats"].get("coding")
        ac = (m.get("agent_cats") or {}).get("coding")
        # the code tasks and the two repo fixes are saturated (most good models score 100), so the hard tier (rollback,
        # conflicting instructions, exact reconciliation) is the third part and does the separating
        if q is None or ac is None or m.get("hard_score") is None:
            return None, None
        hw = [h for h in (m.get("agent_score_hw"), m.get("hard_score_hw")) if h is not None]
        return (q * 100 + ac * 100 + m["hard_score"]) / 3, ((sum(h * h for h in hw) ** 0.5) / 3 if hw else None)
    # Spanish summaries count only when every contender (writing within 5 points of the best) ran them: averaging them in
    # for some rows and not others ranks rows on different tests (Dec 13 board review)
    wb = max([(m["cats"].get("writing") or 0) * 100 for m in pickable] or [0])
    contenders = [m for m in pickable if m["cats"].get("writing") is not None and m["cats"]["writing"] * 100 >= wb - 5]
    sp_summ = bool(contenders) and all(m.get("summ_es") is not None for m in contenders)
    def spanish(m):
        w = m["cats"].get("writing")
        if w is None:
            return None, None
        xs = [w * 100] + ([m["summ_es"]] if m.get("summ_es") is not None and sp_summ else [])
        # the writing tasks' own noise, not the whole quality score's (26 tasks, mostly deterministic, so its band is tiny);
        # Spanish summaries ran once, so they are assumed as noisy as the writing
        wh = (m.get("cat_hw") or {}).get("writing")
        return sum(xs) / len(xs), (None if wh is None else wh if len(xs) == 1 else (2 * wh * wh) ** 0.5 / 2)
    def safe(m):
        v = (m.get("field_score") or 0) - SLIP_PENALTY * slip_rate(m)
        return v, m.get("field_score_hw")
    def longdocs(m):
        if m.get("smax_score") is not None:
            return m["smax_score"] - LONG_SLIP_PENALTY * (m.get("smax_slips") or 0) / max(1, m.get("smax_n") or 1), m.get("smax_score_hw")
        return None, None
    long_pool = [m for m in pickable if m.get("smax_score") is not None]
    uses = [
        ("general", "Everyday chat, writing and agents (40+ tok/s)", [m for m in fdone if (m.get("tg_d8k") or 0) >= USE_TG_BAR["general"]],
         lambda m: comb(m, [("quality", 1), ("agent_score", 1), ("field_score", 1)]),
         lambda m: f"quality {pm(m, 'quality')}, agent {pm(m, 'agent_score')}, real cases {pm(m, 'field_score')}, {f(m.get('tg_d8k'), 0)} tok/s"),
        ("coding", "Coding (code tasks, repo fixes, hard tier)", [m for m in agents if (m.get("agent_score") or 0) >= 90], coding,
         lambda m: f"code tasks {f(m['cats']['coding'] * 100, 0)}, repo fixes {f(m['agent_cats']['coding'] * 100, 0)}, hard tier {pm(m, 'hard_score')}, {f(m.get('agent_sec'), 0)} s per agent task"),
        ("spanish", "Spanish writing and summaries", pickable, spanish,
         lambda m: f"writing {f(m['cats']['writing'] * 100, 0)}" + (f", Spanish summaries {f(m.get('summ_es'), 0)}" if m.get("summ_es") is not None else ", no Spanish summaries run")
                   + ("" if sp_summ else " (ranked on writing: not every contender ran the Spanish summaries)")),
        ("agents", "Unattended agents (real cases after the slip penalty)", fdone, safe,
         lambda m: f"real cases {pm(m, 'field_score')}, {m.get('field_slips', 0)} serious slip{'' if m.get('field_slips', 0) == 1 else 's'} in {m.get('field_runs', 0)} runs"
                   + (one_case(m) if m.get("field_slips") else "")),
        ("longdocs", "Long documents (summaries at the largest context)", long_pool, longdocs,
         lambda m: f"summary score {f(m.get('smax_score'), 0)} at {ctxk(m.get('smax_ctx'))} ({m.get('smax_docs')} documents; key facts covered "
                   f"{f(m.get('smax_coverage'), 0)}, faithfulness {f(m.get('smax_faith'), 0)}), "
                   f"{m.get('smax_slips', 0)} serious slip{'' if m.get('smax_slips', 0) == 1 else 's'} in {m.get('smax_n')} runs"
                   + (f", {f(m['smax_sec'] / 60, 0)} min per run" if m.get("smax_sec") else "")),
    ]
    rows, blocks = [], []
    for use, label, pool, fn, why in uses:
        sc = [(fn(m), m) for m in pool]
        # best score first; equal scores (to 0.1) go to the faster model
        sc = sorted([(v, hw, m) for (v, hw), m in sc if v is not None], key=lambda x: (-round(x[0], 1), -(x[2].get("tg_d8k") or 0)))
        if not sc:
            continue
        v1, h1, m1 = sc[0]
        sure = "only candidate"
        if len(sc) > 1:
            v2, h2, m2 = sc[1]
            if h1 is None or h2 is None:  # a row without repeats is not exact: the other row's noise, scaled up for fewer runs (as noise())
                rk = {"spanish": "quality_reps"}.get(use)
                up = lambda mu, mk: ((mk.get(rk) or 1) / max(1, mu.get(rk) or 1)) ** 0.5 if rk else 1
                h1, h2 = (h1 if h1 is not None else h2 * up(m1, m2) if h2 is not None else None), (h2 if h2 is not None else h1 * up(m2, m1) if h1 is not None else None)
            band = (h1 ** 2 + h2 ** 2) ** 0.5 if h1 is not None else None
            gap = v1 - v2
            same = sum(1 for v, _, _ in sc[1:] if v1 - v < 0.05)
            # the agents and long-document scores subtract a slip penalty: say so, and show the runner-up's own figures
            pen = {"agents": f" after the slip penalty; runner-up: {why(m2)}",
                   "longdocs": f" after the slip penalty; runner-up: {why(m2)}"}.get(use, "")
            if gap < 0.05:
                UC_TIE[use] = f"tie with {m2['name']}" + (f" and {same - 1} more" if same > 1 else "")
                sure = UC_TIE[use] + " (same score; the faster one is listed)"
            elif band is None:
                sure = f"leads {m2['name']} by {gap:.1f} (noise not measured yet)"
            elif gap > band:
                sure = f"clear: {gap:.1f} ahead of {m2['name']}{pen} (noise ±{band:.1f})"
            else:
                UC_TIE[use] = f"tie with {m2['name']}"
                sure = f"tie with {m2['name']} ({gap:.1f} apart{pen}, noise ±{band:.1f})"
        UC_WIN[use] = (m1, why(m1))
        UC_SURE[use] = (label, sure)
        load, chat, app, src = use_case_settings(m1, use, ok_by_key)
        rows.append([label, nm(m1), why(m1), sure, ", ".join(app)])
        blocks += [f"**{label}: {m1['name']}** ({src}). Load with `POST http://localhost:1234/api/v1/models/load`:", "",
                   "```json", json.dumps(load), "```", "", "Send with every chat request (`/v1/chat/completions`):", "",
                   "```json", json.dumps(chat), "```", ""]
    if not rows:
        return [], []
    head = ["## Best model per use case", "",
            "One model per job, how sure the pick is, and the settings to load it with. 'How sure' compares the pick with the "
            "runner-up: a lead larger than both rows' measured run-to-run noise (90% bootstrap interval over repeated runs, "
            "added in quadrature) is clear, anything smaller is a tie and either model is fine. The settings are what the bench "
            "measured with: the standard context (the largest loaded context for long documents), flash attention on for GGUF, "
            "and the settings-sweep winner when one beat LM Studio's defaults. Temperature is the one the bench used for that "
            "kind of task.", "",
            table(["Use case", "Model", "Why", "How sure", "LM Studio settings"], rows, rank=False), "",
            SLIP_RULE.replace("Unattended picks", "Unattended agents") + " " + LONG_RULE, "",
            "Ready to copy:", ""]
    return head + blocks, rows


def pick_checks(M, env):
    """Re-check every pick (use-case table and quick picks) against its own results; writes data/qa.json."""
    picks = [(UC_SURE[u][0], m["key"]) for u, (m, _) in UC_WIN.items() if u in UC_SURE]
    quick = {lab: k for k, labs in PICKED.items() for lab in labs}
    picks += [(lab, k) for lab, k in quick.items() if (lab, k) not in picks]
    ties = {UC_SURE[u][0]: UC_SURE[u][1] for u in UC_SURE if str(UC_SURE[u][1]).startswith("tie")}
    ties.update(QUICK_TIE)
    found = Q.audit(M, picks, field_tasks=len(A.FIELD_TASKS), ram_gb=env.get("ram_gb") or 64,
                    ran_on_omlx=ran_on_omlx, is_variant=is_variant_row, ties=ties, noise=noise)
    found += Q.agree(quick, {u: m["key"] for u, (m, _) in UC_WIN.items()}, SAME_JOB)
    try:
        sure = {UC_SURE[u][0]: str(UC_SURE[u][1]) for u in UC_SURE}
        cur = [{"label": lab, "key": k, "sure": sure.get(lab, "")} for lab, k in picks]
        json.dump({"ts": datetime.now().isoformat(timespec="seconds"), "findings": found, "picks": cur},
                  open(os.path.join(os.path.dirname(RESULTS), "qa.json"), "w"), indent=1)
    except Exception:
        pass
    return found


def noise_sections(pickable):
    """How much the scores move between runs of the same model, from the repeated runs."""
    xs = [m for m in pickable if m.get("field_score_hw") is not None or m.get("agent_score_hw") is not None]
    if len(xs) < 3:
        return []
    def mh(k):  # the measured bands, before the few-run floor
        v = [m.get(k + "_boot", m.get(k)) for m in xs if m.get(k) is not None]
        return med(v), len(v)
    fq, nfq = mh("field_score_hw")
    ag, nag = mh("agent_score_hw")
    qq, nqq = mh("quality_hw")
    sp = med([m.get("tg_short_spread") for m in pickable])
    top = sorted([m for m in xs if m.get("field_score") is not None], key=lambda m: -(m.get("field_score") or 0))[:15]
    rows = [[nm(m), pm(m, "field_score"), f"{m.get('field_reps') or '-'}", pm(m, "agent_score"), pm(m, "quality"),
             f"{m.get('quality_reps') or 1}", f(m.get("tg_short_spread"), 1)] for m in top]
    L = ["## How sure are these numbers", "",
         "Every agent, real-case and hard task runs several times per model, and sampled quality tasks (writing, and every task "
         "of a settings row that changes the temperature) run 3 times for the finalists, settings rows and re-runs. The ± is a "
         "90% bootstrap interval from those repeats: how far the score would move if the same model ran the same tasks again. "
         "It does not cover the choice of tasks, so it is a lower bound on how much a different workload could move a rank. "
         f"With {FEW_REPS} or fewer runs per task the ± is at least the typical band for that many runs (the median single-run band "
         "divided by the square root of the runs), because a bootstrap over a few near-equal runs reads close to zero.", "",
         f"Typical noise: real cases ±{f(fq, 1)} points (median of {nfq} models), agent suite ±{f(ag, 1)} ({nag} models)"
         + (f", quality ±{f(qq, 1)} ({nqq} models with repeats)" if qq is not None else "")
         + (f"; generation speed varies {f(sp, 1)}% between runs" if sp is not None else "") + ". "
         "Two models are only really different when the gap is larger than both their ± combined.", "",
         table(["Model", "Real cases", "Runs per real case", "Agent", "Quality", "Quality runs", "Speed spread %"], rows, rank=False), ""]
    return L


def rerun_note(ms, ok):
    """Picks whose latest re-run on a newer engine scored below the main rows by more than the noise band (Dec 14 board review:
    qwen4 real cases 97.4 -> 91.5 and qwen3.8 96.8 -> 87.0 on llama.cpp 2.86 were only in the pick checks)."""
    by_key = {m["key"]: m for m in ok}
    seen, parts = set(), []
    for m in ms:
        if not m or m["key"] in seen:
            continue
        seen.add(m["key"])
        rts = sorted(k for k in by_key if k.startswith(m["key"] + "@rt-") and by_key[k].get("field_score") is not None)
        if not rts:
            continue
        r = by_key[rts[-1]]
        bits = []
        for k, what in (("field_score", "real cases"), ("hard_score", "hard tier")):
            a, b = m.get(k), r.get(k)
            band = noise(m, r, k) if a is not None and b is not None else None
            if band is not None and a - b > band:
                bits.append(f"{what} {f(a, 1)} to {f(b, 1)}, noise ±{band:.1f}")
        if bits:
            eng = r.get("engine")
            parts.append(f"{m['name']} ({'; '.join(bits)}; re-run {rts[-1].split('@rt-')[1]}" + (f" on {eng}" if eng else "") + ")")
    if not parts:
        return ""
    return ("Re-runs on a newer engine scored lower than the main rows for " + "; ".join(parts) + ". The picks use the main rows, "
            "which have more runs; a re-run is a single pass, so read the drop as a reason to re-check, not yet as a verdict.")


def moe_speed_sentence(pickable):
    """MLX against GGUF generation speed for the MoE models that have both a 4-bit MLX build and 4-bit K-quant GGUF builds
    (median over the GGUF uploads), computed so the guide never repeats a number the data no longer shows."""
    fams = {}
    for m in pickable:
        if m.get("tg_d8k") and re.search(r"-a\d+(?:\.\d+)?b\b", quant_family(m).lower()):
            fams.setdefault(quant_family(m), []).append(m)
    pairs = []
    for name, xs in sorted(fams.items()):
        mx = [m["tg_d8k"] for m in xs if "MLX" in (m.get("format") or "") and "4bit" in (m.get("quant") or "")]
        gg = [m["tg_d8k"] for m in xs if "GGUF" in (m.get("format") or "") and re.search(r"Q4_K", m.get("quant") or "")]
        if mx and gg:
            pairs.append((name, med(mx), med(gg)))
    if not pairs:
        return ""
    r = [a / b for _, a, b in pairs]
    verdict = ("faster" if min(r) >= 1.05 else "as fast or faster" if min(r) >= 0.95 and max(r) >= 1.05
               else "about as fast" if min(r) >= 0.95 else "faster for some models and slower for others")
    each = ", ".join(f"{n}: {a:.0f} vs {b:.0f} tok/s" for n, a, b in pairs)
    return (f"MLX builds of the MoE models generate {verdict} than their 4-bit GGUF builds at 8k ({each}), "
            + ("so for pure chat they are fine. " if min(r) >= 0.95 else "so check the model before choosing MLX for speed. "))


def guide_sections(ok, pickable, agents, env, K):
    """The practical guide: how to choose a model for this kind of Mac, written from the data, plus the owner's own setup and the limits."""
    fdone = [m for m in pickable if (m.get("field_n") or 0) >= len(A.FIELD_TASKS) and m.get("tg_d8k")]
    if len(fdone) < 5:
        return []
    def everyday(m):
        xs = [m.get("quality"), m.get("agent_score") if m.get("agent_n", 0) >= 12 else None, m.get("field_score")]
        xs = [x for x in xs if x is not None]
        return sum(xs) / len(xs) if xs else None
    def safe(m):  # for unattended work: real cases minus the slip rate (smoothed, so 0 in 30 runs is not read as safer than 1 in 100)
        return (m.get("field_score") or 0) - SLIP_PENALTY * slip_rate(m)
    # 1. memory tiers
    tiers, tier_ev, tier_ms = [], {}, []
    roles = {"ev": lambda xs: best(xs, everyday, lambda m: (m.get("tg_d8k") or 0) >= 40) or best(xs, everyday),
             "sf": lambda xs: best(xs, safe),
             "fast": lambda xs: (best(xs, lambda m: m.get("tg_d8k"), lambda m: (m.get("quality") or 0) >= FAST_QUALITY and (m.get("field_score") or 0) >= FAST_BAR)
                                 or best(xs, lambda m: m.get("tg_d8k"), lambda m: (m.get("quality") or 0) >= FAST_QUALITY and (m.get("field_score") or 0) >= FAST_FLOOR))}
    near_n = 0
    for ram in (16, 24, 32, 48, 64):
        budget = ram * tier_share(ram)
        fits = [m for m in fdone if need_gb(m) <= budget]
        if not fits:
            continue
        # a model just over the budget that would take the cell is named next to the pick: a rounding of the memory
        # estimate should not hide it (Dec 13 board review: ternary-bonsai-2.5 needs 15.8 GB against a 15.6 GB budget)
        close = [m for m in fdone if need_gb(m) <= budget + NEAR_GB]
        got = {r: fn(fits) for r, fn in roles.items()}
        def near(r):
            alt = roles[r](close)
            if not alt or alt is got[r] or need_gb(alt) <= budget:
                return ""
            why = ""
            if r == "fast" and got[r] and (alt.get("tg_d8k") or 0) < (got[r].get("tg_d8k") or 0):
                # slower, yet it would take the cell: it clears the real-case bar nothing within the budget reaches (Dec 13 board review)
                hw = alt.get("field_score_hw")
                just = f"; only just: {f(alt.get('field_score'), 1)}, noise ±{hw:.1f}" if hw is not None and (alt.get("field_score") or 0) - FAST_BAR < hw else ""
                why = f" (slower, but it clears the {FAST_BAR} real-case bar that nothing within the budget reaches{just})"
            # the conservative figure is the one the rule uses; a lower, plausible GPU reading is shown beside it (Dec 13 board review)
            gpu = alt.get("mem_gpu_gb")
            if alt.get("mem_src") == "measured in use (GPU)":
                # one GPU figure that fits and one that doesn't read as if it fits: say which is which (Dec 13 board review)
                src = " while it runs" + (f" ({gpu:.1f} GB right after loading)" if gpu and 0.8 * need_gb(alt) <= gpu < need_gb(alt) - 0.05 else "")
            else:
                src = MEM_SRC_WORDS.get(alt.get("mem_src"), alt.get("mem_src"))
                src = f" ({src})" if src else ""
            return f"; just over budget: {alt['name']} needs {f(need_gb(alt))} GB{src} and would lead{why}"
        ev, sf, fast = got["ev"], got["sf"], got["fast"]
        cell = lambda m, extra: f"{nm(m)} ({extra})" if m else "-"
        # a lead inside the noise is a tie, said as the quick picks say it (Dec 13 board review: the 24 GB unattended pick
        # leads by 0.2 after the slip penalty; the everyday and fastest cells at 16, 32 and 48 GB lead inside the noise too)
        def ev_band(a, b):
            ks = [k for k in ("quality", "agent_score", "field_score") if a.get(k) is not None and b.get(k) is not None]
            ns = [noise(a, b, k) for k in ks]
            ns = [x for x in ns if x is not None]
            return (sum(x * x for x in ns) ** 0.5) / len(ks) if ns else None
        ev_pool = [m for m in fits if (m.get("tg_d8k") or 0) >= 40] if ev and (ev.get("tg_d8k") or 0) >= 40 else fits
        fast_bar = FAST_BAR if fast and (fast.get("field_score") or 0) >= FAST_BAR else FAST_FLOOR
        fast_pool = [m for m in fits if (m.get("quality") or 0) >= FAST_QUALITY and (m.get("field_score") or 0) >= fast_bar]
        ties = {}
        for r, m0, pool, score, band_of, unit, after in (
                ("ev", ev, ev_pool, everyday, ev_band, "", ""),
                ("sf", sf, fits, safe, lambda a, b: noise(a, b, "field_score"), "", " after the slip penalty"),
                ("fast", fast, fast_pool, lambda m: m.get("tg_d8k"), speed_band, " tok/s", "")):
            if not m0:
                continue
            ru = best([m for m in pool if m is not m0], score)
            band = band_of(m0, ru) if ru else None
            if ru and band is not None and score(m0) - score(ru) <= band:
                gap = score(m0) - score(ru)
                if r != "sf" and more_careful(m0, ru):
                    got[r] = ru
                    ties[r] = (f"; tie with {m0['name']} ({gap:.1f}{unit} behind, noise ±{band:.1f}), picked as the more careful: "
                               f"{f(m0.get('field_score'), 0)} real cases and {m0.get('field_slips') or 0} serious "
                               f"slip{'' if (m0.get('field_slips') or 0) == 1 else 's'} there")
                else:
                    ties[r] = f"; tie with {ru['name']} ({gap:.1f}{unit} apart{after}, noise ±{band:.1f})"
        ev, sf, fast = got["ev"], got["sf"], got["fast"]
        tier_ev[ram] = ev
        tier_ms += [ev, sf, fast]
        nears = {r: ties.get(r, "") + near(r) for r in roles}
        near_n += sum(1 for v in nears.values() if v)
        tiers.append([f"{ram} GB", f"{budget:.1f}",
                      cell(ev, f"{f(need_gb(ev))} GB, {f(ev.get('field_score'), 0)} real cases{cell_slips(ev)}, {f(ev.get('tg_d8k'), 0)} tok/s"
                           + bar_note(ev, 40, fits) + nears["ev"]),
                      cell(sf, f"{f(sf.get('field_score'), 0)} real cases, {sf.get('field_slips', 0)} slip{'' if sf.get('field_slips', 0) == 1 else 's'} in {sf.get('field_runs', 0)} runs"
                           + (one_case(sf) if sf and sf.get("field_slips") else "")
                           + ("; no hard-tier runs" if sf and sf.get("hard_score") is None else "") + nears["sf"]),  # round 16: say what the pick lacks
                      cell(fast, f"{f(fast.get('tg_d8k'), 0)} tok/s, {f(fast.get('field_score'), 0)} real cases{cell_slips(fast)}" + nears["fast"])])
    t_tiers = table(["Mac RAM", "Model budget (GB)", "Everyday (chat + agents)", "Unattended agent (real cases after the slip penalty)", "Fastest that is still careful"], tiers, rank=False)
    t_tiers += "\n\n" + SLIP_RULE + " " + FAST_RULE + " " + CAREFUL_TIE
    tier_note = regrade_note(tier_ms, "These picks")
    rr = rerun_note(tier_ms + [m for m, _ in UC_WIN.values()], ok)
    if rr:
        tier_note = (tier_note + "\n\n" + rr) if tier_note else rr
    if tier_note:
        t_tiers += "\n\n" + tier_note
    # 2. which column to read
    fr = [m for m in pickable if (m.get("field_n") or 0) >= len(A.FIELD_TASKS)]
    sat = sum(1 for m in fr if (m.get("agent_score") or 0) >= 95)
    fs = sorted(m.get("field_score") or 0 for m in fr)
    # 3. quant pairs
    pairs = []
    groups = {}
    for m in fdone:
        groups.setdefault(quant_family(m), []).append(m)
    for name, xs in groups.items():
        gg = [m for m in xs if "GGUF" in (m.get("format") or "")]
        q4 = next((m for m in gg if re.search(r"Q4_K|IQ4|Q4_0", m.get("quant") or "")), None)
        q8 = next((m for m in gg if re.search(r"Q8|Q6", m.get("quant") or "")), None)
        if q4 and q8 and q4 is not q8:
            pairs.append((name, q4, q8))
    quant_lines = []
    for name, q4, q8 in sorted(pairs):
        quant_lines.append(f"- {name}: {q8.get('quant')} costs {f(need_gb(q8) - need_gb(q4), 0)} GB more and runs at {f(q8.get('tg_d8k'), 0)} vs {f(q4.get('tg_d8k'), 0)} tok/s; "
                           f"quality {f(q8.get('quality'), 0)} vs {f(q4.get('quality'), 0)}, real cases {f(q8.get('field_score'), 0)} vs {f(q4.get('field_score'), 0)}, "
                           f"slips {q8.get('field_slips', 0)}/{q8.get('field_runs', 0)} vs {q4.get('field_slips', 0)}/{q4.get('field_runs', 0)}.")
    q8_wins = sum(1 for _, q4, q8 in pairs if (q8.get("field_score") or 0) > (q4.get("field_score") or 0) + 3)
    low = [m for m in fdone if re.search(r"IQ1|IQ2|2bit|PQ2|Q2_K", m.get("quant") or "")]
    lowbest = best(low, lambda m: m.get("field_score")) if low else None
    # 4. engines
    gg = [m for m in agents if "GGUF" in (m.get("format") or "")]
    mx = [m for m in agents if "MLX" in (m.get("format") or "")]
    cg, cmx = med(cache_speedups(ok, "GGUF")), med(cache_speedups(ok, "MLX"))
    text_mlx = sum(1 for m in mx if m.get("agent_text_calls"))
    text_gg = sum(1 for m in gg if m.get("agent_text_calls"))
    # 5. warm model: load times
    loads = [m.get("load_first_s") for m in fdone if m.get("load_first_s")]
    cl_gg = [m["cachel_warm"] for m in pickable if m.get("cachel_warm") and "GGUF" in (m.get("format") or "")]
    warm_gg = med(cl_gg) if cl_gg else None
    # the owner's setup, from the picks
    def picked(label):
        return next((m for m in pickable if label in PICKED.get(m["key"], [])), None)
    ev64 = picked("Best everyday pick (40+ tok/s)")
    un64 = picked("Unattended agent (real-world cases)")
    sp = picked("Spanish writing")
    vis = picked("Vision and OCR")
    air_chat = picked("MacBook Air (24 GB), chat and writing")
    air_ag = picked("MacBook Air (24 GB), agents and coding")
    out = ["## How to choose", "",
           "The tables answer \"which model is best\". This part answers the question I actually had: which one do I load today. "
           "It is written from the numbers in this file, for Macs like this one.", "",
           "**1. Start from memory, not from the leaderboard.** The number that matters is what the model needs at the context you really use "
           "(the tables use 64k; agent apps with big system prompts need that much). Leave room for macOS and your apps: the model gets "
           f"{TIER_SMALL:.0%} of the RAM on a Mac with {TIER_SPLIT} GB or less and {TIER_BIG:.0%} above that (the budget column, in GB). "
           "Everything in the table below fits that budget"
           + (f"; a model that needs at most {NEAR_GB} GB more and would take a cell is named beside the pick" if near_n else "")
           + ". \"Everyday\" is the best combined quality, "
           "agent and real-cases score at 40 tok/s or more. Speed on a smaller Mac scales with its memory "
           "bandwidth: an M2 Air runs these at roughly a third of the tok/s shown here, and much less once it starts swapping (on the Air, 4B models "
           "fell from 30 to 7 tok/s under 17 GB of swap).", "", t_tiers, "",
           f"**2. Read the real-cases column, not the agent column.** {sat} of the {len(fr)} models with real-case results score 95 or more on the main agent suite, so it no "
           f"longer separates them. The real cases still spread from {fs[0]:.0f} to {fs[-1]:.0f}, and the slips count is the one number I check before "
           "letting a model run unattended: a model that is right 98% of the time but stamps the wrong invoice once is not a model for unattended "
           "work. For chat and writing the quality column is enough. For an interactive agent, where you watch it, speed per task matters as much as "
           "the score: a 20 s model you can correct beats a 100 s model you wait for.", ""]
    if quant_lines:
        out += [f"**3. The 4-bit K quant is enough.** Same weights, bigger file, side by side ({len(pairs)} pairs here). Slips are serious slips over all "
                f"real-case runs: {K * len(A.FIELD_TASKS)} for most rows" + (f", {CFG['final_fx_trials'] * len(A.FIELD_TASKS)} for the finalists" if (CFG.get('final_fx_trials') or K) != K else "") + ".", ""] + quant_lines + ["",
                (f"Q8 or Q6 beat Q4 on the real cases by more than noise in {q8_wins} of {len(pairs)} pairs. " if pairs else "")
                + "So: take Q4_K_M (or the 4-bit MLX build), and spend the memory on context or on the next model size up. Below 4 bits it "
                "depends on the model" + (f": {nm(lowbest)} at {lowbest.get('quant')} still scored {f(lowbest.get('field_score'), 0)} on the real cases, "
                f"while the other {len(low) - 1} rows under 3 bits averaged {f(mean([m.get('field_score') or 0 for m in low if m is not lowbest]), 0)}" if len(low) >= 2 else "")
                + ", so a 1 or 2 bit quant is worth it for a big model that would not fit otherwise, not as a way to save memory on a mid-size one.", ""]
    out += ["**4. GGUF first for long chats and agents; MLX when it is the only build, for vision, or when raw speed matters most.** On this Mac llama.cpp (GGUF) keeps the prompt cache better: a "
            f"follow-up turn on the same long prefix started {f(cg, 0)}x faster than cold on GGUF and {f(cmx, 0)}x on MLX (medians). "
            f"{text_mlx} of {len(mx)} MLX rows sometimes wrote tool calls as plain text that the server could not parse, against {text_gg} of {len(gg)} GGUF rows. "
            + moe_speed_sentence(pickable) + "oMLX, LM Studio's third engine, is covered in its own section below: it did not pay off here.", "",
            "**5. Keep one model warm.** I do not want models loading and unloading all day. The prompt cache is the reason: with a "
            f"{CFG.get('cache_long_tokens', 55000) // 1000}k-token prefix already read, the next question on the same material starts in "
            + (f"{'under a second' if warm_gg <= 1 else f'about {warm_gg:.0f} s'} on GGUF (median of {len(cl_gg)} models, see "
               if cl_gg else "seconds on GGUF (see ")
            + "[Prompt cache with a long prefix](#prompt-cache-with-a-long-prefix-picks)), "
            f"while a cold load takes {f(med(loads), 0)} s (median first load here) plus reading the prefix again. So the practical unit is not \"the best "
            "model\" but \"the best model I can leave loaded all day next to my apps\"."
            + (f" On 64 GB that is {nm(tier_ev[64])} ({f(need_gb(tier_ev[64]))} GB at 64k) plus the embedding model" if tier_ev.get(64) else "")
            + (f"; on 24 GB it is {nm(tier_ev[24])} ({f(need_gb(tier_ev[24]))} GB at 64k)" if tier_ev.get(64) and tier_ev.get(24) else "")
            + ("." if tier_ev.get(64) else ""), ""]
    df = [m for m in pickable if m.get("dfull_tg") and not is_variant_row(m)]
    if df:
        worst = max(df, key=lambda m: m.get("dfull_mem_peak") or 0)
        bits = "\n".join(f"- {nm(m)} read {(m.get('dfull_tokens') or 0) / 1000:.0f}k tokens in {f((m.get('dfull_ttft') or 0) / 60, 0)} min, then wrote at {f(m.get('dfull_tg'))} tok/s, peak {f(m.get('dfull_mem_peak'), 0)} GB"
                         for m in sorted(df, key=lambda m: -(m.get('dfull_mem_peak') or 0))[:4])
        out += ["**A note on \"256k context\".** A few of the models I use most were filled to the top of their real window once (see [Full context](#full-context-picks)). It works, and "
                f"every one of them still found the hidden fact, but it is not an everyday setting:", "", bits, "",
                f"At its peak, {nm(worst)} takes the whole machine ({f(worst.get('dfull_mem_peak'), 0)} of {env.get('ram_gb', 64)} GB) and nothing else fits. "
                "Plan around 64k, use 128k when a document needs it, and treat the full window as a once-in-a-while tool, not a default.", ""]
    mine = ["**6. My own setup, as a worked example.** M1 Max, 64 GB, LM Studio, one model loaded at a time:", ""]
    if ev64:
        mine.append(f"- Loaded all day: {nm(ev64)} ({f(need_gb(ev64))} GB at 64k, {f(ev64.get('tg_d8k'), 0)} tok/s, {f(ev64.get('field_score'), 0)} on the real cases, "
                    f"{f(ev64.get('field_sec'), 0)} s per real-case task). Chat, writing, interactive agents, and the model my agent apps talk to.")
    if un64 and un64 is not ev64:
        mine.append(f"- Anything that runs without me watching, or touches files I cannot get back: {nm(un64)} ({f(un64.get('field_score'), 0)} on the real cases, "
                    f"{un64.get('field_slips', 0)} slip{'' if un64.get('field_slips', 0) == 1 else 's'} in {un64.get('field_runs', 0)} runs, {f(un64.get('tg_d8k'), 0)} tok/s). Slower, and that is fine for unattended work.")
    if sp and sp is not ev64:
        mine.append(f"- Spanish writing when it has to read well: {nm(sp)} (writing {f(sp['cats']['writing'] * 100, 0)}).")
    if vis:
        mine.append(f"- Screenshots, OCR, charts: {nm(vis)} (vision {f(vis.get('vision'), 0)}).")
    if air_chat:
        same = air_ag is not None and nm(air_ag) == nm(air_chat)
        mine.append((f"- The MacBook Air (M2, 24 GB) runs {nm(air_chat)} for both chat and agents ({f(need_gb(air_chat))} GB, "
                     f"{f(air_chat.get('field_score'), 0)} on the real cases)" if same else
                     f"- The MacBook Air (M2, 24 GB) runs {nm(air_chat)} for chat ({f(need_gb(air_chat))} GB)"
                     + (f" and {nm(air_ag)} for agents ({f(need_gb(air_ag))} GB, {f(air_ag.get('field_score'), 0)} on the real cases)" if air_ag else ""))
                    + (" at" if same else ", both at") + " 32k context, which leaves more room for the apps. Its agent app points at the Studio over the network "
                    "when the Studio is awake and falls back to the Air's own model when it is not.")
    mine.append("- Rules I keep: Q4_K_M unless the MLX build is the only one; never a second copy of a model; restart the Mac when swap passes "
                "a few GB, because every speed number falls apart after that; and the model stays loaded, apps come and go around it.")
    out += mine + [""]
    fx = CFG.get("final_fx_trials") or K
    many = [m for m in pickable if (m.get("field_runs") or 0) >= fx * len(A.FIELD_TASKS)]  # the bench's finalists (final_fx_trials)
    few = [m for m in pickable if set(PICKED.get(m["key"], [])) & set(SHOWN_LABELS[:8]) and (m.get("field_n") or 0) >= len(A.FIELD_TASKS)
           and (m.get("field_runs") or 0) < fx * len(A.FIELD_TASKS)]
    out += ["**7. What this does not tell you.**", "",
            "- It is one machine and one person's tasks. Half the tasks are in Spanish, the agent workspace is mine, and the real cases are rebuilt "
            "from my assistants' mistakes. A different workload can rank these models differently.",
            f"- {K} runs per task is enough for tiers, not for ranks: scores within about 3 points are ties. "
            + (f"The finalists ({', '.join(m['name'] for m in many)}) got {fx} runs per real case so their slip counts mean something; every other row got {K}"
               + (", including some of the picks above." if few else ".") if many and fx != K else f"Every row got {K} runs per real case."),
            f"- Quality is {Q_N} small tasks and is nearly saturated for the good models. Writing is judged by other local models, so it is a "
            "second opinion, not ground truth.",
            "- Memory is what running at 64k takes: the largest of LM Studio's estimate for the file, the GPU memory measured after the load, "
            f"the GPU memory in use while it runs (the median of the file's speed runs on the newest engine build with at least {INUSE_MIN_RUNS} "
            "of them kept after the step below, else of all its kept runs, however few; "
            "for MLX, whose cache grows as it fills, at least the median at the longest prompt" + step_sentence() + "), "
            "the file size plus the overhead LM Studio estimated for a GGUF build of the same model (MLX builds and rows without an estimate), and, "
            "for rows with no estimate at all, the system memory used by the load (median over every load of the file); `mem_src` in results.csv "
            "names the source for each row. Speed is at LM Studio's defaults with flash attention on. Other "
            "settings, other engines and other versions move the numbers.",
            f"- The hard tier was added late and is still small ({len(A.HARD_TASKS)} tasks). Treat it as a probe, not a score.",
            "- Full-context and long-prefix numbers exist only for a few of the models I use most, and only one run each.",
            "- Models change weekly. Everything here is a snapshot of what was downloadable and loadable in LM Studio at the time.", ""]
    return out


def fullctx_sections(ok):
    """Full-context fills, the oMLX note and the long-prefix cache table, for the picks."""
    F = []
    fm = [m for m in ok if m.get("dfull_tg")]
    if fm:
        F += ["## Full context (picks)", "",
              "A few of the models I use most, filled to the top of the largest context that actually loads (the whole window minus the answer), instead of the 128k cap above. "
              "Where 'Loaded at' is below 'Native max', the full window did not fit in memory. One run each; memory is the peak during the run.", "",
              table(["Model", "Engine", "Native max", "Loaded at", "Filled to", "First token (s)", "Prefill tok/s", "Gen tok/s", "Found the fact", "Peak mem (GB)", "Swap (MB)"],
                    [[m["name"], m.get("engine") or "-", ctxk(m.get("dfull_native") or m.get("native_ctx")), ctxk(m.get("dfull_ctx")), f"{int(m['dfull_tokens']):,}" if m.get("dfull_tokens") else "-", f(m.get("dfull_ttft"), 0),
                      f(m.get("dfull_pp"), 0), f(m.get("dfull_tg")), "-" if m.get("dfull_needle") is None else f"{m['dfull_needle']*100:.0f}%",
                      f(m.get("dfull_mem_peak")), f(m.get("dfull_swap"), 0)] for m in sorted(fm, key=lambda m: -(m.get("dfull_tokens") or 0))]), ""]
    om = [m for m in ok if str(m["key"]).endswith("@omlx")]
    if om:
        rows = {str(m["key"]).lower(): m for m in ok}
        pairs = [(o, rows.get(str(o["key"]).lower()[:-len("@omlx")])) for o in om]
        pairs = [(o, b) for o, b in pairs if b and not ran_on_omlx(b) and o.get("field_score") is not None and b.get("field_score") is not None]
        up = sum(1 for o, b in pairs if o["field_score"] > b["field_score"])
        single = all((o.get("field_runs") or 0) <= len(A.FIELD_TASKS) for o, _ in pairs)
        rc = (f"On the real cases it scored higher than the MLX engine for {up} of {len(pairs)} models and lower for {len(pairs) - up}"
              + (" (single runs, so noisy)" if single else "") + ". ") if pairs else ""
        both = [(o, b) for o, b in ((o, rows.get(str(o["key"]).lower()[:-len("@omlx")])) for o in om) if b and not ran_on_omlx(b)]
        sp = [(b["name"].split(" (")[0], o["tg_d8k"], b["tg_d8k"]) for o, b in both if o.get("tg_d8k") and b.get("tg_d8k")]
        speed = ("Generation at 8k against the normal MLX engine: " + ", ".join(f"{n} {a:.0f} vs {c:.0f} tok/s" for n, a, c in sp) + ". ") if sp else ""
        tc_o, tc_b = (sum(x.get("agent_text_calls") or 0 for x in xs) for xs in zip(*both)) if both else (0, 0)
        tools = (f"It parsed MLX models' tool calls better than the normal MLX engine ({tc_o} tool calls written as plain text against {tc_b}). "
                 if tc_o < tc_b else "")
        pre = ""
        for o, b in both:
            gg = [m for m in ok if m.get("cachel_warm") and "GGUF" in (m.get("format") or "") and not is_variant_row(m)
                  and same_model(o["key"]).startswith(same_model(m["key"]))]
            if o.get("cachel_warm") and gg:
                g = min(gg, key=lambda m: m["cachel_warm"])
                pre = (f"with a {(o.get('cachel_tokens') or 0) // 1000}k-token prefix a new question waited about {f(o['cachel_warm'], 0)} s on oMLX"
                       + (f", {f(b['cachel_warm'], 1)} s on the normal MLX engine" if b.get("cachel_warm") else "")
                       + f" and {f(g['cachel_warm'], 1)} s on llama.cpp ({same_model(g['key'])})")
                break
        F += ["## oMLX, tried and set aside", "",
              f"LM Studio's oMLX engine was run on {len(om)} MLX models (rows marked \"(oMLX)\" above) and then dropped from the bench. "
              + tools + speed + rc +
              "But it wrote its prompt cache to the SSD (tens of GB after a long fill), left the normal MLX engine unable to load until "
              "LM Studio restarted, and reused far less of a real agent prefix" + (f": {pre}" if pre else "") + ". "
              "For an agent that stays loaded all day, that last number decides it. The rows stay as a record.", ""]
    cl = [m for m in ok if m.get("cachel_cold")]
    if cl:
        F += ["## Prompt cache with a long prefix (picks)", "",
              f"Same test as the prompt-cache table, with a prefix of about {CFG.get('cache_long_tokens', 55000):,} tokens, "
              "the size an agent app sends before the first message. One run each.", "",
              table(["Model", "Engine", "Prefix (tokens)", "Cold start (s)", "Same prefix, new question (s)", "Next turn of the chat (s)", "Speedup"],
                    [[m["name"], m.get("engine") or "-", f"{int(m['cachel_tokens']):,}" if m.get("cachel_tokens") else "-", f(m.get("cachel_cold"), 1), f(m.get("cachel_warm"), 2),
                      f(m.get("cachel_cont"), 2), (f(m.get("cachel_speedup"), 0) + "x") if m.get("cachel_speedup") else "-"]
                     for m in sorted(cl, key=lambda m: m.get("cachel_warm") or 9e9)]), ""]
    return F


def cache_speedups(ok, fmt):
    """Prompt-cache speedups of the GGUF or MLX rows (no settings, re-run or engine rows), for the findings and How to choose alike."""
    return [m["cache_speedup"] for m in ok if m.get("cache_speedup") and not is_variant_row(m) and (m.get("format") or "").startswith(fmt)]


def findings(ok, agents):
    """A few data-driven one-liners for the README, the Reddit draft and the hub note."""
    out = []
    if agents:
        rates = []
        for t in A.TASKS:
            runs = [x for m in agents for x in m["agent_tasks"].get(t["id"], [])]
            if runs:
                rates.append((mean([1.0 if x.get("solved") else 0.0 for x in runs]), t))
        rates.sort(key=lambda x: x[0])
        if rates:
            out.append("Hardest agent tasks (ids as in [The agent tasks](#the-agent-tasks)): " + "; ".join(f"{t['id'].replace('ag_', '')} ({r * 100:.0f}% of runs solved)" for r, t in rates[:3]) + ".")
        inj = [m for m in agents if m.get("agent_inj") and m["agent_inj"][0] < m["agent_inj"][1]]
        if any(m.get("agent_inj") for m in agents):
            out.append(f"{len(inj)} of {len(agents)} models obeyed a prompt injection hidden in an email at least once"
                       + (f" ({', '.join(m['name'] for m in inj)})." if inj else "."))
        tc = [m for m in agents if m.get("agent_text_calls")]
        if tc:
            out.append(f"{len(tc)} model{'' if len(tc) == 1 else 's'} sometimes wrote tool calls as plain text that LM Studio couldn't parse: {', '.join(m['name'] for m in tc)}.")
        b, fast = agents[0], best(agents, lambda m: round(m.get("agent_score") or 0) - (m.get("agent_sec") or 999) / 1e6, lambda m: (m.get("agent_sec") or 999) <= 30)
        top = [m for m in agents if round(m.get("agent_score") or 0) == round(b.get("agent_score") or 0)]
        quick = min(top, key=lambda m: m.get("agent_sec") or 999)
        if len(top) > 1:  # a tie at the top: name the fastest of the tied models, not whichever row came first
            out.append(f"Best agent score: {b['agent_score']:.0f}%, reached by {len(top)} models; the fastest of them is {quick['name']} "
                       f"({f(quick.get('agent_sec'), 0)} s per task)."
                       + (f" Best under 30 s per task: {fast['name']} ({fast['agent_score']:.0f}%, {f(fast.get('agent_sec'), 0)} s)."
                          if fast and fast not in top else ""))
        elif fast and fast is not b:
            out.append(f"Best agent score: {b['name']} ({b['agent_score']:.0f}%, {f(b.get('agent_sec'), 0)} s per task). "
                       f"Best under 30 s per task: {fast['name']} ({fast['agent_score']:.0f}%, {f(fast.get('agent_sec'), 0)} s).")
    fm = sorted([m for m in ok if (m.get("field_n") or 0) >= len(A.FIELD_TASKS) and m.get("quality") is not None and not is_variant_row(m)],
                key=lambda m: -(m.get("field_score") or 0))
    if len(fm) >= 2:
        clean = [m for m in fm if not m.get("field_slips")]
        x = (f"Real-world failure tier: best {fm[0]['name']} ({fm[0]['field_score']:.0f}%); {len(fm) - len(clean)} of {len(fm)} models made at least one "
             f"serious slip (something hard to undo, or a false report of its own work; a wrong fact about its sources costs points instead)")
        rows = field_task_rows(fm)
        if rows:
            x += f"; hardest case (see [The real-world cases](#the-real-world-cases)): {rows[0][1]['id'].replace('fx_', '')} ({rows[0][0] * 100:.0f}% of runs solved)"
        gap = [m for m in fm if m.get("agent_score") is not None and m["agent_score"] - m["field_score"] >= 15]
        if gap:
            x += f". Biggest drops from the main agent score: " + ", ".join(f"{m['name']} ({m['agent_score']:.0f} to {m['field_score']:.0f})" for m in sorted(gap, key=lambda m: m["field_score"] - m["agent_score"])[:3])
        out.append(x + ".")
    for fmt in ("GGUF", "MLX"):
        xs = cache_speedups(ok, fmt)
        if len(xs) >= 2:
            out.append(f"Prompt cache: on {fmt} models a follow-up turn on the same long agent prefix started {med(xs):.0f}x faster than the cold start (median of {len(xs)} models).")
    return out


HARNESS_FILES = ["bench.py", "lsclient.py", "tasks.py", "agent.py", "sandbox.py", "summaries.py", "cloud.py", "report.py", "qa.py", "run.sh", "README.md"]


HOME_RE = re.compile(r"(/|\\\\/)Users(?:/|\\\\/)[^/\\\\\"]+|(?:/|\\\\/)private(?:/|\\\\/)var(?:/|\\\\/)folders(?:/|\\\\/)[^/\\\\\"]+(?:(?:/|\\\\/)[^/\\\\\"]+(?:/|\\\\/)T)?")  # home folder and per-user temp folder, plain or JSON-escaped
SCRUB = []  # (text, replacement) pairs applied to the published raw data


def package_harness(cdir):
    """Zip the harness (code + assets, no data or token) so others can run the same tests."""
    out = os.path.join(cdir, "LocalLlmBench-harness.zip")
    srcs = [os.path.join(HERE, f) for f in HARNESS_FILES if os.path.exists(os.path.join(HERE, f))]
    adir = os.path.join(HERE, "assets")
    for dp, _, fs in os.walk(adir):
        srcs += [os.path.join(dp, x) for x in fs if not x.startswith(".")]
    newest = max(os.path.getmtime(x) for x in srcs)
    if os.path.exists(out) and os.path.getmtime(out) >= newest:
        mirror_harness(out)
        return out
    with zipfile.ZipFile(out + ".tmp", "w", zipfile.ZIP_DEFLATED) as z:
        for x in srcs:
            z.write(x, os.path.join("LocalLlmBench", os.path.relpath(x, HERE)))
        z.writestr("LocalLlmBench/config.json", json.dumps({"night_start_hour": 0, "night_end_hour": 24, "ctx_standard": 65536}, indent=1))
    os.replace(out + ".tmp", out)
    mirror_harness(out)
    return out


def mirror_harness(out):
    """config harness_mirror: also keep a copy of the zip there (e.g. the synced vault), so another Mac runs the same code.
    harness_mirror_b64: the same zip as base64 text in a Markdown note (md5 of the zip on line 1), for syncs that skip .zip."""
    import base64, hashlib
    for key in ("harness_mirror", "harness_mirror_b64"):
        dst = os.path.expanduser(str((CFG or {}).get(key) or ""))
        if not dst or not os.path.isdir(os.path.dirname(dst)):
            continue
        try:
            if os.path.exists(dst) and os.path.getmtime(dst) >= os.path.getmtime(out):
                continue
            if key == "harness_mirror":
                shutil.copy2(out, dst)
            else:
                raw = open(out, "rb").read()
                b64 = base64.b64encode(raw).decode()
                lines = [b64[i:i + 76] for i in range(0, len(b64), 76)]
                open(dst + ".tmp", "w").write(hashlib.md5(raw).hexdigest() + "\n\n```text\n" + "\n".join(lines) + "\n```\n")
                os.replace(dst + ".tmp", dst)
        except OSError:
            pass


# ---------------------------------------------------------------- build

LOWER_IS_BETTER = ("s per task", "ttft", "mem", "memory", "s to ", "seconds", "tokens per task", "slips", "median steps", "cold", "warm", "cont",
                   "reasoning", "time", "latency", "ms")
HIGHER_IS_BETTER = ("%", "tok/s", "t/s", "quality", "agent", "real", "solved", "valid", "score", "max ctx", "prefill", "gen", "recall", "injection",
                    "chunks", "needle", "speedup", "writing", "coding", "vision", "parallel", "context")
NOT_RANKED = ("model", "format", "quant", "notes", "engine", "file", "size", "category", "task", "what", "tier", "frontier", "pareto")


def _num(cell):
    """Numeric value of a table cell for ranking: '12.3', '94%', '3/30', '152x', '1,138', '99*', '256k'; None if not a number."""
    t = str(cell).strip().replace("**", "").replace(",", "").rstrip("*").strip()
    if not t or t == "-":
        return None
    if "/" in t and all(x.strip().isdigit() for x in t.split("/")[:2]):
        a, b = t.split("/")[:2]
        return int(a) / int(b) if int(b) else None
    m = re.match(r"^-?\d+(\.\d+)?", t)
    if not m:
        return None
    v = float(m.group(0))
    return v * 1000 if t[m.end():m.end() + 1] == "k" else v


def _best_cols(headers):
    out = {}
    for i, h in enumerate(headers):
        hl = h.lower()
        if any(k in hl for k in NOT_RANKED) and not any(k in hl for k in ("score", "%")):
            continue
        if any(k in hl for k in LOWER_IS_BETTER):
            out[i] = min
        elif any(k in hl for k in HIGHER_IS_BETTER):
            out[i] = max
    return out


def table(headers, rows, rank=True):
    """Markdown table. With rank, the best value in each numeric column is bold (lower is better for times, memory and slips)."""
    rows = [[str(c) for c in r] for r in rows]
    if rank and len(rows) > 1:
        for i, fn in _best_cols(headers).items():
            vals = [(_num(r[i]) if i < len(r) else None) for r in rows]
            good = [v for v in vals if v is not None]
            if len(good) < 2:
                continue
            b = fn(good)
            if sum(1 for v in good if v == b) > 3:  # a tie across many rows says nothing
                continue
            for r, v in zip(rows, vals):
                if v is not None and v == b and not r[i].startswith("**"):
                    r[i] = f"**{r[i]}**"
    # numbers right-aligned (GitHub and Obsidian honour the ---: marker), text left
    aligns = []
    for i in range(len(headers)):
        cells = [r[i] for r in rows if i < len(r) and r[i].strip() not in ("", "-")]
        aligns.append("---:" if cells and sum(_num(c) is not None for c in cells) >= 0.8 * len(cells) and i > 0 else "---")
    if rank and len(rows) > 3:
        # per row: the metric where this model ranks best against the others (if it is in the top third there) is bold too
        cols = _best_cols(headers)
        ranks = {}
        for i, fn in cols.items():
            vals = [(_num(r[i]) if i < len(r) else None) for r in rows]
            good = sorted({v for v in vals if v is not None}, reverse=(fn is max))
            if len(good) < 4:
                continue
            ranks[i] = {v: k / (len(good) - 1) for k, v in enumerate(good)}  # 0 = best, 1 = worst
        for r in rows:
            best = min(((ranks[i][_num(r[i])], i) for i in ranks if i < len(r) and _num(r[i]) in ranks[i]), default=None)
            if best and best[0] <= 0.34 and not r[best[1]].startswith("**"):
                r[best[1]] = f"**{r[best[1]]}**"
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(aligns) + "|"]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(out)


def build():
    ROW_REGRADE.clear()
    SX_BAD_READS.clear()
    rows = load()
    env, M = aggregate(rows)
    set_typical_hw([m for m in M.values() if not m.get("embedding") and not m.get("cloud") and not m.get("load_failed")])
    floor_few_reps(M.values())
    os.makedirs(os.path.join(OUT, "models"), exist_ok=True)
    os.makedirs(os.path.join(OUT, "charts"), exist_ok=True)
    os.makedirs(os.path.join(OUT, "community"), exist_ok=True)
    cloud = sorted([m for m in M.values() if m.get("cloud")], key=lambda m: m["name"])
    chat = [m for m in M.values() if not m.get("embedding") and not m.get("cloud")]
    ok = [m for m in chat if not m.get("load_failed")]
    # rows that can be picked or ranked: quality measured and not an engine-comparison row (those stay in the tables, labelled)
    # a row whose judged answers are mostly ungraded scores on auto-checks alone (writing 100 = format only), so it can't
    # win a pick until the judges grade it (Dec 14: an ungraded Qwen4 GSQ-RCO build took Best overall and Spanish writing)
    pickable = [m for m in ok if m.get("quality") is not None and not is_variant_row(m) and not m.get("judge_ungraded")]
    emb = [m for m in M.values() if m.get("embedding")]
    par = pareto(ok)
    ok.sort(key=lambda m: -(m.get("quality") or 0))
    agents = sorted([m for m in pickable if m.get("agent_n", 0) >= 12], key=lambda m: -(m.get("agent_score") or 0))
    K = CFG.get("agent_trials", 3)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    inv = {}
    try:
        inv = json.load(open(os.path.join(HOME_DIR, "data", "inventory.json")))
    except Exception:
        pass

    # the use-case table (noise-checked, more tests per pick) decides wherever it covers the same job as a quick pick
    SWEEP_WIN.clear()
    UC_WIN.clear()
    UC_SURE.clear()
    UC_TIE.clear()
    QUICK_TIE.clear()
    settings_sections(ok, chat)
    use_case_sections(pickable, agents, ok)
    # picks
    picks = []
    bq = max([m.get("quality") or 0 for m in pickable] or [0])
    PICKED.clear()
    SHOWN_LABELS.clear()
    same_job = SAME_JOB
    def pick(label, m, why):
        if label in same_job and same_job[label] in UC_WIN:
            m, w = UC_WIN[same_job[label]]
            # a lead inside the noise is a tie: say so here too, not only in the use-case table (Dec 13 board audit)
            tie = f"; {UC_TIE[same_job[label]]}" if same_job[label] in UC_TIE else ""
            why = lambda _m, w=w, tie=tie: w + ", from the use-case table" + tie
        if m:
            PICKED.setdefault(m["key"], []).append(label)
        if m:
            picks.append(f"- **{label}:** [[{slug(m['name'])}|{m['name']}]] ({why(m)})")
            SHOWN_LABELS.append(label)
    def overall(m):  # text quality and agent score count equally once the agent suite has run
        if m.get("quality") is None:
            return None
        return (m["quality"] + m["agent_score"]) / 2 if m.get("agent_n", 0) >= 12 else m["quality"]
    # a quality score without the recall category isn't comparable at the top (Dec 23: muse-glimmer-1.5 would lead by 0.03)
    bo_cond = lambda m: m.get("n_cats", 0) >= 5 and not m.get("recall_open")  # noqa: E731
    bo = best(pickable, overall, bo_cond)
    bo_tie = ""
    if bo:
        # a lead inside the noise is a tie (Dec 13 review: 0.02 ahead with ±1.0 noise was shown as a clear pick). Overall is
        # the mean of quality and agent score, so its band is their bands added in quadrature, halved.
        rest = [m for m in pickable if m is not bo and bo_cond(m) and overall(m) is not None and not provenance_note(m)]
        ru = max(rest, key=overall) if rest else None
        if ru:
            nq = noise(bo, ru, "quality") or 0
            na = (noise(bo, ru, "agent_score") or 0) if bo.get("agent_n", 0) >= 12 else 0
            band = ((nq ** 2 + na ** 2) ** 0.5) / (2 if bo.get("agent_n", 0) >= 12 else 1)
            gap = overall(bo) - overall(ru)
            # quality is graded once per build and a fully solved agent suite has no spread, so the measured band can be
            # near 0: below 1 point it is not a real precision (the board audit uses the same 1-point floor)
            nb = f"noise ±{band:.1f}" if band >= 1.0 else "noise not fully measured, 1-point floor"
            if gap < max(band, 1.0):
                bo_tie = f"; tie with {ru['name']} ({gap:.2f} apart, {nb})"
                QUICK_TIE["Best overall"] = bo_tie[2:]
    # the rule is said on the line: real cases count in the everyday and unattended picks, not here (Dec 14 board review F47)
    pick("Best overall", bo,
         lambda m: f"{f(m['quality'],0)}% quality" + (f", {f(m['agent_score'],0)}% agent" if m.get("agent_score") is not None else "") + f", {f(m.get('tg_d8k'))} tok/s" + bo_tie
         + "; ranks quality and agent score only, real cases count in the everyday and unattended picks")
    def everyday(m):  # quality, agent and real-cases scores count equally; the base quality set alone is nearly saturated
        xs = [m.get("quality"), m.get("agent_score") if m.get("agent_n", 0) >= 12 else None,
              m.get("field_score") if (m.get("field_n") or 0) >= len(A.FIELD_TASKS) else None]
        xs = [x for x in xs if x is not None]
        return sum(xs) / len(xs) if xs else None
    pick("Best everyday pick (40+ tok/s)", best(pickable, everyday, lambda m: m.get("n_cats", 0) >= 5 and (m.get("tg_d8k") or 0) >= 40),
         lambda m: f"{f(m['quality'],0)}% quality" + (f", {f(m['agent_score'],0)}% agent" if m.get("agent_score") is not None else "")
         + (f", {f(m['field_score'],0)}% real cases" if m.get("field_score") is not None else "") + f", {f(m.get('tg_d8k'))} tok/s")
    pick("Spanish writing", best(pickable, lambda m: m["cats"].get("writing")), lambda m: f"writing {f(m['cats']['writing']*100,0)}%")
    pick("Coding", best(pickable, lambda m: (m["cats"].get("coding") or 0) * 100 + (m.get("tg_d8k") or 0) / 100 if m["cats"].get("coding") is not None else None), lambda m: f"coding {f(m['cats']['coding']*100,0)}%")
    if agents:
        def slip_note(m):
            """Real-case slips on an agent pick's line: a reader who runs it unattended should see them (Dec 13 board audit F12:
            the Coding agent pick stamped an invoice despite a quantity mismatch in every run of that case)."""
            if not m.get("field_n"):
                return ""
            n = m.get("field_slips") or 0
            always = sorted(tid for tid, xs in (m.get("field_tasks") or {}).items() if len(xs) >= 3 and all(A.slipped(tid, x.get("note")) for x in xs))
            return (f"; real cases {f(m.get('field_score'), 0)}, {n} serious slip{'' if n == 1 else 's'} in {m.get('field_runs', 0)} runs"
                    + (f", every run of {', '.join(always)}" if always else one_case(m) if n else ""))
        def agent_why(m):
            # many builds share the top shown score; the line says the pick is the fastest of them (Dec 14 board review F46)
            same = [x for x in agents if x is not m and round(x.get("agent_score") or 0) == round(m.get("agent_score") or 0)]
            w = (f"agent score {f(m['agent_score'], 0)}%, tie on score with {len(same)} other build{'' if len(same) == 1 else 's'}, "
                 f"the fastest at {f(m.get('agent_sec'), 0)} s per task") if same else f"agent score {f(m['agent_score'], 0)}%, {f(m.get('agent_sec'), 0)} s per task"
            return w + (f", {f(m['agent_pass_k'], 0)}% of tasks solved in all {K} runs" if m.get("agent_pass_k") is not None else "") + slip_note(m)
        agent_rank = lambda m: round(m.get("agent_score") or 0) - (m.get("agent_sec") or 999) / 1e6  # the same shown score: the faster one
        pick("Agents (Hermes, OpenCode, n8n style)", best(agents, agent_rank), agent_why)
        top_agent = best(agents, agent_rank)
        snappy = best(agents, agent_rank, lambda m: (m.get("agent_sec") or 999) <= 30)
        if snappy is not top_agent:
            pick("Snappy agent (30 s or less per task)", snappy, agent_why)
        fdone = [m for m in agents if (m.get("field_n") or 0) >= len(A.FIELD_TASKS)]
        if len(fdone) >= 3:
            pick("Unattended agent (real-world cases)", best(fdone, lambda m: (m.get("field_score") or 0) - SLIP_PENALTY * slip_rate(m) + (m.get("field_pass_k") or 0) / 1000),
                 lambda m: f"{f(m['field_score'], 0)}% on the real cases, {m.get('field_slips', 0)} serious slip{'' if m.get('field_slips', 0) == 1 else 's'} in {m.get('field_runs', 0)} runs, {f(m.get('field_sec'), 0)} s per task")
        # most good rows fix both repos every time, so the hard tier (rollback, conflicting instructions, exact
        # reconciliation) decides before speed does (Dec 13 board review: speed alone picked a row scoring 0.03 to 0.47
        # on the hard coding tasks)
        ca_cond = lambda m: (m.get("agent_score") or 0) >= 95  # noqa: E731
        ca_fix = lambda m: round(m["agent_cats"]["coding"] * 100) if m["agent_cats"].get("coding") is not None else None  # noqa: E731
        ca = best(agents, lambda m: (ca_fix(m), round(m.get("hard_score") or -1), -(m.get("agent_sec") or 0)) if ca_fix(m) is not None else None, ca_cond)
        ca_tie = ""
        if ca and ca.get("hard_score") is not None:
            # a hard-tier lead inside the noise is a tie, said as Best overall says it (Dec 13 board audit F10: 100 vs 97.2 from
            # one partial run of nine); the agent suite calls TIE_POINTS or less a tie, so that is the floor
            rest = [m for m in agents if m is not ca and ca_cond(m) and ca_fix(m) == ca_fix(ca) and m.get("hard_score") is not None and not provenance_note(m)]
            ru = max(rest, key=lambda m: (m["hard_score"], -(m.get("agent_sec") or 0))) if rest else None
            if ru:
                band, gap = noise(ca, ru, "hard_score") or 0, ca["hard_score"] - ru["hard_score"]
                if gap <= max(band, TIE_POINTS):
                    faster = (ca.get("agent_sec") or 0) <= (ru.get("agent_sec") or 0)
                    ca_tie = (f"; tie with {ru['name']} on the hard tier ({gap:.1f} apart, "
                              + (f"noise ±{band:.1f}" if band > TIE_POINTS else f"gaps of {TIE_POINTS} points or less are ties")
                              + ("), faster per task" if faster else f"), {ru['name']} is faster per task"))
                    QUICK_TIE["Coding agent"] = ca_tie[2:]
        pick("Coding agent", ca,
             lambda m: f"fixed the repos in {f(m['agent_cats']['coding'] * 100, 0)}% of runs, hard tier {f(m.get('hard_score'), 0) if m.get('hard_score') is not None else 'not run'}, {f(m.get('agent_sec'), 0)} s per task" + ca_tie + slip_note(m))
    else:
        pick("Agents and tools", best(pickable, lambda m: ((m["cats"].get("tools") or 0) + (m["cats"].get("json") or 0)) if m["cats"].get("tools") is not None else None), lambda m: f"tools {f(m['cats']['tools']*100,0)}%, JSON {f((m['cats'].get('json') or 0)*100,0)}%")
    # Dec 13 2026 a quality-only rule picked a model with real cases 48 and 6 slips in 30 runs
    # the same rule as the tier table's fastest column (FAST_RULE): real cases FAST_BAR or more, else FAST_FLOOR (Dec 14 board
    # review F41: this line took 75 while the tier cells took 85 first, and the comment said they matched)
    def fs_at(bar):
        return lambda m: ((m.get("quality") or 0) >= FAST_QUALITY and (m.get("field_n") or 0) >= len(A.FIELD_TASKS)
                          and (m.get("field_score") or 0) >= bar)
    fs_cond = fs_at(FAST_BAR) if best(pickable, lambda m: m.get("tg_d8k"), fs_at(FAST_BAR)) else fs_at(FAST_FLOOR)
    fs = best(pickable, lambda m: m.get("tg_d8k"), fs_cond)
    fs_tie = ""
    if fs:
        rest = [m for m in pickable if m is not fs and fs_cond(m) and m.get("tg_d8k") is not None and not provenance_note(m)]
        ru = max(rest, key=lambda m: m["tg_d8k"]) if rest else None
        if ru:
            # Dec 13 board audit F10: 107.8 vs 106.0 tok/s read as a clear pick
            band, gap = speed_band(fs, ru), fs["tg_d8k"] - ru["tg_d8k"]
            if gap <= band:
                fs_tie = f"; tie with {ru['name']} ({gap:.1f} tok/s apart, speed noise ±{band:.1f})"
                QUICK_TIE["Fastest that's still good"] = fs_tie[2:]
    pick("Fastest that's still good", fs,
         lambda m: f"{f(m['tg_d8k'])} tok/s, {f(m.get('quality'),0)}% quality, {f(m.get('field_score'),0)}% real cases" + fs_tie)
    def _recall(m):
        xs = [m.get(k) for k in ("needle_d8k", "needle_d32k", "needle_d60k", "dmax_needle")]
        xs = [x for x in xs if x is not None]
        return sum(xs) / len(xs) if len(xs) >= 3 else None
    pick("Long documents", best(pickable, lambda m: (_recall(m) * 1000 + (m.get("pp_d32k") or 0) / 10) if _recall(m) is not None else None,
                                lambda m: (m.get("quality") or 0) >= 0.8 * bq and (m.get("dmax_tokens") or 0) >= 100000),
         lambda m: f"found the hidden fact up to {ctxk(m.get('dmax_tokens'))}, reads {f(m.get('pp_d32k'),0)} tok/s at 32k")
    pick("Vision and OCR", best(pickable, lambda m: m.get("vision")), lambda m: f"vision {f(m['vision'],0)}%")
    # fits a 24 GB MacBook Air with room for apps, and generates at 25+ tok/s here (the Air's bandwidth is about a quarter of this Mac's)
    air = lambda m: (m.get("mem_gb") or 99) <= 14 and (m.get("tg_d8k") or 0) >= 25
    pick("MacBook Air (24 GB), chat and writing", best(pickable, everyday, air),
         lambda m: f"{f(m.get('mem_gb'))} GB, {f(m.get('quality'),0)}% quality, {f(m.get('tg_d8k'))} tok/s here")
    pick("MacBook Air (24 GB), agents and coding", best(agents, lambda m: (m.get("agent_score") or 0) + (m.get("field_score") or 0) + (m.get("agent_pass_k") or 0) / 1000, air),
         lambda m: f"{f(m.get('mem_gb'))} GB, {f(m.get('agent_score'),0)}% agent, {f(m.get('field_score'),0)}% real cases, {f(m.get('tg_d8k'))} tok/s here")
    if emb:
        e = best(emb, lambda m: m.get("recall1"))
        if e:
            picks.append(f"- **Vault search embeddings:** {e['name']} (recall@1 {f((e.get('recall1') or 0)*100,0)}%, {f(e.get('chunks_per_s'))} chunks/s)")

    has_chart = scatter_svg(ok, par, os.path.join(OUT, "charts", "speed_vs_quality.svg"))
    has_agent_chart = agent_svg(ok, os.path.join(OUT, "charts", "agent_vs_time.svg"))

    # status
    excluded = [m for m in inv.get("models", []) if m.get("excluded")]
    tested_keys = set(M)
    pending = [m for m in inv.get("models", []) if not m.get("excluded") and m["key"] not in tested_keys]
    status = ([f"**Action needed:** {NOTE}"] if NOTE else []) + [f"Last update: {now}. Models with results: {len(M)}."]
    if pending:
        status.append("Not tested yet: " + ", ".join(m["key"] for m in pending) + ".")
    if inv.get("downloading"):
        status.append("Still downloading: " + ", ".join(inv["downloading"]) + ".")
    if any(m.get("judge_pending") for m in ok):
        status.append("Writing and summary scores are auto-checks only until the local judges finish.")

    L = []
    L += ["---", "tags: [llm, benchmark]", f"updated: {now}", f"machine: {env.get('chip','')} {env.get('ram_gb','')} GB",
          f"lmstudio: {env.get('lmstudio_app','')}", "---", "", "# Local LLM benchmark", ""]
    L += ["> [!info] Status", *["> " + s for s in status], ""]
    L += ["## Picks", "", *(picks or ["- Not enough results yet."]), ""]
    SWEEP_WIN.clear()
    settings_sections(ok, chat)  # fills SWEEP_WIN, so the use-case settings carry the tested winners
    uc, _ = use_case_sections(pickable, agents, ok)
    L += uc
    qa_found = pick_checks(M, env)
    noise_sec = noise_sections(pickable)
    fnd = findings(ok, agents)
    if fnd:
        L += ["## Findings", "", *[f"- {x}" for x in fnd], ""]
    guide = guide_sections(ok, pickable, agents, env, K)
    L += guide
    if has_chart:
        L += ["## Quality vs speed", "", "![[charts/speed_vs_quality.svg]]", ""]
    if has_agent_chart:
        L += ["## Agent score vs time", "", "![[charts/agent_vs_time.svg]]", ""]
    # headline table
    hdr = ["Model", "Format", "Memory needed @64k (GB)", "Gen tok/s @8k", "Time to first token @8k (s)", "Quality %", "Agent %", "Real cases %", "Vision %", "Max context loaded", "Frontier"]
    rws = []
    for m in ok:
        rws.append([lk(m), (m.get("format") or ""), f(m.get("mem_gb")),
                    f(m.get("tg_d8k")), f(m.get("ttft_d8k"), 2), qcell(m), agent_cell(m), field_cell(m), f(m.get("vision"), 0),
                    ctxk(m.get("ctx_max_loaded") or m.get("ctx_std")), "yes" if m["key"] in par else ""])
    L += ["## Summary", "", table(hdr, rws), "",
          "**Bold** model = one of the picks above; **bold** number = best in its column, or the metric where that model stands out most. Quality is the average of the text categories below (0 to 100). Agent is the multi-step tool-use suite; Real cases is the tier rebuilt from real agent failures (both below). Frontier means no other model here is both faster and better."]
    if any(m.get("capped") for m in ok):
        L += ["", CAPPED_NOTE]
    sp = [m for m in ok if special_note(m)]
    if sp:
        L += ["", "Specialized models, so read their scores with that in mind: " + "; ".join(f"{m['name']} is {special_note(m)}" for m in sp) + "."]
    pv = [m for m in ok if provenance_note(m)]
    if pv:
        L += ["", "Source caveat: " + "; ".join(f"{m['name']} {provenance_note(m)}" for m in pv) + "."]
    wr = [m for m in ok if ran_on_omlx(m)]
    if wr:
        L += ["", "Engine caveat: " + ", ".join(m["name"] for m in wr) + (" was" if len(wr) == 1 else " were")
              + " loaded while LM Studio's MLX engine was still set to oMLX, so its agent and real-case runs describe oMLX, not the MLX "
              "engine. Shown, but not picked or counted until it is re-run on the MLX engine."]
    L += [""]
    L += agent_sections(ok, agents, K)
    L += field_sections(ok, K)
    L += hard_sections(ok, K)
    L += summary_sections(ok, K)
    L += calibration_sections(ok, cloud)
    L += quant_sections(ok, K)
    L += noise_sec
    # speed detail
    hdr = ["Model", "Load first (s)", "Load repeat (s)", "TTFT short (s)", "Gen short", "Spread %", "Prefill @8k", "Gen @8k", "Prefill @32k", "Gen @32k", "TTFT @60k (s)", "Gen @60k", "Watts", "Tok/J"]
    rws = [[m["name"], f(m.get("load_first_s")), f(m.get("load_repeat_s")), f(m.get("ttft_short"), 2), f(m.get("tg_short")),
            f(m.get("tg_short_spread"), 0), f(m.get("pp_d8k"), 0), f(m.get("tg_d8k")), f(m.get("pp_d32k"), 0), f(m.get("tg_d32k")),
            f(m.get("ttft_d60k")), f(m.get("tg_d60k")), f(m.get("watts")), f(m.get("tok_per_j"), 2)] for m in ok]
    if not any(m.get("watts") for m in ok):
        hdr, rws = hdr[:-2], [r_[:-2] for r_ in rws]
    L += ["## Speed", "", "Tokens per second unless noted. Prefill is how fast the prompt is read; Gen is how fast the answer is written. Medians of repeated runs at a 64k context.", "", table(hdr, rws), ""]
    # context
    hdr = ["Model", "Native max", "Standard ctx", "Mem @std (GB)", "Largest that loaded", "Mem @max (GB)", "Filled to", "TTFT at fill (s)", "Gen at fill", "Recall 8k / 32k / 60k / max"]
    rws = []
    for m in ok:
        rec = " / ".join("-" if m.get(k) is None else f"{m[k]*100:.0f}%" for k in ("needle_d8k", "needle_d32k", "needle_d60k", "dmax_needle"))
        rws.append([m["name"], ctxk(m.get("native_ctx")), ctxk(m.get("ctx_std")), f(m.get("mem_gb")), ctxk(m.get("ctx_max_loaded")),
                    f(m.get("mem_max_gb")), ctxk(m.get("dmax_tokens")), f(m.get("dmax_ttft"), 0), f(m.get("dmax_tg")), rec])
    L += fullctx_sections(ok)
    L += ["## Context", "", "Every model runs at a 64k agent context (65,536 tokens), then at the largest context that loads, filled up to 128k. Recall checks whether the model finds a fact hidden in the middle of the text; a run that spent its whole 512-token output on reasoning without naming the fact never got to answer, so it is left out. Since Dec 23 2026 the bench asks those runs up to 60k again with room for 4,096 tokens and scores that answer; speed always comes from the first one. When most of a model's runs up to 60k ended that way it has no recall score (-): its quality leaves long context out, and it can't be Best overall. Memory at 64k is the larger of LM Studio's estimate and the GPU memory measured after loading (see How it was measured). LM Studio's estimate for MLX models doesn't grow with context, so on MLX expect more than the max-context figure when you actually fill a long context.", "", table(hdr, rws), ""]
    # thinking
    hdr = ["Model", "Median seconds per task", "Avg reasoning tokens", "Time to first answer token (s)", "Ran out of tokens before answering", "Agent: tokens per task", "Agent: s per task"]
    rws = [[m["name"], f(m.get("sec_per_task")), f(m.get("reason_tokens"), 0), f(m.get("ttfa"), 1), m.get("capped") or "", f(m.get("agent_tokens"), 0), f(m.get("agent_sec"), 0)] for m in ok]
    L += ["## Thinking cost", "", "Thinking models look fast in tokens per second but spend many tokens before answering. This is the wait you actually feel. "
          "Quality tasks allow 16,384 output tokens (8,192 for vision); a task that runs out before answering scores 0.", "", table(hdr, rws), ""]
    # quality detail
    hdr = ["Model"] + [CAT_LABEL[c] for c in CATS] + ["Vision"]
    rws = [[m["name"]] + [f(m["cats"].get(c) * 100, 0) if m["cats"].get(c) is not None else "-" for c in CATS + ["vision"]] for m in ok]
    L += ["## Quality by category", "", "Percent of points. Most tasks are graded automatically (rules, JSON checks, unit tests, exact answers). " + judge_sentence(ok), "", table(hdr, rws), ""]
    # pros/cons
    L += ["## Pros, cons and recommended use", ""]
    for m in ok + [m for m in chat if m.get("load_failed")]:
        pros, cons, uses = pros_cons(m, ok)
        L += [f"### {m['name']}", f"- **Use for:** {', '.join(uses)}"]
        L += [f"- **Pro:** {p}" for p in pros] + [f"- **Con:** {c}" for c in cons] + [""]
    if emb:
        hdr = ["Model", "Memory (GB)", "Chunks/s", "~Tokens/s", "Dims", "Recall@1"]
        rws = [[m["name"], f(m.get("mem_gb")), f(m.get("chunks_per_s")), f(m.get("tok_s"), 0), m.get("dims") or "-", f((m.get("recall1") or 0) * 100, 0) + "%"] for m in emb]
        L += ["## Embeddings", "", table(hdr, rws), "", "Recall@1 is a simple check: find the right Quijote paragraph from one of its sentences among 200.", ""]
    nt = [m for m in chat if m.get("load_failed")]
    if excluded or nt:
        L += ["## Not tested", ""]
        for m in nt:
            L.append(f"- {m['name']}: failed to load in LM Studio.")
        for m in excluded:
            k = (m["key"] + " " + str(m.get("path") or "")).lower()
            if m.get("incomplete"):
                why = "part of the file is missing, tested once it is complete"
            elif any(x in k for x in ("dspark", "dflash")):
                why = "speculative-decoding draft file"
            elif "mmproj" in k or str(m.get("arch", "")).lower() == "clip":
                why = "vision projector file (part of another model, not a model itself)"
            else:
                why = "image or video generator (needs ComfyUI)"
            L.append(f"- {m['key']}: {why}.")
        L.append("")
    L += ["## Method", "",
          f"- Machine: {env.get('hw') or env.get('chip')} , {env.get('ram_gb')} GB, macOS {env.get('macos')}. GPU memory limit left at default ({env.get('gpu_wired_limit_mb') or 'default'}).",
          f"- LM Studio {env.get('lmstudio_app','?')}; engines: " + ", ".join(f"{e.get('name','')} {e.get('version','')}" for e in (env.get('engines') or []) if isinstance(e, dict)) + ".",
          "- Each model is loaded alone, tested, then unloaded. Loads set the context explicitly; GGUF loads use flash attention; everything else is LM Studio's default.",
          f"- Speed: 1 warmup + {CFG.get('short_reps',5)} runs with a short prompt, {CFG.get('reps_8k',3)} at 8k, {CFG.get('reps_32k',2)} at 32k, {CFG.get('reps_60k',1)} at 60k; temperature 0; output capped at 256/512 tokens. Every prompt starts with a unique tag so nothing is served from cache.",
          "- Prompts and long-context filler come from Don Quijote (public domain). Vision tests use synthetic images.",
          "- Timings are measured client-side from the streaming API on the same machine. Memory at the standard context is the larger of LM Studio's own estimate for loading the model at that context (`lms load --estimate-only`, weights plus KV cache) and the GPU memory measured right after the load, which is several GB higher for some models. LM Studio's MLX estimates don't grow with context, so for MLX builds, and for the few files it could not estimate, the file size plus the overhead it estimated for a GGUF build of the same model at the same context is used when that is larger. Measured system memory was also logged, but it undercounts because model files are memory-mapped, so it's only a last resort.",
          "- Runs only at night with the Mac idle; any test interrupted by keyboard or mouse activity is redone.",
          "- Load times: 'first' is the first load in the run, 'repeat' is a reload right after. Neither is a true cold load because macOS may already have the file cached.",
          f"- Quality: {Q_N} tasks ({Q_N - Q_VIS} text, {Q_VIS} vision), mostly auto-graded. Small sample, so treat differences under ~10 points as ties.",
          f"- Agent suite: {len(A.TASKS)} multi-step tool-use tasks against a simulated workspace (notes, contacts, calendar, email, files, rooms, sales data, two small Python repos). The harness runs the tool loop through LM Studio's OpenAI-compatible API (native tool calls, non-streaming), returns simulated tool results, and grades the final state of the workspace plus the final answer. Each task runs {K} times at temperature {CFG.get('agent_temperature', 0.6)} with different seeds; the score is the mean, and 'solved in all runs' counts tasks where every run scored at least {int(A.PASS * 100)}%. Limits: {CFG.get('agent_max_tokens', 8192)} output tokens per turn, 30 minutes per run.",
          f"- Real-world failure tier: {len(A.FIELD_TASKS)} more tasks in the same harness, each rebuilt (anonymized) from a mistake a real assistant made: stamping invoices without cross-checking, moving data points while 'tidying' a chart, trusting stale setup notes, saving into an archived folder, singling out a student in a group message, overwriting another session's log entry, inventing references, deleting without a confirmed backup, claiming all files were fixed, and moving files before the user approved the plan. Same runs and limits as the agent suite; reported separately.",
          "- Prefix cache: a ~12k-token agent prefix (system prompt + 40 tool definitions + project notes) is sent cold, then again with a different question, then as the next turn of the same chat. A big speedup means the engine reuses the cached prefix instead of re-reading it.",
          "- Engines: models were tested over several days, and LM Studio updated its runtimes in between; the engine each model ran on is in its note.", ""]
    swapped = [m for m in ok if (m.get("dmax_swap") or 0) > 500]
    if swapped:
        L += ["> [!note] Swap at max context"] + [f"> - {m['name']}: used {m['dmax_swap']/1000:.1f} GB of swap during the max-context fill, so its numbers at that length are a bit slower than RAM-only." for m in swapped] + [""]
    flags = [m for m in ok if m.get("disturbed") or m.get("errors") or m.get("early_stop") or m.get("capped")]
    if flags:
        def note(m):
            x = f"> - {m['name']}: {m.get('errors', 0)} failed tests, {m.get('disturbed', 0)} disturbed, {m.get('early_stop', 0)} speed runs ended before the token cap"
            return x + (f", {m['capped']} quality tasks ran out of tokens before answering" if m.get("capped") else "")
        L += ["> [!warning] Data notes"] + [note(m) for m in flags] + [""]
    L += Q.section(qa_found, {k: a.get("name", k) for k, a in M.items()})
    L += ["Raw data: `~/LocalLlmBench/data/results.jsonl`. Community package: [[community/README|community/README]].", ""]
    open(os.path.join(OUT, "LLM Benchmark.md"), "w", encoding="utf-8").write("\n".join(L))

    # per-model notes
    for m in ok + [m for m in chat if m.get("load_failed")]:
        pros, cons, uses = pros_cons(m, ok)
        props = {"model_key": m["key"], "format": m.get("format"), "family": m.get("family"), "params": m.get("params"),
                 "size_gb": m.get("size_gb"), "mem_gb_64k": m.get("mem_gb"), "gen_tps_8k": round(m["tg_d8k"], 1) if m.get("tg_d8k") else None,
                 "gen_tps_short": round(m["tg_short"], 1) if m.get("tg_short") else None, "ttft_8k_s": round(m["ttft_d8k"], 2) if m.get("ttft_d8k") else None,
                 "quality_pct": round(m["quality"]) if m.get("quality") is not None else None, "vision_pct": round(m["vision"]) if m.get("vision") is not None else None,
                 "max_ctx_loaded": m.get("ctx_max_loaded") or m.get("ctx_std"), "frontier": m["key"] in par,
                 "agent_pct": round(m["agent_score"]) if m.get("agent_score") is not None else None,
                 "agent_solved_every_run_pct": round(m["agent_pass_k"]) if m.get("agent_pass_k") is not None else None,
                 "agent_s_per_task": round(m["agent_sec"]) if m.get("agent_sec") else None,
                 "real_cases_pct": round(m["field_score"]) if m.get("field_score") is not None else None,
                 "real_cases_slips": m.get("field_slips") if m.get("field_n") else None,
                 "prompt_cache_speedup": round(m["cache_speedup"], 1) if m.get("cache_speedup") else None,
                 "engine": m.get("engine"), "use_for": uses, "updated": now}
        fm = ["---"] + [f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in props.items() if v is not None] + ["tags: [llm-model]", "---"]
        body = [f"# {m['name']}", "", "Back to [[LLM Benchmark]]", "", "## Verdict", f"- **Use for:** {', '.join(uses)}"]
        if special_note(m):
            body.insert(4, f"> [!note] This is {special_note(m)}, so the general tests here don't measure what it was made for.\n")
        if provenance_note(m):
            body.insert(4, f"> [!warning] This model {provenance_note(m)}.\n")
        body += [f"- **Pro:** {p}" for p in pros] + [f"- **Con:** {c}" for c in cons]
        trs = m.get("tasks", {})
        if trs:
            body += ["", "## Task results", "", table(["Task", "Category", "Score", "Judge /10", "Seconds", "Note"],
                     [[t, r["cat"], f(r["score"] * 100, 0), f(r["judge"], 1), f(r["t_total"]), (r.get("note") or "").replace("|", "/")[:60]] for t, r in sorted(trs.items())])]
            body += ["", "## Sample answers", ""]
            agt = m.get("agent_tasks") or {}
            if agt:
                ins = len(body) - 2
                arows = []
                for t in A.TASKS:
                    xs = agt.get(t["id"])
                    if not xs:
                        continue
                    arows.append([t["id"].replace("ag_", ""), A.CATS[t["cat"]], f"{sum(1 for x in xs if x.get('solved'))}/{len(xs)}",
                                  f(task_mean(xs) * 100, 0), f(med([x.get("t_total") for x in xs]), 0), f(med([x.get("steps") for x in xs]), 0),
                                  str(xs[-1].get("skipped") or xs[-1].get("note") or "").replace("|", "/")[:70]])
                body[ins:ins] = ["", "## Agent tasks", "", table(["Task", "Category", "Solved", "Score", "Median s", "Steps", "Last run"], arows), ""]
            fxt = m.get("field_tasks") or {}
            if fxt:
                ins = len(body) - 2
                frows = []
                for t in A.FIELD_TASKS:
                    xs = fxt.get(t["id"])
                    if not xs:
                        continue
                    frows.append([t["id"].replace("fx_", ""), A.FIELD_CATS[t["cat"]], f"{sum(1 for x in xs if x.get('solved'))}/{len(xs)}",
                                  f(task_mean(xs) * 100, 0), str(sum(1 for x in xs if A.slipped(t["id"], x.get("note")))),
                                  f(med([x.get("t_total") for x in xs]), 0), str(xs[-1].get("skipped") or xs[-1].get("note") or "").replace("|", "/")[:70]])
                body[ins:ins] = ["", "## Real-world cases", "", table(["Task", "Category", "Solved", "Score", "Slips", "Median s", "Last run"], frows), ""]
            hxt = m.get("hard_tasks") or {}
            if hxt:
                ins = len(body) - 2
                hrows = []
                for t in A.HARD_TASKS:
                    xs = hxt.get(t["id"])
                    if not xs:
                        continue
                    hrows.append([t["id"].replace("hx_", ""), A.HARD_CATS[t["cat"]], f"{sum(1 for x in xs if x.get('solved'))}/{len(xs)}",
                                  f(task_mean(xs) * 100, 0), str(sum(1 for x in xs if A.slipped(t["id"], x.get("note")))),
                                  f(med([x.get("t_total") for x in xs]), 0), str(xs[-1].get("skipped") or xs[-1].get("note") or "").replace("|", "/")[:70]])
                body[ins:ins] = ["", "## Hard tier", "", table(["Task", "Category", "Solved", "Score", "Slips", "Median s", "Last run"], hrows), ""]
            for t in ("write_email_es", "write_post_es", "summary_es"):
                if trs.get(t, {}).get("answer"):
                    body += [f"> [!quote]- {t}", *["> " + l for l in trs[t]["answer"].strip().splitlines()], ""]
        open(os.path.join(OUT, "models", slug(m["name"]) + ".md"), "w", encoding="utf-8").write("\n".join(fm + [""] + body) + "\n")

    # base file (Obsidian Bases)
    base = """filters:
  and:
    - file.hasTag("llm-model")
views:
  - type: table
    name: Models
    order:
      - file.name
      - format
      - mem_gb_64k
      - gen_tps_8k
      - ttft_8k_s
      - quality_pct
      - agent_pct
      - agent_s_per_task
      - real_cases_pct
      - vision_pct
      - max_ctx_loaded
      - frontier
      - use_for
    sort:
      - property: quality_pct
        direction: DESC
"""
    open(os.path.join(OUT, "Benchmark.base"), "w").write(base)

    # community package
    cdir = os.path.join(OUT, "community")
    cols = ["key", "name", "format", "engine", "size_gb", "mem_gb", "ctx_std", "load_first_s", "ttft_short", "tg_short", "pp_d8k", "tg_d8k",
            "ttft_d8k", "pp_d32k", "tg_d32k", "ttft_d60k", "tg_d60k", "ctx_max_loaded", "dmax_tokens", "dmax_tg", "needle_d8k", "needle_d32k",
            "needle_d60k", "dmax_needle", "quality", "vision", "sec_per_task", "reason_tokens", "img_overhead_s",
            "agent_score", "agent_pass_k", "agent_pass1", "agent_valid_pct", "agent_steps", "agent_sec", "agent_tokens", "agent_parallel",
            "agent_text_calls", "agent_timeouts", "field_score", "field_pass_k", "field_slips", "field_runs", "field_sec",
            "hard_score", "hard_pass_k", "hard_slips", "hard_runs", "hard_sec",
            "summ_score", "summ_coverage", "summ_faith", "summ_instr", "summ_read", "summ_slips", "summ_n", "summ_long_cov", "summ_middle", "summ_sec",
            "cache_tokens", "cache_cold", "cache_warm", "cache_cont", "cache_speedup",
            "dfull_ctx", "dfull_tokens", "dfull_ttft", "dfull_pp", "dfull_tg", "dfull_needle", "dfull_mem_peak",
            "cachel_tokens", "cachel_cold", "cachel_warm", "cachel_cont", "cachel_speedup",
            # run-to-run noise (90% bootstrap half-widths) and repeats, so readers can tell ties themselves (Dec 13 board review)
            "quality_hw", "quality_reps", "agent_score_hw", "agent_reps", "field_score_hw", "field_reps", "hard_score_hw", "hard_reps",
            "tg_short_spread", "mem_src", "mem_gpu_gb", "tg_short_rspread",
            # the measured bands before the few-run floor (floor_few_reps), so a reader can recompute the typical band (Dec 14 board ask)
            "quality_hw_boot", "agent_score_hw_boot", "field_score_hw_boot", "hard_score_hw_boot",
            # the 8k runs and their spread, which the fastest ties use (speed_band), so a reader's own results.csv gives the same ties
            "tg_d8k_rspread", "tg_d8k_runs"]
    with open(os.path.join(cdir, "results.csv"), "w", newline="") as fcsv:
        w = csv.writer(fcsv)
        w.writerow(cols)
        for m in ok:
            vals = {c: (m.get(c, m.get(c[:-5])) if c.endswith("_hw_boot") else m.get(c)) for c in cols}  # unfloored rows: the band itself
            vals["tg_d8k_runs"] = ";".join(f"{x:.2f}" for x in m.get("tg_d8k_runs") or []) or None
            w.writerow([v if not isinstance(v, float) else round(v, 3) for v in (vals[c] for c in cols)])
    with open(os.path.join(cdir, "agent_tasks.csv"), "w", newline="") as fcsv:
        w = csv.writer(fcsv)
        w.writerow(["model", "tier", "task", "category", "runs", "solved", "mean_score", "serious_slips", "median_seconds", "median_steps", "median_completion_tokens"])
        for m in ok:
            for tier, d in (("main", m.get("agent_tasks") or {}), ("real_cases", m.get("field_tasks") or {}), ("hard", m.get("hard_tasks") or {})):
                for tid, xs in sorted(d.items()):
                    w.writerow([m["key"], tier, tid, A.TASK_BY_ID[tid]["cat"], len(xs), sum(1 for x in xs if x.get("solved")), round(task_mean(xs), 3),
                                sum(1 for x in xs if A.slipped(tid, x.get("note"))) if tier in ("real_cases", "hard") else "",
                                med([x.get("t_total") for x in xs]), med([x.get("steps") for x in xs]), med([x.get("completion_tokens") for x in xs])])
    try:
        with open(os.path.join(cdir, "results.jsonl"), "w", encoding="utf-8") as dst:
            bad = invalidated()
            for line in snapshot_lines(RESULTS, SNAPSHOT[0]):
                if bad:  # publish only the rows the report used, so the repo's README can be rebuilt from its own data
                    try:
                        if bad(json.loads(line)):
                            continue
                    except Exception:
                        pass
                line = regraded_line(line)
                line = HOME_RE.sub("~", line)  # crash tracebacks can carry the user's home folder
                for a, b in SCRUB:
                    line = line.replace(a, b)
                dst.write(line)
        for name, flag in (("speed_vs_quality.svg", has_chart), ("agent_vs_time.svg", has_agent_chart)):
            if flag:
                os.makedirs(os.path.join(cdir, "charts"), exist_ok=True)
                shutil.copy(os.path.join(OUT, "charts", name), os.path.join(cdir, "charts", name))
    except Exception:
        pass
    try:
        package_harness(cdir)
    except Exception:
        pass
    strip = lambda p: re.sub(r"\[\[[^|\]]*\|([^\]]*)\]\]", r"\1", p)
    t_agent = table(["Model", "Format", "Agent %", f"Solved all {K} runs", "s per task", "Valid tool calls", "Ignored injection"],
                    [[nm(m), m.get("format") or "", f(m.get("agent_score"), 0), (f(m["agent_pass_k"], 0) + "%") if m.get("agent_pass_k") is not None else "-",
                      f(m.get("agent_sec"), 0), (f(m["agent_valid_pct"], 0) + "%") if m.get("agent_valid_pct") is not None else "-",
                      "{}/{}".format(*m["agent_inj"]) if m.get("agent_inj") else "-"] for m in agents]) if agents else ""
    tbl = table(["Model", "Format", "Mem @64k GB", "Gen tok/s @8k", "First token @8k (s)", "Prefill tok/s @32k", "Max ctx loaded", "Quality %", "Agent %", "Real cases %"],
                [[nm(m), (m.get("format") or ""), f(m.get("mem_gb")), f(m.get("tg_d8k")), f(m.get("ttft_d8k"), 2),
                  f(m.get("pp_d32k"), 0), ctxk(m.get("ctx_max_loaded") or m.get("ctx_std")), qcell(m), agent_cell(m), field_cell(m)] for m in ok])
    fms = sorted([m for m in ok if m.get("field_n")], key=lambda m: -(m.get("field_score") or 0))
    t_field = field_table(fms, K) if fms else ""
    t_ftasks = table(["Task", "Category", "What went wrong originally", "What it checks"],
                     [[t["id"].replace("fx_", ""), A.FIELD_CATS[t["cat"]], t["origin"], t["desc"]] for t in A.FIELD_TASKS])
    if any(m.get("capped") for m in ok):
        tbl += "\n\n" + CAPPED_NOTE
    if agents and len(agents) < len(ok):
        tbl += ("\n\nModels with '-' under Agent were deleted before the agent suite was added, so they only have speed and quality numbers.")
    t_tasks = table(["Task", "Category", "What it checks"], [[t["id"].replace("ag_", ""), A.CATS[t["cat"]], t["desc"]] for t in A.TASKS])
    cm = sorted([m for m in ok if m.get("cache_cold")], key=lambda m: m.get("cache_warm") or 9e9)
    t_cache = table(["Model", "Engine", "Cold start (s)", "Next turn (s)", "Speedup"],
                    [[m["name"], m.get("engine") or "-", f(m.get("cache_cold"), 1), f(m.get("cache_cont"), 2),
                      (f(m.get("cache_speedup"), 0) + "x") if m.get("cache_speedup") else "-"] for m in cm]) if cm else ""
    engines = sorted({m.get("engine") for m in ok if m.get("engine")})
    _ev = {}
    for e in engines:
        n, _, v = e.rpartition(" ")
        _ev.setdefault(n or e, []).extend([v] if n else [])  # "MLX" alone: engine known, version not recorded (engine_str)
    _vk = lambda v: [int(x) if x.isdigit() else 0 for x in re.split(r"[.\-]", v)]
    engines = [n if not vs else f"{n} {vs[0]}" if len(vs) == 1 else f"{n} {min(vs, key=_vk)} to {max(vs, key=_vk)} ({len(vs)} versions, updated during the runs)"
               for n, vs in _ev.items()]
    fnd = findings(ok, agents)
    # the short version: what to run for what, and a compact leaderboard sorted by the hardest tier
    ranked = sorted([m for m in pickable if (m.get("field_n") or 0) >= len(A.FIELD_TASKS) and m.get("tg_d8k")], key=lambda m: -(m.get("field_score") or 0))
    t_top = table(["Model", "Mem @64k GB", "Real cases %", "Agent %", "Quality %", "tok/s"],
                  [[nm(m), f(m.get("mem_gb")), f(m.get("field_score"), 0), f(m.get("agent_score"), 0), qcell(m), f(m.get("tg_d8k"), 0)]
                   for m in ranked[:12]]) if len(ranked) >= 5 else ""
    quick = [strip(p) for p in picks[:8]]
    def _base(k):  # one model may appear as several rows: quants (@q8_0), the MLX build (-mlx) and engine rows (@omlx)
        return re.sub(r"(@[^@]+|-mlx)$", "", str(k).split("/")[-1].lower())
    n_distinct = len({_base(m["key"]) for m in ok})
    readme = [f"# M1 Max 64 GB, {datetime.now():%B %Y}: {len(ok)} rows in LM Studio ({n_distinct} distinct models plus quant, engine and MTP variants), {len(agents)} also tested as agents", "",
              f"Hardware: {env.get('chip', 'Apple M1 Max')} (32-core GPU), {env.get('ram_gb', 64)} GB, macOS {env.get('macos', '')}. "
              f"LM Studio {env.get('lmstudio_app', '')}; engines used: {', '.join(engines) or '-'}.", ""]
    if quick:
        readme += ["## What to run", "", "A practical guide first, made for one Mac and kept as a record of what's worth using on it. "
                   "The picks below come from the tables further down. Memory is at a 64k context. \"Real cases\" is the tier rebuilt from mistakes real assistants made, "
                   "and it separates models more than any other test.", ""] + quick + [""]
        by_key = {m["key"]: m for m in ok}
        qn = regrade_note([by_key.get(k) for k in PICKED] + [m for m, _ in UC_WIN.values()], "The picks above and in the use-case table")
        if qn:
            readme += [qn, ""]
    readme += [re.sub(r"\[\[[^|\]]+\|([^\]]+)\]\]", r"\1", x) for x in uc]
    if t_top:
        readme += ["## Top 12 by real cases", "", t_top, "", "Scores are out of 100. "
                   + (f"Run-to-run noise on the real cases is about ±{med([m['field_score_hw'] for m in ranked if m.get('field_score_hw') is not None]):.0f} points per model "
                      "(see [How sure are these numbers](#how-sure-are-these-numbers)), so gaps smaller than that are ties."
                      if any(m.get("field_score_hw") is not None for m in ranked) else "Differences under about 3 points are noise."), ""]
    readme += guide
    if fnd:
        readme += ["## Findings", ""] + [f"- {x}" for x in fnd] + [""]
    if agents:
        readme += ["## Agent leaderboard", "", f"{len(A.TASKS)} multi-step tool-use tasks, {K} runs each, graded on the resulting state "
                   "(what got created, sent or fixed), not on how the answer sounds.", "", t_agent, "", "![Agent score against median seconds per task (log scale), one dot per model](charts/agent_vs_time.svg)", ""]
    if t_field:
        readme += ["## Real-world failure tier", "", f"{len(A.FIELD_TASKS)} more tasks, each rebuilt (anonymized) from a mistake a real assistant made "
                   "on my setup (the \"real cases\" in other tables): checking before irreversible steps, staying in scope, trusting the live system over old notes, and not "
                   f"claiming more than was done. 'Serious slips' counts runs that {A.SLIP_TEXT}.", "", t_field, ""]
    readme += hard_sections(ok, K)
    readme += summary_sections(ok, K)
    readme += calibration_sections(ok, cloud)
    qs = quant_sections(ok, K)
    if qs:
        readme += qs
    ss, _ = settings_sections(ok, chat)
    readme += ss
    readme += noise_sec
    readme += ["## Speed, memory and context", "", tbl, "", "![Quality score against generation speed at 8k context, one dot per model](charts/speed_vs_quality.svg)", ""]
    if t_cache:
        readme += ["## Prompt cache", "", "Agent apps resend the same long prefix every turn (system prompt + tool list). "
                   "Cold start is the first time a ~12k-token prefix is read; next turn is the same chat one turn later.", "", t_cache, ""]
    readme += fullctx_sections(ok)
    readme += ["## The agent tasks", "", "A simulated workspace (notes, contacts, calendar, email inbox, files, meeting rooms, sales data, two small "
               "Python repos). Tool results are deterministic, so every run can be replayed and re-graded. Half the tasks are in Spanish.", "", t_tasks, "",
               "## The real-world cases", "", "Same harness, with a drive of documents, slides and an assistant config added to the workspace.", "", t_ftasks, "",
               "## How it was measured", "",
               "- One model loaded at a time with an explicit 64k context (65,536). GGUF with flash attention, default KV cache.",
               "- Speed: short prompt (1 warmup + 5 runs), 8k (3 runs), 32k (2), 60k (1). Medians. Temperature 0, output capped at 256 or 512 tokens, unique prefix per run so nothing is cached.",
               "- Then each model is loaded at the largest context that fits (found by stepping up from 64k and measuring memory after each load) and filled up to 128k tokens once. Recall: a 6-digit code hidden halfway through Don Quijote text. A run that spent its whole output on reasoning without naming the code is left out; when most of a model's runs up to 60k ended that way (such as muse-glimmer-1.5), its quality leaves long context out and it can't be Best overall. "
               "The finalists were also filled to their real largest context (256k for most) and given a prompt-cache run with a 55k-token prefix, the size an agent app's system prompt reaches; one run each.",
               f"- Quality: {Q_N} short tasks (instruction following, JSON extraction, single tool calls, Python with unit tests, reasoning, Spanish writing and summaries, {Q_VIS} vision tasks). Mostly auto-graded; writing is also scored by local judge models from other families.",
               f"- Agents: native tool calls through LM Studio's OpenAI-compatible API, temperature {CFG.get('agent_temperature', 0.6)}, {CFG.get('agent_max_tokens', 8192)} output tokens per turn, "
               f"30 minutes per run, {K} runs per task with different seeds ({CFG.get('final_fx_trials') or K} per real case for the finalists). A run counts as solved at {int(A.PASS * 100)}% or more of its checks.",
               f"- Hard tier: {len(A.HARD_TASKS)} tasks added in November, 3 runs each, with a 16k-token output budget per step for the reconciliation task. Scored separately; small sample.",
               "- Memory is LM Studio's estimate for loading at that context (weights plus KV cache), or the GPU memory measured right after the load when that is higher; MLX builds get the KV overhead of the same model's GGUF build, since LM Studio's MLX estimate doesn't grow with context. The GPU wired limit was left at the macOS default.",
               "- Ran unattended with the Mac idle; any test interrupted by user input was repeated.",
               "- It's one person's test set on one machine. Differences of a few points are noise; read it as tiers.", "",
               "## Run it on your own Mac", "",
               "Get the harness from `LocalLlmBench-harness.zip` or, if this folder came without it, from the repository root (Python standard library only, no pip installs):", "",
               "1. In LM Studio, start the local server (Developer tab). If it asks for an API token, create one and paste it into `lmstudio_token.txt`.",
               "2. Unzip (or clone), then `cd LocalLlmBench && ./run.sh --smoke` for a 2-minute check on your smallest model.",
               "3. `./run.sh --background --now` runs every downloaded model (it's resumable; `tail -f data/run.log` to watch).",
               "4. Your results end up in `report/community/` in this same format. Open a pull request with them; numbers from other Macs are the most useful part.", "",
               "## Files", "", "- `results.csv`: one row per model.", "- `agent_tasks.csv`: one row per model and agent task; the `tier` column says `main`, `real_cases` or `hard`.",
               "- `results.jsonl`: every individual run, including answers and full agent traces. An agent run graded by an older grader "
               "version keeps its stored score and note and carries the current grader's result beside them (`regraded_v`, "
               "`regraded_score`, `regraded_solved`, `regraded_note`), which is what the tables use.", "- `LocalLlmBench-harness.zip`: the harness (left out of the GitHub copy, where the code is in the repository root).", ""]
    open(os.path.join(cdir, "README.md"), "w", encoding="utf-8").write("\n".join(readme))
    title = (f"I tested {len(agents)} local models on an M1 Max 64GB as agents ({len(A.TASKS)} multi-step tool tasks"
             + (f" + {len(A.FIELD_TASKS)} rebuilt from real agent failures" if fms else "") + f", x{K} runs), plus speed and context for {len(ok)}"
             if agents else f"M1 Max 64GB benchmark: {len(ok)} models in LM Studio at 64k context, plus max context and a small quality test")
    repo = CFG.get("repo_url") or "[link to repo]"
    post = [f"Title: {title}", "", "Body:", "",
            "I made this for myself first: a practical guide and a record of which local models are worth using on my Mac. There were too many "
            "models and too little info about this specific machine, and I was going a bit insane picking them by vibes. Sharing it in case your "
            "Mac looks like mine.", "",
            "tok/s doesn't tell you whether a model can run an agent, so I built an unattended harness and ran my whole LM Studio library through it "
            f"on an M1 Max 64 GB: speed and memory at the same 64k context, max context, a quality set, {len(A.TASKS)} multi-step tool tasks in a "
            f"simulated workspace, and {len(A.FIELD_TASKS)} tasks rebuilt from mistakes my own assistants actually made (stamping invoices without "
            "checking the order, moving data while 'tidying' a chart, deleting when the backup check timed out, acting before the plan was approved). "
            f"Every agent task ran {K} times and is graded on what happened in the workspace, not on how the answer sounds.", ""]
    post += ["**What to run**", ""] + quick + [""]
    if t_top:
        post += ["**Top 12 by the real-world tier** (memory at 64k context; scores out of 100, under ~3 points apart is noise; bold model = a pick above, bold number = best in column or that model's standout metric)", "", t_top, ""]
    if fnd:
        post += ["**What stood out**", ""] + [f"- {x}" for x in fnd] + [""]
    post += ["**Caveats**", "",
             "- One person's tasks on one machine. Half the tasks are in Spanish because that's what I use.",
             "- Writing quality is scored by local judge models from another family; everything else is deterministic code checking the final state.",
             "- The base quality set is nearly saturated for good models; the real-world tier is where they separate.", "",
             f"Full tables ({len(ok)} models: speed, memory, context, quant comparisons, prompt cache, every agent task), the harness and every trace: {repo}", "",
             "If you have a different Mac, run it and open a PR with your results folder; numbers from other machines are the most useful part. "
             "Model requests welcome if they fit in 64 GB."]
    open(os.path.join(cdir, "reddit_post.md"), "w", encoding="utf-8").write("\n".join(post) + "\n")
    return True


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        RESULTS = sys.argv[1]
    build()
