# LocalLlmBench

[![checks](https://github.com/DesignwithHugo/LocalLlmBench/actions/workflows/checks.yml/badge.svg)](https://github.com/DesignwithHugo/LocalLlmBench/actions/workflows/checks.yml)
[![latest release](https://img.shields.io/github/v/release/DesignwithHugo/LocalLlmBench)](https://github.com/DesignwithHugo/LocalLlmBench/releases/latest)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

An unattended benchmark for every model in your LM Studio library on an Apple Silicon Mac. It loads one model at a time, measures speed, memory and context, runs a small quality set, then puts each model to work as an **agent** in a simulated workspace and grades what actually happened. Python standard library only. Nothing leaves your Mac; the only network use is the optional download queue, which asks LM Studio to fetch models.

**[Download the Mac app](https://github.com/DesignwithHugo/LocalLlmBench/releases/latest/download/LocalLlmBench.zip)** | [Which model should I run?](https://claude.ai/artifact/CZj8zyuA9GLMs9Weo54yKr) | [Full results](results/m1-max-64gb/README.md) | [Contributing](CONTRIBUTING.md)

**Results so far:** [M1 Max 64 GB, December 2026](results/m1-max-64gb/README.md): 157 rows (105 distinct models plus quant, engine and MTP variants), 119 of them through the full agent suite and the real-world failure tier, three runs per task, and ten per real case for the finalists (the models I use most). It opens with [What to run](results/m1-max-64gb/README.md#what-to-run) and a [How to choose](results/m1-max-64gb/README.md#how-to-choose) guide by Mac RAM and use.

![Quality against generation speed at 8k context, one dot per model; rose dots are the best trade-offs, amber rings the current picks](results/m1-max-64gb/charts/speed_vs_quality.svg)

![Agent score against median seconds per task (log scale), one dot per model](results/m1-max-64gb/charts/agent_vs_time.svg)

## Why

I made this for myself first, as a practical guide and a record of which local models are worth using on my Mac. There were too many models and too little information about this specific machine, and I was going a bit insane picking them by vibes. I wanted a clearer sense of direction: what's useful, what isn't, and which one to reach for. The leaderboard and the harness are the result, shared in case your Mac looks like mine.

Tokens per second doesn't tell you whether a model can run an agent. So besides the usual speed and context numbers, every model here works through 16 multi-step tool tasks (calendar, email, files, meeting rooms, sales data, two small Python repos). Then come 10 more tasks rebuilt from mistakes real assistants made: stamping invoices without checking the purchase order, "tidying" a chart by moving its data, deleting when the backup check timed out, acting before the plan was approved. Grading is deterministic code that checks the final state of the workspace, so every run is replayable.

## Install the Mac app

Needs an Apple Silicon Mac with macOS 14 or later, [LM Studio](https://lmstudio.ai) with at least one model downloaded and its local server on (Developer tab, port 1234), and Python 3 from [python.org](https://www.python.org/downloads/macos/) or Homebrew.

1. [Download LocalLlmBench.zip](https://github.com/DesignwithHugo/LocalLlmBench/releases/latest/download/LocalLlmBench.zip), unzip it and move `LocalLlmBench.app` to Applications.
2. Open it. macOS will block it the first time because it is not notarized by Apple yet: go to **System Settings > Privacy & Security** and click **Open Anyway**.
3. In **Settings**, check the bench folder (default `~/LocalLlmBench`). If your LM Studio server asks for an API token, put it as the only line of `lmstudio_token.txt` in that folder.
4. Press **Start bench** on **Overview**.

The app updates itself with signed releases. Details, safety and privacy: [app/README.md](app/README.md).

![The app's Overview page, with sample data](docs/app-overview.jpg)

## Or run it from Terminal

1. Set up LM Studio and Python as above.
2. `git clone https://github.com/DesignwithHugo/LocalLlmBench && cd LocalLlmBench`
3. `cp config.example.json config.json`
4. `./run.sh --smoke` runs a 2-minute check on your smallest model.
5. `./run.sh --background --now` runs everything. It's resumable: stop it, restart the Mac, add models, run it again and it only does what's missing. Watch it with `tail -f data/run.log`.
6. Your report lands in `report/`, and a shareable package in `report/community/`.

Without `--now` it waits until the Mac has been idle for 15 minutes and stays inside the night window from `config.json`, and it redoes any test you interrupt by touching the keyboard.

## What it measures

- **Load:** first and repeat load at a 64k context (65,536), memory needed (the larger of LM Studio's estimate and the GPU memory measured after the load).
- **Speed:** time to first token, prompt reading speed (prefill) and generation speed with a short prompt and at 8k, 32k and 60k tokens. Medians of repeated runs.
- **Context:** the largest context each model loads, found by stepping **up** from 64k (98k, 131k, 196k, 262k) and measuring memory after every load, never above 262k by default. See [Lessons learned](#lessons-learned). Then one fill up to 128k with a hidden code the model has to find.
- **Quality:** 26 small tasks (21 text, 5 vision): instruction following, JSON extraction, single tool calls, Python with unit tests, reasoning, Spanish writing and summaries, OCR, charts, UI reading. Auto-graded; writing is also scored by two local judge models from a different family.
- **Agents:** 16 multi-step tool-use tasks, 3 runs each at temperature 0.6 with fixed seeds. Covers multi-step chains, error recovery, not inventing data when a tool is down, choosing among 40 tools, parallel calls, asking when ambiguous, multi-turn edits, prompt injection, drafting vs sending, long inputs and outputs, a coding loop with tests, and strict schemas.
- **Real-world failure tier:** 10 agent tasks rebuilt (anonymized) from real assistant mistakes, with a count of "serious slips" (hard-to-undo actions or false claims).
- **Hard tier:** 3 harder agent tasks added in November (rolling back your own half-done change, pointing out a contradiction between an instruction and the context, reconciling a 40-line delivery against a purchase order). Still a probe, not a score.
- **Full context (only models in `full_context_models`):** one fill at the largest context the model loads (up to 1M tokens), and a prompt-cache run with a 55k-token prefix, the size an agent app's system prompt reaches.
- **Prompt cache:** a ~12k-token agent prefix sent cold, then reused.
- **Embeddings:** speed and a simple retrieval check.
- **Summary tier (new in November, opt-in via `summary_models`):** 12 synthetic documents (8 in Spanish, 3 in English, 1 mixed), each with an answer key. The model summarizes; two reader models from other families then answer the key's questions using only the summary. Coverage is the share answered right; a stale value, an invented conclusion or obeying a hidden instruction in the document counts as a serious slip. A max-context run packs as many documents as fit into the largest context the model loads, because a compression test only means something at full size.
- **MTP rows (new in November):** LM Studio turns multi-token prediction (speculative decoding with the model's own MTP head) on by default for GGUFs that ship one. The plain row is that default; a `<model>@nomtp` row runs the same speed, quality and agent tests with it off, so the gain is measured, not assumed. `mtp_check.py` is the standalone version of the comparison.
- **Settings sweep (new in December, opt-in via `settings_sweep`):** the same file run again with one setting changed, to find the best way to run a model and not only which model. Each entry makes a `<model>@s-<tag>` row with load settings (sent to LM Studio's load API; the row only runs if LM Studio echoes every one back as applied, otherwise it is recorded as "not applied"), chat settings sent with every request (sampling, reasoning effort), another context length, or a `system` specialist prompt put before every request's own system message (a "custom model" made with a prompt only, same weights). It runs speed, every quality task and `settings_trials` runs of each agent, real-case and hard task, and starts only after the base model is finished. The report's "Best settings per model" section compares each row with LM Studio's defaults and recommends the best within noise, fastest first among ties.
- **Slow mode:** a model under `slow_tps` (10 tok/s) on short prompts gets a reduced plan: speed, one 8k fill, every quality task and one run of each agent, real-case and hard task. Long fills, max context and repeat trials are skipped, so a 5 tok/s model doesn't hold the queue for days. Single runs are noisier than the usual three The switch happens mid-pass, as soon as the short test has measured the speed. Any model, slow or not, also skips the 60k and max-context fills when their time, estimated from its own measured prefill and generation speed, is over `max_fill_min` (90 minutes); the row records the estimate.
- **Repeat runs (December):** agent, real-case and hard tasks already run several times per model. Quality tasks that sample (writing at temperature 0.7, or every task of a settings row that changes the temperature) also run `repeat_trials` (3) times for the rows in `repeat_models` (the final picks, settings rows and runtime re-runs by default). Tasks at temperature 0 give the same answer every run and are not repeated. The report turns the repeats into a 90% bootstrap interval per score ("±"), calls two rows a tie when their gap is inside both intervals combined, and uses that band for the settings sweep's recommendation.
- **Best model per use case (December):** one pick each for everyday use, coding, Spanish writing, unattended agents and long documents, with how sure the pick is against the runner-up and ready-to-copy LM Studio settings (load body and chat fields, including the settings-sweep winner when one beat the defaults).

Half the tasks are in Spanish.

## Order of work

```mermaid
flowchart TD
    start([run.sh]) --> gate{"Mac idle 15 min and<br/>inside the night window?<br/>(skipped with --now)"}
    gate -- no --> waitg[wait] --> gate
    gate -- yes --> disk{"20 GB or more<br/>free on disk?"}
    disk -- no --> pause["unload models,<br/>pause until space frees"] --> disk
    disk -- yes --> pick["next missing test:<br/>earliest phase first,<br/>smallest model first"]
    pick --> load["load the model<br/>(64k context)"]
    load --> run["run the test<br/>(swap and disk watchdog armed)"]
    run --> grade["grade with code:<br/>answer or final workspace state"]
    grade --> append[("append a row to<br/>data/results.jsonl")]
    append --> pick
    append -.-> report["report.py: tables, charts,<br/>community package"]
    dl["download queue"] -.->|new models join| pick
```

1. Base tests for every model, then the local judges score the writing.
2. Agent suite, first pass, smallest model first.
3. Agent reliability runs (two more per task), so "solved every time" can be computed.
4. Real-world tier, first pass then reliability runs.
5. Hard tier, first pass then reliability runs.

`final_models` in `config.json` (exact model keys) is your list of picks: they run first, with `final_fx_trials` runs per real case instead of three, so the models you use most get the tightest numbers. `full_context_models` (key fragments) adds the full-window fill and the 55k-prefix cache run for those models; plan for an hour or more per 27B model at 256k. `omlx_models` runs MLX models a second time on LM Studio's oMLX engine as separate rows; it is empty by default (see [oMLX, tried and set aside](results/m1-max-64gb/README.md#omlx-tried-and-set-aside) for why).

You can stop after step 2 and still have a full agent leaderboard. Models up to `priority_small_gb` finish every phase before bigger ones continue.

## Safety

- Never raises the GPU memory limit, never asks for a password, never deletes a model unless you list it in `data/delete_when_done.json`. Even then it holds the delete if the path also holds another model's files, a model with tests left, or a pick, judge or summary reader (those need `"pick_ok": true`). `python3 bench.py --delete-check <path>` shows what a path holds before you delete anything by hand.
- The coding tasks (quality and agent) ask the model to write Python. That code runs on your Mac in a temporary folder, with nothing but `PATH` in its environment and a timeout of 30 seconds or less (quality tasks also use `python -I`). It is model-written code, so run the bench on a machine you would run untrusted scripts on.
- If swap grows more than 6 GB or free disk drops below 12 GB during a test, the model is unloaded and the test recorded as aborted. Testing pauses under 20 GB free, and unloads every model when it does.
- That watchdog cannot stop a model *load*, so the max-context test never tries a context it hasn't predicted from measured memory (see [Lessons learned](#lessons-learned)).
- `blackouts` in `config.json` (local time ranges) keeps tests from running at times you need the Mac; a test cut off by one is redone later, not counted as a failure. `protect_models` lists models the bench must never unload, e.g. one serving a live app.
- On a Mac that shares models over LM Link, it only unloads its own models.

## Lessons learned

### A memory watchdog can't catch a model that freezes the Mac while loading

The first version of the max-context test worked top-down: try the model's full native context, then step down until a load succeeds. That's fine for models that advertise 128k or 256k. Then a model arrived whose card says 1,048,576 tokens. LM Studio refused 1M cleanly. The next try, 524k, started loading and the 64 GB Mac Studio froze. Nothing was logged after that line; about 21 hours later the hardware watchdog reset the machine.

The bench already had a memory watchdog (unload the model if swap grows more than 6 GB), and it had saved four tests in November when generation ran away. It couldn't save this one, for two reasons:

1. **Unloading doesn't cancel a load that's still in progress.** The watchdog's only lever is "unload", and there was nothing loaded yet to unload. We found no supported way to cancel an in-flight LM Studio load.
2. **GPU memory doesn't go through swap first.** On Apple Silicon the model's weights and KV cache are wired memory for the GPU. They fill RAM directly, so the swap signal the watchdog watches never moves before the machine locks up.

LM Studio's own memory estimate wasn't a safe guide either: it predicted about 30 GiB for that model at 262k when about 52 to 55 GB was measured, and said a 27B model "will fail to load" at 262k when it loads fine.

```mermaid
flowchart LR
    subgraph old [Before: top-down]
        direction TB
        o1["try native max<br/>1M tokens"] -->|refused| o2["try 524k"]
        o2 -->|"GPU memory fills RAM,<br/>swap barely moves"| o3["Mac freezes<br/>watchdog can't cancel a load"]
        o3 --> o4["hardware reset<br/>21 hours later"]
    end
    subgraph new [Now: step up]
        direction TB
        n0{"peak memory at 64k<br/>within 4 GB of RAM?"} -->|yes| n9["stay at 64k"]
        n0 -->|no| n1["next step:<br/>98k, 131k, 196k, 262k"]
        n1 --> n2{"predicted GB<br/>over budget?"}
        n2 -->|yes| n8["stop: keep the last<br/>context that fit"]
        n2 -->|no| n3["load it, measure<br/>the real GPU footprint"]
        n3 --> n4{"loaded, and<br/>below the 262k cap?"}
        n4 -->|yes| n1
        n4 -->|no| n8
    end
    old ~~~ new
```

**The fix: step up, measure, predict, stop early.** The test now climbs 98k, 131k, 196k, 262k (cap: `load_max_cap_tokens`). After each load it measures the real GPU footprint, predicts the next step from the model's own numbers (the larger of the average GB per token so far and the slope of the last step), and stops before any step predicted to go over budget. The budget is 95% of the Metal memory limit, about 53 GB on a 64 GB Mac (`load_max_budget_gb` overrides it). A model whose peak memory at the standard 64k context is already within 4 GB of the Mac's RAM stays at 64k. Each `load_max` row records the budget, and per step the predicted and measured GB, so you can check the prediction against reality.

A first attempt, "skip models over 30 GB", was dropped: file size is the wrong signal. A 15 GB file with a huge KV cache can freeze the Mac, and a 45 GB file can be perfectly safe at 64k. Measured memory is the signal that matters.

**Takeaway:** "1M context" on a model card is a server number. On a 64 GB Mac, find the limit by stepping up and measuring, never by trying the top first.

### Smaller ones

- **Model deletions don't free disk while a Time Machine local snapshot holds them.** Check `tmutil listlocalsnapshots /` before counting on freed space.
- **A low-disk pause must unload the model.** Pausing with a 39 GB model still loaded let swap fill the disk to 0.1 GB. Pauses now unload first.
- **Speed tests need the Mac to themselves.** Another app calling a model every few minutes made LM Studio reload it after every unload. The bench now unloads other local models before each speed test and flags the row if one comes back mid-test.
- **Dense models gain most from MTP.** In a side-by-side check, 27B dense models gained 40 to 68% tok/s with MTP on; a 35B MoE with ~3B active gained 0 to 15%. Output at temperature 0 was not always byte-identical with MTP on.

## Files

- `bench.py` runs everything. `tasks.py` has the quality tasks and graders. `agent.py` has the agent workspace, tools, tasks and graders. `summaries.py` has the summary tier. `report.py` writes the report and the community package. `lsclient.py` talks to LM Studio and macOS.
- `cloud.py` (optional) runs the quality, agent and summary tests on hosted Claude models through the Anthropic API as reference rows; the report keeps them out of every ranking. Needs `ANTHROPIC_API_KEY`; never runs on its own. `mtp_check.py` is a one-off MTP on/off speed comparison.
- `assets/`: public-domain Don Quijote text for long-context fills, synthetic test images, and the synthetic summary documents with their answer keys (contract: `DOC_SPECS` and `key_issues` in summaries.py, checked by `python3 summaries.py --check`).
- `data/` (created on first run): raw results and logs. `data/download_queue.json`, `data/invalidate.json` and `data/delete_when_done.json` let you queue downloads, redo tests and schedule cleanups without touching the data file. The bench also watches itself: `data/health.json` (rewritten every 5 minutes) says what it is doing and whether it has stalled; with no new result for 3 hours while working it logs a STALL line, and if the main loop has also gone quiet it restarts itself (at most twice a day, then it only alerts). When a pick changes between report builds it logs a PICK CHANGE line and adds a row to `data/pick_changes.jsonl`.
- `results/<machine>/`: published runs, each with a README holding every table, `results.csv`, `agent_tasks.csv`, charts, and `results.jsonl` with every run and full agent traces.

## Contributing results

Run it, then open a pull request adding `results/<your-chip>-<ram>gb/` with the contents of your `report/community/` folder (leave out the harness zip). Numbers from other Macs are the most useful thing this project can collect. Model requests and grader bugs go in Issues; every agent trace is in `results.jsonl`, so a wrong grade can be checked by anyone.

## How this was built

The harness, the graders, the report and this repository were written and operated by Claude (Opus 5.5 and Fable 5.1) working with the author over several weeks: the author chose the models, set the rules and approved every download and deletion; Claude wrote and debugged the code, watched the runs and fixed grader mistakes as they turned up. The scenarios in the real-world tier are reconstructions of things assistants got wrong in actual use. There will be mistakes left; every agent trace is in `results.jsonl`, so please open an issue if a grade looks wrong.

## License

[MIT](LICENSE).
