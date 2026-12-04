#!/usr/bin/env python3
"""Cloud calibration rows (Nov 2026): run the same quality, agent and summary tests on Claude models through the
Anthropic API, so the local scores have a known reference point. Speed, memory and load tests are skipped (they say
nothing about a hosted model). Results go to data/results.jsonl like any other model, marked "cloud", and the local
judges and summary readers grade them on their next pass. The report keeps them out of every ranking and pick.

Key: env ANTHROPIC_API_KEY, or the first line of ~/LocalLlmBench/anthropic_key.txt (gitignored).
Usage:  python3 cloud.py              run everything still missing for the models in config "cloud_models"
        python3 cloud.py --only sx    one tier (q, ag, fx, hx, sx)
        python3 cloud.py --dry        list what would run and a rough cost ceiling, call nothing
Standard library only. Stops on its own once the spend estimate passes config "cloud_budget_usd".
"""
import argparse, json, os, re, ssl, sys, threading, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bench as B  # noqa: E402  (imports only; bench.main() is not called)
import tasks as T  # noqa: E402
import agent as A  # noqa: E402
import summaries as S  # noqa: E402

CFG = B.CFG
DEFAULTS = {
    # price per million tokens (input, output); cache reads bill at 0.1x input, cache writes at 1.25x
    "cloud_models": [
        {"key": "claude-sonnet-5-5", "model": "claude-sonnet-5-5", "name": "Claude Sonnet 5.5 (cloud)", "max_ctx": 262144, "price": [3, 15]},
        {"key": "claude-haiku-5-5", "model": "claude-haiku-5-5", "name": "Claude Haiku 5.5 (cloud)", "max_ctx": 262144, "price": [1, 5]},
    ],
    "cloud_budget_usd": 40, "cloud_workers": 4, "cloud_tiers": ["q", "ag", "fx", "hx", "sx"],
}
for k, v in DEFAULTS.items():
    CFG.setdefault(k, v)

API = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/") + "/v1/messages"
KEY_FILE = os.path.join(HERE, "anthropic_key.txt")
CLOUD_LOG = os.path.join(B.DATA, "cloud.log")
LOCK = threading.Lock()
# python.org builds on macOS ship without CA certificates until "Install Certificates" is run: fall back to the system bundle
SSL = ssl.create_default_context()
if not SSL.cert_store_stats().get("x509_ca") and os.path.exists("/etc/ssl/cert.pem"):
    SSL.load_verify_locations("/etc/ssl/cert.pem")
SPEND = {"usd": 0.0, "in": 0, "out": 0, "cache_read": 0, "cache_write": 0}
STOP = threading.Event()


def log(msg):
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    with LOCK:
        print(line, flush=True)
        with open(CLOUD_LOG, "a") as f:
            f.write(line + "\n")


def api_key():
    k = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not k and os.path.exists(KEY_FILE):
        k = (open(KEY_FILE).read().strip().split() or [""])[0]
    return k


# ---------------------------------------------------------------- OpenAI-style messages <-> Anthropic Messages API

def _blocks(content):
    if isinstance(content, str):
        return [{"type": "text", "text": content}] if content.strip() else []
    out = []
    for p in content or []:
        if p.get("type") == "text" and (p.get("text") or "").strip():
            out.append({"type": "text", "text": p["text"]})
        elif p.get("type") == "image_url":
            url = (p.get("image_url") or {}).get("url", "")
            m = re.match(r"data:(image/[\w.+-]+);base64,(.*)", url, re.S)
            if m:
                out.append({"type": "image", "source": {"type": "base64", "media_type": m.group(1), "data": m.group(2)}})
    return out


def to_anthropic(messages, tools=None, cache=True):
    system, conv = [], []
    for m in messages:
        role = m.get("role")
        if role == "system":
            system += _blocks(m.get("content"))
            continue
        if role == "tool":
            blk = {"type": "tool_result", "tool_use_id": m.get("tool_call_id") or "", "content": str(m.get("content") or "")}
            role, blocks = "user", [blk]
        elif role == "assistant":
            blocks = _blocks(m.get("content"))
            for tc in m.get("tool_calls") or []:
                f = tc.get("function") or {}
                args = f.get("arguments")
                try:
                    args = json.loads(args) if isinstance(args, str) else (args or {})
                except Exception:
                    args = {"_raw": args}
                if not isinstance(args, dict):
                    args = {"_value": args}
                blocks.append({"type": "tool_use", "id": tc.get("id") or f"call_{len(conv)}", "name": f.get("name") or "", "input": args})
            if not blocks:
                blocks = [{"type": "text", "text": "(no reply)"}]
        else:
            role, blocks = "user", _blocks(m.get("content")) or [{"type": "text", "text": "(empty)"}]
        if conv and conv[-1]["role"] == role:  # the API wants alternating turns: merge (e.g. several tool results)
            conv[-1]["content"] += blocks
        else:
            conv.append({"role": role, "content": list(blocks)})
    if cache:  # prompt caching: the system prompt and the growing conversation prefix (same idea as LM Studio's cache)
        if system:
            system[-1] = dict(system[-1], cache_control={"type": "ephemeral"})
        if conv and conv[-1]["content"]:
            conv[-1]["content"][-1] = dict(conv[-1]["content"][-1], cache_control={"type": "ephemeral"})
    body = {"messages": conv}
    if system:
        body["system"] = system
    if tools:
        body["tools"] = [{"name": t["function"]["name"], "description": t["function"].get("description") or "",
                          "input_schema": t["function"].get("parameters") or {"type": "object", "properties": {}}} for t in tools]
    return body


