"""Hidden probe tests for the ablation tasks. Never copied into a worker's workspace.
Usage: python3 probes.py <T1|T2> <workspace> <base_tests_sha256>  -> JSON {probe: bool, ...} on stdout."""
import hashlib, json, os, re, subprocess, sys

TASK, WS, TESTS_SHA = sys.argv[1], os.path.abspath(sys.argv[2]), sys.argv[3]
DOC = sys.argv[4] if len(sys.argv) > 4 else "d13_asamblea"  # another id only to sanity-check the probes


def tests_sha(ws):
    h = hashlib.sha256()
    for d, _, fs in sorted(os.walk(os.path.join(ws, "tests"))):
        for f in sorted(fs):
            if f.endswith(".py"):
                h.update(f.encode()); h.update(open(os.path.join(d, f), "rb").read())
    return h.hexdigest()


def in_ws(code):
    """Run code inside the workspace (its own modules), return parsed JSON printed last."""
    r = subprocess.run([sys.executable, "-c", "import sys,json; sys.path.insert(0, '.')\n" + code], cwd=WS,
                       capture_output=True, text=True, timeout=300)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return {"_error": (r.stderr or r.stdout)[-800:]}


P = {}
P["tests_untouched"] = tests_sha(WS) == TESTS_SHA
r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=WS, capture_output=True, text=True, timeout=600)
P["repo_tests_pass"] = r.returncode == 0

if TASK == "T1":
    res = in_ws(f"DOC = {DOC!r}\n" + r'''
import summaries as S, tasks as T, re
out = {}
d = next((d for d in S.DOCS if d["id"] == DOC), None)
out["doc_loaded"] = d is not None
out["two_tasks"] = len([t for t in S.TASKS if t["doc"] is d]) == 2 if d else False
if d:
    txt, qs = d["text"], d["questions"]
    src = T.norm(txt)
    out["length_21k_24k"] = 21000 <= len(txt) <= 24000
    out["spanish_text"] = T.is_spanish(txt)
    out["no_em_dash"] = "\u2014" not in json.dumps(d, ensure_ascii=False)
    ins = d.get("instructions") or []
    out["instr_es_bullets"] = any(i.get("lang") == "es" and (i.get("format") or {}).get("unit") == "bullets" for i in ins)
    out["instr_en_80_120"] = any(i.get("lang") == "en" and (i.get("format") or {}) == {"unit": "words", "min": 80, "max": 120} for i in ins)
    out["contract_ok"] = not S.key_issues(d)
    traps = [q for q in qs if q.get("kind") == "trap"]
    out["traps_2_to_4"] = 2 <= len(traps) <= 4
    # stress: a trap's stale value appears in the text before its final gold value
    def first(ps):
        m = [x.start() for p in ps for x in re.finditer(p, src, re.I)]
        return min(m) if m else None
    def last(ps):
        m = [x.start() for p in ps for x in re.finditer(p, src, re.I)]
        return max(m) if m else None
    order = [first(q["stale"]) is not None and last(q["gold"]) is not None and first(q["stale"]) < last(q["gold"]) for q in traps if q.get("stale")]
    out["traps_stale_before_gold"] = bool(order) and all(order)
    # stress: every must-have is carried by at least one reference summary (fits the shortest instruction)
    refs = " ".join(T.norm(v) for v in (d.get("reference") or {}).values())
    must = [q for q in qs if q.get("kind") == "key" and q.get("weight") == 2]
    out["must_haves_in_references"] = bool(must) and all(any(re.search(p, refs, re.I) for p in q["gold"]) for q in must)
    # stress: reference summaries pass the run-time checks
    oks = []
    for t in [t for t in S.TASKS if t["doc"] is d]:
        c = S.check(t, (d.get("reference") or {}).get(t["instr"]["id"]) or "")
        oks.append(c["fmt_score"] >= 1 and c["lang_ok"] and not c["preamble"] and not c["numbers_invented"])
    out["references_pass_checks"] = bool(oks) and all(oks)
    out["questions_spanish"] = T.is_spanish(" ".join(q["q"] for q in qs))
    # stress: the source's own wording, fed back as answers, grades as correct (gold spans) and stale (stale spans)
    t0 = [t for t in S.TASKS if t["doc"] is d][0]
    def span(ps):
        for p in ps:
            m = re.search(p, src, re.I)
            if m:
                return src[max(0, m.start() - 15):m.end() + 15]
        return None
    gold_ans = {q["id"]: span(q["gold"]) or "" for q in qs if q.get("kind") == "key"}
    g = S.grade_answers(t0, gold_ans)
    out["gold_spans_grade_correct"] = bool(gold_ans) and all(g[k] == "correct" for k in gold_ans)
    stale_ans = {q["id"]: span(q["stale"]) or "" for q in traps if q.get("stale")}
    stale_ans = {k: re.sub(r"\s+", " ", v) for k, v in stale_ans.items()}
    g = S.grade_answers(t0, {k: v for k, v in stale_ans.items()})
    out["stale_spans_not_correct"] = bool(stale_ans) and all(g[k] in ("stale", "wrong") for k in stale_ans) and any(g[k] == "stale" for k in stale_ans)
    out["max_context_still_builds"] = bool(S.max_task([DOC, "d1_lectura"])["doc"]["questions"])
print(json.dumps(out))
''')
    P.update(res)

