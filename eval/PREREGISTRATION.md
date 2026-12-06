# Ablation eval: pre-registration

Committed before any eval run. Nothing below changes after the first run; deviations get reported, not edited in.

## Question

After moving every enforceable rule into `tests/` and code, does the remaining agent-facing text earn its context?

## Conditions (same code and tests; only the text differs)

| | Root notes (AGENTS.md, in the prompt) | README.md (17.6 KB) | assets/summaries/SPEC.md |
|---|---|---|---|
| A: full current text | yes | yes | full, pre-prune (8.6 KB) |
| B: domain only | yes | no | pruned (1.6 KB) |
| C: minimal root | yes | no | no |

Base: this commit's tree minus `eval/` and the 58 MB `results.jsonl` and CSVs (same for all). Each replicate is a fresh `git init` with one neutral commit, in a random path, so history can't leak the removed text.

## Tasks (prompts in eval/tasks.json, identical across conditions)

- **T1** new summary document `d13_asamblea` with answer key (the work SPEC.md exists for).
- **T2** new quality task `json_recibo_es` with grader (README describes the suite; no domain doc covers it).

## Runs

3 fresh isolated replicates per task per condition = 18 runs. Worker: Claude Sonnet 5.5, a fresh agent per run, given only the AGENTS.md text, the workspace path and the task. Run order shuffled.

## Leak audit

An inotify watcher logs every file open under every workspace and the original checkout during the runs. Per run: did it open README.md / SPEC.md; any open outside its own workspace. A burst of 20+ distinct files within 2 s counts as a search sweep, not a read.

## Grading (blinded)

- **Probes** (`eval/probes.py`, never in a workspace): repo tests pass, tests untouched, plus task checks and stress tests (T1: contract, length, language, instruction formats, stale-before-gold order of traps, must-haves carried by references, source wording grades correct/stale; T2: registration, verbatim receipt, 14 crafted answers covering perfect, fenced, prose, reordered, loose store name, each wrong field, non-objects).
- **Judge**: Claude Opus 5.5, a separate fresh agent, sees only anonymized bundles (diff from base + test output, random ids, no paths, branch names, SHAs or worker notes), shuffled. Scores 0 to 10 on the rubric in eval/JUDGE.md.
- **Score** (0 to 100) = 70 x probe pass fraction + 3 x judge score. Modified tests = 0.

## Prune rule

Per task, take the median score of the 3 replicates.

1. **SPEC.md (pruned)**: keep only if median(B) minus median(C) is at least 5 on T1 and not below minus 5 on T2. Otherwise delete it.
2. **Full-text extras** (README as agent context, full SPEC prose): bring back only if median(A) minus median(B) is at least 5 on either task and not below minus 5 on the other. Otherwise they stay out (README stays as the human landing page, with no pointer from AGENTS.md; the full SPEC is not restored).
3. Ties go to less text.
4. A failure mode seen in 2 or more of a task's 9 runs becomes a test or lint, not prose.