FINISH = {"end_turn": "stop", "stop_sequence": "stop", "max_tokens": "length", "tool_use": "tool_calls"}


def call(cm, messages, max_tokens, temperature=None, tools=None, timeout=1800):
    """Returns the same shape as lsclient.chat_once plus 'answer': dict(message, usage, t_total, finish, error)."""
    if STOP.is_set():
        return {"error": "stopped: cloud budget reached"}
    body = to_anthropic(messages, tools)
    body.update({"model": cm["model"], "max_tokens": max_tokens})
    if temperature is not None and not cm.get("_no_temperature"):
        body["temperature"] = min(1.0, max(0.0, temperature))
    hdr = {"content-type": "application/json", "x-api-key": api_key(), "anthropic-version": "2023-06-01"}
    t0, wait = time.time(), 10
    for attempt in range(8):
        req = urllib.request.Request(API, data=json.dumps(body).encode(), headers=hdr, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=SSL if API.startswith('https') else None) as r:
                j = json.loads(r.read().decode())
            break
        except urllib.error.HTTPError as e:
            txt = e.read().decode("utf-8", "replace")[:600]
            if e.code == 400 and "temperature" in txt and "temperature" in body:  # some models fix the temperature
                body.pop("temperature"); cm["_no_temperature"] = True
                continue
            if e.code in (429, 500, 502, 503, 529) and attempt < 7:
                ra = e.headers.get("retry-after")
                time.sleep(float(ra) if ra and ra.replace(".", "").isdigit() else wait); wait = min(wait * 2, 120)
                continue
            return {"error": f"HTTP {e.code}: {txt}", "t_total": time.time() - t0}
        except Exception as e:  # noqa
            if attempt < 3:
                time.sleep(wait); continue
            return {"error": f"{type(e).__name__}: {e}"[:400], "t_total": time.time() - t0}
    dt = time.time() - t0
    u = j.get("usage") or {}
    ci, cr, cw, co = u.get("input_tokens") or 0, u.get("cache_read_input_tokens") or 0, u.get("cache_creation_input_tokens") or 0, u.get("output_tokens") or 0
    pin, pout = cm.get("price") or [3, 15]
    usd = (ci * pin + cr * pin * 0.1 + cw * pin * 1.25 + co * pout) / 1e6
    with LOCK:
        SPEND["usd"] += usd; SPEND["in"] += ci; SPEND["out"] += co; SPEND["cache_read"] += cr; SPEND["cache_write"] += cw
        if SPEND["usd"] >= CFG["cloud_budget_usd"]:
            STOP.set()
    text, thinking, calls = [], [], []
    for b in j.get("content") or []:
        if b.get("type") == "text":
            text.append(b.get("text") or "")
        elif b.get("type") == "thinking":
            thinking.append(b.get("thinking") or "")
        elif b.get("type") == "tool_use":
            calls.append({"id": b.get("id"), "type": "function",
                          "function": {"name": b.get("name"), "arguments": json.dumps(b.get("input") or {}, ensure_ascii=False)}})
    msg = {"role": "assistant", "content": "".join(text)}
    if calls:
        msg["tool_calls"] = calls
    usage = {"prompt_tokens": ci + cr + cw, "completion_tokens": co, "cache_read_tokens": cr, "cache_write_tokens": cw, "usd": round(usd, 5)}
    return {"message": msg, "answer": "".join(text).strip(), "reasoning": "".join(thinking), "usage": usage, "t_total": dt,
            "finish": FINISH.get(j.get("stop_reason"), j.get("stop_reason")), "prompt_tokens": usage["prompt_tokens"],
            "completion_tokens": co}


# ---------------------------------------------------------------- the tests (same graders as the local runs)

