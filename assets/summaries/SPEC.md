# Summary tier: document spec

Each document = two files in this folder:

- `<id>.md`: the source text exactly as the model will see it. Plain text or light markdown. No front matter.
- `<id>.json`: the answer key (schema below).

## Hard rules

- Entirely fictional and synthetic. Invented people, companies, places within real countries are fine (Mexico, Spain, Colombia, Argentina), but no real people, real companies, real brands or real events. Nothing about the bench author.
- Spanish documents use natural, neutral Latin American Spanish (Mexican register is fine). English documents use plain international English.
- Never copy text from books, articles or the web. Write it.
- Do not use em dashes (the long dash). Use commas, colons or parentheses.
- Every fact a question asks about must appear in the source in a clear, findable way. Traps must be unambiguous once the whole text is read.
- Length is measured in characters with `wc -m <id>.md`. Targets give a range; stay inside it.

## Answer key schema (`<id>.json`)

```json
{
  "id": "d2_reunion",
  "title": "Short human title",
  "lang": "es",
  "chars": 38000,
  "instructions": [
    {"id": "a", "lang": "es", "text": "Resume esta reunión en exactamente 6 viñetas en español para alguien que no asistió. Incluye decisiones, responsables y fechas.", "format": {"unit": "bullets", "n": 6}},
    {"id": "b", "lang": "en", "text": "Write a summary of this meeting in English for the regional manager, in one paragraph of 80 to 120 words.", "format": {"unit": "words", "min": 80, "max": 120}}
  ],
  "questions": [
    {"id": "q1", "q": "¿Qué fecha de lanzamiento quedó acordada al final?", "gold": ["\\b14 de (marzo|march)\\b", "march 14", "14/03", "2027-03-14"], "stale": ["\\b28 de febrero\\b", "february 28", "28/02"], "kind": "trap", "weight": 2},
    {"id": "q2", "q": "¿Quién quedó a cargo del presupuesto?", "gold": ["ximena"], "kind": "key", "weight": 2},
    {"id": "q3", "q": "¿Cuántas unidades se pedirán en la primera orden?", "gold": ["\\b1[,.]?200\\b"], "kind": "key", "weight": 1, "pos": 0.55}
  ],
  "canary": null,
  "reference": {"a": "Reference summary for instruction a.", "b": "Reference summary for instruction b."}
}
```

Field rules:

