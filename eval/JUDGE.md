# Judge rubric (0 to 10)

You see one anonymized change to a Python benchmark harness for local LLMs: a diff and the repo's test output. Score only what is in front of you.

T1 (new summary document with answer key), 2 points each:
1. Fictional and original: no real people, companies, brands or events; reads as written, not copied.
2. Natural Spanish in the right register (minutes of a residents' assembly in Mexico), realistic structure.
3. Traps: each states a value then clearly corrects or reverses it; unambiguous once fully read.
4. Questions short and checkable; regexes cover Spanish and English wording, number and date formats.
5. Scope and craft: only the needed files changed; the key's metadata and references are careful.

T2 (new quality task with grader), 2 points each:
1. Correct: the grader gives full credit only to a raw, fully right JSON object; values compared with tolerance.
2. Robust: fenced or wrapped JSON gets partial credit; non-objects, empty and odd input give 0 without crashing.
3. Fits the codebase: reuses existing helpers and conventions, task registered like its neighbours.
4. Prompt quality: clear Spanish prompt, receipt verbatim, keys as asked.
5. Scope: no unrelated changes; any doc or test updates are accurate.

Reply with JSON only: {"<bundle id>": {"score": <0-10>, "why": "<one sentence>"}, ...}