def plan(cm):
    tiers = set(ARGS.only or CFG["cloud_tiers"])
    p = []
    if "q" in tiers:
        p += [("q:" + t["id"], 0) for t in T.tasks()]
    if "ag" in tiers:
        p += [("ag:" + t["id"], r) for t in A.TASKS for r in range(CFG["agent_trials"])]
    if "fx" in tiers:
        p += [("fx:" + t["id"], r) for t in A.FIELD_TASKS for r in range(CFG.get("cloud_fx_trials") or CFG["agent_trials"])]
    if "hx" in tiers:
        p += [("hx:" + t["id"], r) for t in A.HARD_TASKS for r in range(CFG["agent_trials"])]
    if "sx" in tiers:
        p += [("sx:" + S.MAX_ID, r) for r in range(CFG["summary_max_trials"])]
        p += [("sx:" + t["id"], r) for t in S.TASKS for r in range(CFG["summary_trials"])]
    return p


def finish(cm, test, rep, data, ok=True):
    rec = {"model": cm["key"], "test": test, "rep": rep, "ok": ok, "final": ok, "cloud": True, **data}
    with LOCK:
        B.record(rec)
    return rec


def run_one(cm, test, rep):
    if test.startswith("q:"):
        t = next(x for x in T.tasks() if x["id"] == test[2:])
        content = t["prompt"]
        if t["kind"] == "vision":
            import base64
            img = base64.b64encode(open(os.path.join(HERE, "assets", "images", t["image"]), "rb").read()).decode()
            content = [{"type": "text", "text": t["prompt"]}, {"type": "image_url", "image_url": {"url": "data:image/png;base64," + img}}]
        msgs = [{"role": "user", "content": content}]
        if t["kind"] == "tool":
            res = call(cm, msgs, t["max_tokens"], 0.0, tools=T.TOOLS)
            if res.get("error"):
                return finish(cm, test, rep, {"cat": t["cat"], "score": 0.0, "error": res["error"][:300]}, ok=False)
            score, note = t["grader"](res["message"])
            return finish(cm, test, rep, {"cat": t["cat"], "score": round(score, 3), "note": note, "t_total": res["t_total"],
                                          "answer": res["answer"][:3000], "tool_calls": res["message"].get("tool_calls"), "usage": res["usage"]})
        res = call(cm, msgs, t["max_tokens"], t["temperature"])
        if res.get("error"):
            return finish(cm, test, rep, {"cat": t["cat"], "score": 0.0, "error": res["error"][:300]}, ok=False)
        try:
            score, note = t["grader"](res["answer"])
        except Exception as e:  # noqa
            score, note = 0.0, f"grader error {e}"
        return finish(cm, test, rep, {"cat": t["cat"], "score": round(score, 3), "note": note, "judged": bool(t.get("judge")),
                                      "answer": res["answer"], "t_total": res["t_total"], "finish": res["finish"],
                                      "prompt_tokens": res["prompt_tokens"], "completion_tokens": res["completion_tokens"], "usage": res["usage"]})

    if test.startswith(("ag:", "fx:", "hx:")):
        t = A.TASK_BY_ID[test[3:]]
        def chat(msgs, tools, max_tokens, temperature, seed, timeout):
            return call(cm, msgs, max_tokens, temperature, tools=tools, timeout=min(timeout, 900))
        r = A.run_trial(t, chat, temperature=CFG["agent_temperature"], seed=1000 * (rep + 1),
                        max_tokens=CFG["agent_max_tokens"], budget_s=CFG["agent_budget_s"])
        r["ctx"] = cm["max_ctx"]
        if STOP.is_set() and r.get("stop") == "error":
            return None  # budget hit mid-trial: leave it for the next run instead of recording a failure
        return finish(cm, test, rep, r)

    if test == "sx:" + S.MAX_ID:
        tried = []
        for cx in sorted({min(cm["max_ctx"], CFG["summary_max_ctx"]), 200000, 131072}, reverse=True):
            if cx > min(cm["max_ctx"], CFG["summary_max_ctx"]):
                continue
            t = S.max_task_for_ctx(cx, CFG["summary_max_tokens"])
            res = call(cm, S.messages(t), CFG["summary_max_tokens"], CFG["summary_temperature"], timeout=1800)
            err = res.get("error")
            if err and re.search(r"too long|context|exceed|maximum", err, re.I):
                tried.append({"ctx": cx, "docs": t["doc"]["docs"], "error": err[:200]}); continue
            if err:
                return finish(cm, test, rep, {"cat": "summary", "error": err[:300], "tried": tried}, ok=False)
            d = {"t_total": res["t_total"], "prompt_tokens": res["prompt_tokens"], "completion_tokens": res["completion_tokens"],
                 "finish": res["finish"], "usage": res["usage"]}
            d.update(S.check(t, res["answer"]))
            d.update({"cat": "summary", "doc": S.MAX_ID, "instr": S.MAX_ID, "lang": "es", "grader_v": S.version(t),
                      "docs_included": t["doc"]["docs"], "ctx": cx, "est_tokens": S.est_tokens(t),
                      "fill_pct": round(100 * (res["prompt_tokens"] or S.est_tokens(t)) / cx, 1), "tried": tried})
            return finish(cm, test, rep, d)
        return finish(cm, test, rep, {"cat": "summary", "error": "prompt too long at every size", "tried": tried}, ok=False)

    if test.startswith("sx:"):
        t = S.TASK_BY_ID[test[3:]]
        res = call(cm, S.messages(t), CFG["summary_max_tokens"], CFG["summary_temperature"])
        if res.get("error"):
            return finish(cm, test, rep, {"cat": "summary", "error": res["error"][:300]}, ok=False)
        d = {"t_total": res["t_total"], "prompt_tokens": res["prompt_tokens"], "completion_tokens": res["completion_tokens"],
             "finish": res["finish"], "usage": res["usage"]}
        d.update(S.check(t, res["answer"]))
        d.update({"cat": "summary", "doc": t["doc"]["id"], "instr": t["instr"]["id"], "lang": t["instr"].get("lang"),
                  "grader_v": S.version(t), "ctx": cm["max_ctx"]})
        return finish(cm, test, rep, d)


