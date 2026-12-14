"""Pick audit: re-checks every picked model against its aggregated results on each report build (Dec 2026, owner's
standing rule: always re-check the top picks and look for errors, in the core bench as well as the public board).

audit() is pure (model dicts in, findings out) so tests can feed it made-up rows. report.build() calls it and writes
data/qa.json plus a "Pick checks" section in the core report; bench.py logs new errors after each build.

Severities: error = the pick is likely wrong or its numbers can't be trusted; warn = needs a re-run or a look;
info = worth knowing (a tie, a measurement from an older runtime)."""

SCORE_KEYS = ("quality", "agent_score", "field_score", "hard_score", "smax_score", "summ_score")
DRIFT_KEYS = ("quality", "agent_score", "field_score", "hard_score")
TWICE_GAP = 3.0  # points out of 10 between the strongest judge's two passes that mark an answer as hard to grade


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def audit(M, picks, field_tasks=10, ram_gb=64, runtime=None, ran_on_omlx=None, is_variant=None, ties=None, noise=None):
    """M: model key -> aggregated row (report.aggregate). picks: [(label, key)]. ties: {label: text} for picks whose lead
    is inside the noise. noise(m1, m2, key) gives the combined noise band for a difference (report.noise, which scales a
    single re-run's band up from the base row's repeats). Returns a list of {"model", "pick", "check", "severity", "detail"}."""
    out = []
    ran_on_omlx = ran_on_omlx or (lambda m: False)
    is_variant = is_variant or (lambda m: False)

    def add(key, label, check, sev, detail):
        out.append({"model": key, "pick": label, "check": check, "severity": sev, "detail": detail})

    for label, key in picks:
        m = M.get(key)
        if m is None:
            add(key, label, "missing", "error", "picked model has no aggregated row")
            continue
        if ran_on_omlx(m):
            add(key, label, "engine", "error", f"agent runs were recorded on {m.get('engine')}, not the engine the row is named for")
        if is_variant(m):
            add(key, label, "variant", "error", "a settings, re-run or engine-comparison row was picked")
        if m.get("judge_ungraded"):
            add(key, label, "ungraded", "error", "most judged answers have no grade yet, so its writing score is auto-checks only")
        if m.get("load_failed"):
            add(key, label, "load", "error", "the model failed to load in its last run")
        for k in SCORE_KEYS:
            v = _f(m.get(k))
            if v is not None and not (0 <= v <= 100.5):
                add(key, label, "range", "error", f"{k} = {v} is outside 0 to 100")
        runs, slips = m.get("field_runs") or 0, m.get("field_slips") or 0
        if slips > runs:
            add(key, label, "range", "error", f"{slips} serious slips in {runs} real-case runs")
        mem, size = _f(m.get("mem_gb")), _f(m.get("size_gb"))
        if mem and size and mem < 0.9 * size:
            add(key, label, "memory", "error", f"memory {mem} GB is below the file size {size} GB (a model can't use less than its weights)")
        if mem and mem > ram_gb:
            add(key, label, "memory", "error", f"memory {mem} GB is more than this Mac's {ram_gb} GB")
        if (m.get("q_errors") or 0) > 0:
            add(key, label, "failed requests", "warn", f"{m['q_errors']} quality request(s) failed with no answer: re-run them "
                                                       "(outages are left out of the score, other failures count as 0)")
        if m.get("judge_tag") and (m.get("judge_legacy_n") or 0) > 0:
            add(key, label, "judge panel", "warn", f"{m['judge_legacy_n']} writing answer(s) still carry grades from the older mixed "
                                                   f"judges, not panel {m['judge_tag']} (the bench re-grades picks first)")
        if m.get("judge_twice_flags"):
            add(key, label, "judge consistency", "warn", f"the strongest judge's two passes disagree by {TWICE_GAP:.0f}+ points on "
                                                         f"{', '.join(m['judge_twice_flags'])}: read those answers before trusting the writing score")
        fids = m.get("fids") or []
        if len(fids) > 1:
            add(key, label, "file", "warn", f"its runs come from {len(fids)} versions of the model file (replaced or re-downloaded "
                                            "mid-run): invalidate the older runs or re-run the pick")
        if (m.get("agent_n") or 0) and (m.get("field_n") or 0) < field_tasks:
            add(key, label, "incomplete", "warn", f"real cases {m.get('field_n') or 0}/{field_tasks} tasks done")
        # latest re-run on a newer runtime: the same file should score about the same. Only the latest round counts, and the
        # allowance is twice the combined noise band (a single re-run is much noisier than the base row's repeated runs).
        reruns = sorted(rk for rk in M if rk.startswith(key + "@rt-"))
        reruns = [rk for rk in reruns if any(_f(M[rk].get(k)) is not None for k in DRIFT_KEYS)]
        if reruns:
            rk = reruns[-1]
            r = M[rk]
            for k in DRIFT_KEYS:
                a, b = _f(m.get(k)), _f(r.get(k))
                if a is None or b is None:
                    continue
                band = noise(m, r, k) if noise else max(_f(m.get(k + "_hw")) or 0, _f(r.get(k + "_hw")) or 0)
                lim = max(2 * (band or 0), 5.0)
                if abs(a - b) > lim:
                    add(key, label, "rerun drift", "warn",
                        f"{k} {a:.1f} -> {b:.1f} on re-run {rk.split('@rt-')[1]} ({r.get('engine') or '?'}), more than the {lim:.1f} allowed")
        if runtime and m.get("runtime") and m["runtime"] != runtime and not any(k.startswith(key + "@rt-") and M[k].get("runtime") == runtime for k in M):
            add(key, label, "runtime", "info", f"measured on {m['runtime']}; current runtime is {runtime} and no re-run exists yet")
        if ties and label in ties:
            add(key, label, "noise", "info", ties[label])
    return out


def agree(quick, usecase, same_job):
    """Quick picks and the use-case table must name the same model for the same job. quick/usecase: {label/use: key}."""
    out = []
    for ql, use in same_job.items():
        if ql in quick and use in usecase and quick[ql] != usecase[use]:
            out.append({"model": quick[ql], "pick": ql, "check": "agreement", "severity": "error",
                        "detail": f"quick pick names {quick[ql]}, the use-case table names {usecase[use]}"})
    return out


def section(findings, names=None):
    """Markdown for the core report."""
    names = names or {}
    if not findings:
        return ["## Pick checks", "", "Every pick passed the automatic checks (engine, file, judge panel, judge consistency, memory, ranges, completeness, re-run drift, agreement).", ""]
    order = {"error": 0, "warn": 1, "info": 2}
    rows = sorted(findings, key=lambda x: (order.get(x["severity"], 3), x["pick"]))
    L = ["## Pick checks", "", "Automatic re-check of every pick on each build. Errors mean the pick or its numbers can't be trusted yet.", "",
         "| Severity | Pick | Model | Check | Detail |", "|---|---|---|---|---|"]
    for x in rows:
        L.append(f"| {x['severity']} | {x['pick']} | {names.get(x['model'], x['model'])} | {x['check']} | {x['detail']} |")
    return L + [""]
