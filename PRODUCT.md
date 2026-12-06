# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Primary: the maintainer.** Skims bench progress and decides which local model to reach for on their Mac, by use case. Reads on desktop and phone.
- **Secondary: other Apple Silicon Mac owners.** Arrive from Reddit and GitHub, read the published results to pick a model for their RAM and use, and sometimes run the harness themselves.

No other audiences.

## Product Purpose

LocalLlmBench is an unattended benchmark for every model in an LM Studio library on an Apple Silicon Mac. It measures load, speed, memory and context, runs a quality set, then puts each model to work as an agent in a simulated workspace and grades what actually happened. It exists because picking local models by vibes did not work. Success means a reader can answer "which model should I run, and how should I run it" for their machine and job, and trust the answer.

## Positioning

Agents are graded deterministically on the final state of the workspace, not on tokens per second or self-reported scores. Tasks include real-world failure cases rebuilt from mistakes real assistants made, with a count of serious slips, and picks are checked against repeat runs and noise bands. All results come from one specific machine (M1 Max, 64 GB), so they are concrete rather than averaged. Half the tasks are in Spanish.

## Operating Context

- The bench runs unattended on a Mac Studio through LM Studio's local server; it is resumable and logs to `data/run.log`.
- `report.py` writes the public results (`results/m1-max-64gb/README.md`, CSV, JSONL, charts) published to GitHub.
- A private "Bench status" dashboard artifact shows live progress and the leaderboard: overview and leaderboard first, bench progress below.
- Settings sweeps (`@s-` rows) find the best way to run each model (quant, context, KV cache, MTP, engine), not only which model.

## Capabilities and Constraints

- Python standard library only; nothing leaves the Mac except the optional download queue.
- Surfaces today: the private dashboard and the GitHub results page. A **shareable public leaderboard page is planned for later**; its form is undecided.
- Every surface must be responsive and read well on a phone.
- Terminology: row (a model or a variant of one), pick (recommended model per use case), serious slip, real-world failure tier, hard tier, summary tier, settings sweep, noise band.

## Brand Commitments

- Copy is short and plain. Never use em dashes, middots or guillemets.
- Times shown in the bench machine's local time (UTC-6).
- Voice: first person, practical, honest about limits ("still a probe, not a score").
- MIT licensed, public repo.

## Evidence on Hand

- Published results: `results/m1-max-64gb/` (README, `results.csv`, `results.jsonl`, `agent_tasks.csv`, `charts/`).
- Task assets: `assets/` (Spanish passages, images, summary documents with answer keys).
- No testimonials, users, stars or press to cite. Do not invent any.

## Product Principles

1. Measured, not claimed: every number traces to a replayable run.
2. Answer the reader's question first: which model, for what, on how much RAM.
3. Show uncertainty honestly: noise bands and probes are labeled as such.
4. One machine, stated plainly: never generalize beyond the hardware tested.
5. Private by default: scenario data is fictional, nothing personal is published.

## Accessibility & Inclusion

Responsive across desktop and phone. Half the content touches Spanish; keep language attributes correct where Spanish text appears.