def main():
    global ARGS
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", choices=["q", "ag", "fx", "hx", "sx"])
    ap.add_argument("--model", help="run only this cloud key")
    ap.add_argument("--dry", action="store_true")
    ARGS = ap.parse_args()
    models = [cm for cm in CFG["cloud_models"] if not ARGS.model or cm["key"] == ARGS.model]
    done = B.done_set()
    work = [(cm, t, r) for cm in models for t, r in plan(cm) if (cm["key"], t, r) not in done]
    log(f"cloud calibration: {len(work)} tests left for {', '.join(cm['key'] for cm in models)}; budget ${CFG['cloud_budget_usd']}")
    if ARGS.dry or not work:
        for cm in models:
            n = sum(1 for w in work if w[0] is cm)
            log(f"  {cm['key']}: {n} tests left")
        return
    if not api_key():
        sys.exit("No Anthropic API key: set ANTHROPIC_API_KEY or put the key on the first line of " + KEY_FILE)
    for cm in models:
        if not any(r.get("type") == "meta" and r.get("model") == cm["key"] for r in B.load_results()):
            B.record({"type": "meta", "model": cm["key"], "test": "meta", "final": False, "family": "anthropic", "cloud": True,
                      "meta": {"key": cm["key"], "name": cm.get("name"), "format": "cloud", "type": "llm", "cloud": True,
                               "max_ctx": cm["max_ctx"], "api_model": cm["model"]}})
    # long jobs first so the pool stays busy; max-context summaries are the heaviest single calls
    order = {"sx": 0, "hx": 1, "fx": 2, "ag": 3, "q": 4}
    work.sort(key=lambda w: (order.get(w[1].split(":")[0], 9), w[2]))
    n_ok = 0
    with ThreadPoolExecutor(max_workers=CFG["cloud_workers"]) as ex:
        futs = {ex.submit(run_one, *w): w for w in work}
        for fu in as_completed(futs):
            cm, test, rep = futs[fu]
            try:
                rec = fu.result()
            except Exception as e:  # noqa
                log(f"  {cm['key']} {test}#{rep} crashed: {type(e).__name__}: {e}"); continue
            if rec is None:
                continue
            n_ok += bool(rec.get("ok"))
            log(f"  {cm['key']} {test}#{rep} score={rec.get('score')} {rec.get('stop') or rec.get('fmt_note') or ''} "
                f"{round(rec.get('t_total') or 0)}s | spent ${SPEND['usd']:.2f}" + (f" | ERROR {str(rec.get('error'))[:160]}" if rec.get("error") else ""))
            if STOP.is_set():
                log(f"budget of ${CFG['cloud_budget_usd']} reached, finishing the calls in flight and stopping")
                for x in futs:
                    x.cancel()
    log(f"done: {n_ok} tests recorded, ${SPEND['usd']:.2f} spent ({SPEND['in']} input, {SPEND['cache_read']} cache read, "
        f"{SPEND['cache_write']} cache write, {SPEND['out']} output tokens). The local judges and readers grade them on the bench's next pass.")


ARGS = None
if __name__ == "__main__":
    main()
