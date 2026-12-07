# Re-test: full SPEC.md vs root notes only (pre-registration addendum)

Committed before any re-test run. Why: in the first eval the full SPEC's +6 on T1 came from rubric criterion 5, which credited edits to SPEC.md itself (only condition A had a SPEC to edit). Hugo chose a fair re-test (Dec 6).

## Conditions (same code, tests and README as PR 13 head; only SPEC.md differs)

- **D**: AGENTS.md + README.md + full SPEC.md (8.6 KB, as shipped in PR 13)
- **E**: AGENTS.md + README.md, no SPEC.md

Task T1 only (new summary document `d13_asamblea`, prompt unchanged in eval/tasks.json). 5 fresh Sonnet 5.5 replicates per condition, random paths, one neutral commit each, run concurrently.

## Grading

- Probes: eval/probes.py T1, unchanged.
- Judge: Claude Opus 5.5, fresh agent, blinded. It sees only the new files (`d13_asamblea.md`, `d13_asamblea.json`) and the `summaries.py` diff. Edits to README.md and SPEC.md are stripped from the bundle, so updating or not updating docs earns nothing either way. Rubric eval/JUDGE.md T1 criteria 1 to 4 as written; criterion 5 becomes: "The key's metadata, instructions and reference summaries are careful and consistent with the document."
- Score = 70 x probe pass rate + 3 x judge (0 to 10), as before.
- File opens logged with inotify; SPEC.md counted as read when opened outside a test run or search sweep (fewer than 20 files opened within 1 s), or when edited.

## Rule

Keep the full SPEC.md only if median(D) minus median(E) is at least 5. Otherwise delete SPEC.md (its design-intent table goes with it; the checks stay). Ties go to less text.
