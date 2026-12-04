"""One-off check (2026-11-24): does MTP speculative decoding speed up models in LM Studio on this Mac?

For each model that ships an MTP head, load it twice at 16K context (MTP off, then MTP on), run the same
prompts at temperature 0, and record speed plus what LM Studio says it actually applied.
Writes data/mtp_check.json and data/mtp_check.log. Run it only while the bench is stopped.
"""
import json, os, subprocess, time
import lsclient as L

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data", "mtp_check.json")
LOG = os.path.join(HERE, "data", "mtp_check.log")
MODELS = ["qwopus3.8-27b-flash-v2", "ornith-ai/ornith-1.5-35b-a3b", "unsloth/qwen3.8-27b"]
PROMPTS = [
    "Write a Python function that parses an ISO 8601 date string and returns the weekday name. Include a docstring and three doctest examples.",
    "Escribe un correo breve y cordial para avisar a un cliente que su entrega se retrasa dos días. Firma como Estudio Alba.",
    "List the planets of the solar system in order from the Sun, one per line, with one short fact about each.",
]


def log(msg):
    line = time.strftime("[%Y-%m-%d %H:%M:%S] ") + msg
    print(line, flush=True)
    open(LOG, "a").write(line + "\n")


def load(key, mtp):
    L.unload_all(); time.sleep(5)
    body = {"model": key, "context_length": 16384, "flash_attention": True, "echo_load_config": True,
            "speculative_draft_mtp": mtp}
    t0 = time.time()
    st, j = L.http("POST", "/api/v1/models/load", body, timeout=1800)
    cfg = (j or {}).get("load_config") if isinstance(j, dict) else None
    applied = {k: v for k, v in (cfg or {}).items() if "specul" in k}
    ident = (j or {}).get("instance_id") if isinstance(j, dict) else None
    return st, ident or key, applied, round(time.time() - t0, 1), (j if st != 200 else None)


def main():
    res = {"when": time.strftime("%Y-%m-%dT%H:%M:%S"), "runs": []}
    rc, helptxt = L.lms("load", "--help", timeout=60)
    res["lms_load_help"] = helptxt[-3000:]
    for key in MODELS:
        for mtp in (False, True):
            st, ident, applied, load_s, err = load(key, mtp)
            log(f"{key} mtp={mtp}: load HTTP {st} in {load_s}s, applied {applied} {'' if st == 200 else str(err)[:300]}")
            run = {"model": key, "mtp_requested": mtp, "load_http": st, "applied": applied, "load_s": load_s,
                   "error": None if st == 200 else str(err)[:600], "prompts": []}
            if st == 200:
                L.chat_stream(ident, [{"role": "user", "content": "Say OK."}], max_tokens=16)  # warmup
                for p in PROMPTS:
                    for rep in range(2):
                        r = L.chat_stream(ident, [{"role": "user", "content": p}], max_tokens=320, temperature=0.0)
                        stats, serr = L.chat_v0_stats(ident, [{"role": "user", "content": p}], max_tokens=320)
                        run["prompts"].append({"prompt": p[:40], "rep": rep, "decode_tps": r.get("decode_tps"),
                                               "completion_tokens": r.get("completion_tokens"), "finish": r.get("finish"),
                                               "v0_stats": stats, "v0_error": serr})
                        log(f"  {p[:30]}... rep {rep}: {round(r.get('decode_tps') or 0, 1)} tok/s, v0 {stats}")
            res["runs"].append(run)
            json.dump(res, open(OUT, "w"), indent=1, ensure_ascii=False)
    L.unload_all()
    log("done")


if __name__ == "__main__":
    main()
