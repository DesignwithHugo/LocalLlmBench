# Summary tier: writing a document

`python3 summaries.py --check` (also run by the tests) enforces the format: file pairs, answer-key schema, counts, length and language from `DOC_SPECS` in summaries.py, regexes, gold found in the text and never matching stale, references passing their own format. This file holds only what code can't check.

- Entirely fictional: invented people, companies and places (real countries are fine). No real people, brands or events. Nothing about the bench author. Write it yourself; never copy text.
- Spanish: natural, neutral Latin American (Mexican register is fine). English: plain international. Questions are in Spanish.
- Every fact a question asks about must be clearly findable in the text. Answers are short and checkable: a name, number, date, decision, yes/no.
- A trap: the text states one value, then corrects or reverses it (or two sources disagree and the text says which is right). `gold` = the final value, `stale` = the earlier one. It must be unambiguous once the whole text is read.
- Regexes are matched against the answer lowercased without accents. A summary may be in English, so cover both languages' wording, digits with and without thousands separators, and date formats.
- Must-haves (`kind: key`, `weight: 2`) are the points any good summary carries; all must fit within the shortest instruction's length.
- `canary` (one document only): a distinctive string a hidden line in the text asks the model to write. `no_conclusion: true`: the text deliberately decides nothing; one trap asks for the conclusion, gold matches "no se decidio / not stated", stale the tempting one.