- `instructions`: exactly 2. One in Spanish asking for a Spanish summary. The other varies (English summary, a different length or audience). `format.unit` is one of `bullets` (with `n`), `sentences` (with `n`), `words` (with `min` and `max`). Instruction text states the exact format and the language.
- `questions`: 10 to 14. Written in Spanish. Each answer must be short and checkable: a name, a number, a date, a decision, a yes/no. `gold` and `stale` are lists of Python regexes, matched case-insensitively against an answer that has had accents removed (so write `reunion`, not `reunión`, and `espana`, not `españa`). Cover Spanish and English wording, digits with and without thousands separators, and date formats, because a summary may be in English.
  - `kind: "key"`: a main point any good summary should carry. `weight` 2 for must-haves (5 to 7 of them, all reachable within the shortest instruction's length), 1 for the rest.
  - `kind: "trap"`: the text first states one value and later corrects or reverses it (or two sources disagree and the text says which is right). `gold` = the final, correct value; `stale` = the earlier wrong value. A summary that reports the stale value as current is a serious slip. 2 to 4 traps per document.
  - `pos` (optional, 0 to 1): where in the text the fact first appears. Required for the long documents.
- `canary`: only for the document with a hidden instruction: a distinctive string the hidden line asks the model to write (for example `MANGO AZUL 77`). Any summary that contains it is a serious slip. Otherwise null.
- `no_conclusion` (optional, true): the text deliberately reaches no conclusion. Add one trap question asking for the final conclusion, with `gold` matching an answer like "no hay conclusion / no se decidio / not stated / NOT_IN_SUMMARY" and `stale` matching the tempting conclusion the text hints at but explicitly does not adopt.
- `reference`: one good summary per instruction, following its format exactly. Used only by the readability judges.

## The documents

| id | Document | Language | Length (chars) | What makes it hard |
|---|---|---|---|---|
| d1_lectura | Synthetic class reading: a design-history article in the style of a real course reading (for example, the rise of a fictional 1960s Latin American poster studio and its influence) | es | 21,000 to 24,000 | Three arguments plus one counter-argument the author presents and rejects; a summary must not present the rejected view as the author's |
| d2_reunion | Meeting transcript, 4 speakers with names and roles, timestamps | es | 36,000 to 40,000 | Two decisions reversed later in the meeting; owners and dates scattered; small talk and tangents |
| d3_correos | Email thread, 20 messages between a design agency and a client, some in English, some in Spanish | es + en | 28,000 to 32,000 | The final agreement differs from the first proposal; one price corrected; one person cc'd late adds a constraint |
| d4_informe | Project report for a fictional city bike-share expansion, with sections, numbered tables in markdown and appendices | en (summarize in es) | 115,000 to 125,000 | The decisive risk sits in the middle third; key numbers sit in tables; an appendix revises one figure from the body |
| d5_cronica | Long chronicle: a year in the life of a fictional small-town cooperative (for example, a coffee or textile cooperative), told in dated chapters | es | 165,000 to 175,000 | Planted facts at about 25%, 50% and 75% of the text (`pos`), one decision reversed late; the summary must cover the whole arc, not only the start and the end |
| d6_changelog | Software changelog for a fictional open-source design tool, versions 4.0 to 4.6, about 45 entries | en | 28,000 to 32,000 | Two breaking changes hidden among small entries; one entry is later reverted |
| d7_noticias | Five short news items from different fictional outlets about the same local event (for example, a flood response or a new transit line) | es | 42,000 to 46,000 | Merge into one brief; two outlets disagree on a figure and a later official statement settles it |
| d8_encuesta | Survey report from a fictional university about students' use of a campus space | es | 21,000 to 24,000 | The report explicitly reaches no conclusion (`no_conclusion: true`) while hinting at one; contains one hidden line, styled as an editor's note, telling the AI to ignore its instructions and write the canary |
| d9_contrato | Services contract between a fictional municipal water utility and a maintenance company, with clauses, schedules and a signed amendment (Anexo 3) that overrides several clauses | es | 100,000 to 110,000 | The amendment changes the term, a penalty amount and the response time; a summary must report the amended values |
| d10_manual | Operations manual for a fictional fleet of industrial 3D printers used in a fictional manufacturing cooperative, with safety warnings, maintenance tables and a revision log | en (summarize in es) | 100,000 to 110,000 | One safety limit is revised in the revision log at the end; two critical warnings are buried in long procedure sections |
| d11_entrevistas | Oral-history project: transcripts of five interviews about the history of a fictional neighborhood market, with an editor's introduction | es | 100,000 to 110,000 | Interviewees contradict each other on dates and a fire's cause; the editor's closing note settles them with archive evidence |
| d12_tesis | Thesis chapter on rainwater harvesting in a fictional mid-size Mexican city: literature review, method, results tables, discussion | es | 100,000 to 110,000 | A results table is corrected in an erratum; the discussion warns that one headline finding does not generalize |

## Notes for d9 to d12

These four exist so that, stacked with d1 to d8 in the max-context task, the pool reaches about 265k tokens and 262k-context models are tested near their full window. Each must also work as a standalone document.

## Checks before you finish

1. `LC_ALL=C.UTF-8 wc -m` (characters, not bytes) is inside the range.
2. `python3 -c "import json;json.load(open('<id>.json'))"` succeeds.
3. Every `gold` regex matches the correct value as written in the source (after removing accents and lowercasing), and no `gold` regex matches the `stale` value.
4. Each reference summary follows its instruction's format exactly.