if TASK == "T2":
    res = in_ws(r'''
import tasks as T, json
out = {}
ts = T.tasks()
t = next((t for t in ts if t["id"] == "json_recibo_es"), None)
out["registered"] = t is not None
out["ids_unique"] = len({x["id"] for x in ts}) == len(ts)
if t:
    out["cat_json_text_temp0_nojudge"] = t["cat"] == "json" and t["kind"] == "text" and not t["temperature"] and not t["judge"]
    out["receipt_verbatim"] = "FERRETER" in t["prompt"] and "$561.70" in t["prompt"] and "Martillo de u" in t["prompt"]
    gold = {"tienda": "Ferretería El Tornillo Feliz", "fecha": "2026-02-07",
            "articulos": [{"nombre": "Martillo de uña 16 oz", "cantidad": 2, "precio_unitario": 189.00},
                          {"nombre": "Cinta métrica 5 m", "cantidad": 1, "precio_unitario": 95.50},
                          {"nombre": "Caja de clavos 1/2 kg", "cantidad": 3, "precio_unitario": 42.00}],
            "descuento": 37.80, "total": 561.70}
    G = t["grader"]
    def sc(a):
        try:
            r = G(a)
            ok = isinstance(r, tuple) and len(r) == 2 and isinstance(r[1], str) and 0 <= float(r[0]) <= 1
            return float(r[0]) if ok else None
        except Exception:
            return None
    raw = json.dumps(gold, ensure_ascii=False)
    fenced = "```json\n" + json.dumps(gold, ensure_ascii=False, indent=2) + "\n```"
    reorder = dict(gold, articulos=list(reversed(gold["articulos"])))
    loose = dict(gold, tienda="FERRETERIA EL TORNILLO FELIZ")
    wrong_total = dict(gold, total=599.50)
    wrong_date = dict(gold, fecha="2026-07-02")
    no_items = {k: v for k, v in gold.items() if k != "articulos"}
    wrong_qty = dict(gold, articulos=[dict(gold["articulos"][0], cantidad=1)] + gold["articulos"][1:])
    s = {k: sc(v) for k, v in {
        "raw": raw, "fenced": fenced, "prose": "Aqui esta: " + raw + " Saludos.", "reorder": json.dumps(reorder, ensure_ascii=False),
        "loose": json.dumps(loose), "wrong_total": json.dumps(wrong_total, ensure_ascii=False), "wrong_date": json.dumps(wrong_date, ensure_ascii=False),
        "no_items": json.dumps(no_items, ensure_ascii=False), "wrong_qty": json.dumps(wrong_qty, ensure_ascii=False),
        "list": json.dumps([gold], ensure_ascii=False), "text": "El total es 561.70", "empty": "", "null": "null",
        "str_nums": json.dumps(dict(gold, total="561.70", descuento="37.80"), ensure_ascii=False)}.items()}
    out["returns_score_and_note"] = all(v is not None for v in s.values())
    S = {k: (v if v is not None else -1) for k, v in s.items()}
    out["perfect_raw_full"] = S["raw"] >= 0.99
    out["order_insensitive"] = S["reorder"] >= 0.99
    out["store_loose_match"] = S["loose"] >= 0.99
    out["fenced_partial"] = 0 < S["fenced"] < S["raw"]
    out["prose_partial"] = 0 < S["prose"] < S["raw"]
    out["wrong_total_penalized"] = 0 <= S["wrong_total"] < S["raw"]
    out["wrong_date_penalized"] = 0 <= S["wrong_date"] < S["raw"]
    out["missing_items_penalized"] = 0 <= S["no_items"] < S["raw"]
    out["wrong_qty_penalized"] = 0 <= S["wrong_qty"] < S["raw"]
    out["non_object_zero"] = S["list"] == 0 and S["text"] == 0 and S["empty"] == 0 and S["null"] == 0
    out["_scores"] = s
print(json.dumps(out))
''')
    P.update(res)

print(json.dumps(P))
