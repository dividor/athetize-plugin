# Athetize data schemas

All files live in the workspace `<paper>-check/`. `paper.json` is written by `pl.py ingest` and is read-only for Claude.

## paper.json (read only)

```json
{"source_file": "paper.docx", "sha256": "...", "title": "...",
 "paragraphs": [{"id": "p7", "text": "Full paragraph text.", "kind": "body"}]}
```

`kind` is `heading`, `body`, `reference` or `other` (a paragraph with no words, such as a mark in a table). Claims may only point at `body` paragraphs.

A paragraph may also carry its layout, which the report uses to show the paper as it was written: `level` (depth of a heading), `fmt` (bold, italic, subscript and superscript stretches), `tbl` (its table cell), `align` and `figures` (pictures that stand before it). A Word paper with tables has a `tables` list beside `paragraphs`. Leave all of these alone.

## refs.json (Claude writes)

```json
[
  {"id": "1",
   "raw": "Alvarez, M., Chen, L. (2019). Secular trends in adolescent sleep duration. Journal of Sleep Epidemiology.",
   "title": "Secular trends in adolescent sleep duration",
   "authors": ["Alvarez, M.", "Chen, L."],
   "year": 2019,
   "venue": "Journal of Sleep Epidemiology",
   "doi": null,
   "arxiv": null,
   "url": null}
]
```

- `id`: letters, digits, `_`, `.`, `-` only. Use the key that in-text citations use: `1`, `2` for numbered styles, `smith2020` for author-year. Unique.
- Needs at least one of `title`, `raw`, `doi`.
- Copy `doi`, `arxiv` and `url` only when printed in the reference. Never infer or invent them.
- Bibliography items that nothing in the body cites are still listed.

## claims.json (Claude writes, or merged from claims_parts/)

```json
[
  {"id": "c1", "para": "p5",
   "text": "Short sleep is linked to poorer next-day recall of new material [2].",
   "type": "empirical",
   "cites": ["2"],
   "checkworthy": true,
   "note": ""}
]
```

- `para`: id of a body paragraph.
- `text`: an exact substring of that paragraph, including the citation marker. Spans in one paragraph must not overlap. One sentence is the default; use a clause when a sentence holds two independent claims with different citations.
- `type`: `empirical`, `numeric`, `quote`, `background`, `method`, `definition`.
- `cites`: reference ids this claim relies on, taken from the citation marker inside or at the end of the span. `[1, 2]` gives `["1","2"]`. For author-year styles, map each name and year to a ref id. Empty list means uncited.
- `checkworthy`: false for statements that need no check. Prefer leaving them out entirely.
- In `claims_parts/part-NN.json` the `id` field may be omitted or arbitrary; `merge-claims` sorts by position and renumbers `c1..`.

### What counts as a claim

Include: findings, statistics, effect directions, causal statements, definitions attributed to others, descriptions of what a cited study did or found, quotations.
Skip: the paper's own results and methods, hedged opinions, section signposting, rhetorical questions, and common knowledge that no reader would expect a citation for.
Include an uncited sentence only when it states a specific figure or finding a reader would expect to be sourced; leave `cites` empty.
When a citation marker follows a whole paragraph of statements, attach it to the sentences it plausibly covers and say so in `note`.

## notes.json (optional, Claude writes)

```json
[{"id": "n1", "para": "p9", "quote": "We therefore recommend delaying the first bell.",
  "kind": "inconsistency", "severity": "warn",
  "message": "The recommendation rests on a spindle claim that its own source does not support (see c3)."}]
```

`quote` optional, must be an exact substring of the paragraph. `kind`: `inconsistency`, `overreach`, `consistency`. `severity`: `info`, `warn`.

## batches/batch-NNN.json (written by `prepare`)

Each batch lists claims with `claim_id`, `claim_text`, `claim_hash`, `type`, `paragraph_context` and `refs[]`, each ref carrying `ref_id`, `citation`, `evidence_level` (`full_text` or `abstract`), `evidence_hash` and ranked `passages[]` (`rank`, `page`, `text`). `output_file` names where the verifier writes.

## verdicts/batch-NNN.json (claim-verifier writes)

A JSON array, one object per claim and reference pair in the batch:

```json
[{"claim_id": "c1", "ref_id": "2",
  "verdict": "partially_supported",
  "readable": true,
  "confidence": 0.8,
  "evidence_quote": "Participants recalled 12% fewer words the next morning. The effect held after controlling for baseline memory.",
  "evidence_quotes": ["All 48 participants were healthy adults aged 18 to 30."],
  "analysis": "Adults recalled 12% fewer words after one night of restricted sleep in a laboratory.",
  "gap": "The claim covers short sleep in general. The study tested one restricted night, so it does not show an effect of ordinary short sleep."}]
```

`verdict`: `supported`, `partially_supported`, `overstated`, `unsupported`, `contradicted`, `abstract_only`, `unverifiable`. Set the boolean `readable` to false if the material needed to decide the claim could not be read. Only readable full text can earn partial support. Earlier partial matches without a readability check return in a new batch with their analysis, confidence and quotes in `previous_partial`. Reassess them against the supplied passages.

`evidence_quote` (and each entry of the optional `evidence_quotes`) must be copied character for character from a passage or from the output of `pl.py passages`. Quote whole sentences, enough to cover the claim; the report adds the surrounding source sentences itself. Keep `analysis` to one to three plain sentences.

Every verdict says why. `analysis` says what the source shows. `gap` says what is missing from the source or differs from the claim. It is required for `partially_supported`, `overstated`, `unsupported`, `contradicted` and `unverifiable`, and empty for `supported` and `abstract_only`. `verify` refuses the files when a verdict has no `analysis`, or when a required `gap` is missing, too short or repeats the analysis. Checks from earlier versions return in a new batch with their verdict, analysis, confidence and quotes in `previous_check`.

## suggestions.json (merged by `pl.py merge-suggestions`)

```json
[{"id": "s1", "kind": "rewrite", "claim_id": "c3", "para": "p13",
  "original": "Short sleep is linked to poorer next-day recall of new material [2].",
  "suggested": "In one laboratory study, a night of restricted sleep was linked to poorer next-day recall [2].",
  "refs": ["2"],
  "rationale": "The source tested one night of restriction in a lab; the sentence generalised to ordinary short sleep."}]
```

- `kind`: `rewrite` (a claim's wording), `citation` (an in-text citation marker) or `reference` (a reference-list entry; use the whole paragraph as `original`).
- `original`: exact text that appears once in paragraph `para`. `suggested`: its full replacement; `""` deletes it, and deleting a whole reference paragraph also removes the paragraph.
- `refs`: reference ids the edit concerns. `reference` and `citation` items without `claim_id` show on every claim that cites those refs.
- `rationale`: one or two sentences tied to the evidence or to the lookup that confirms the fix.
- Writers put parts in `suggest_parts/*.json`; `merge-suggestions` assigns ids `s1..` and skips duplicates.

## manifest.json, verdicts.json, report.html

Generated. Do not edit by hand.

## Versioned scientific review

`inventory` creates a separate JSON document with `format` 1, `group_rows`,
`end_before`, a bibliography fingerprint in `references_hash`, `sources` and ordered `claims`. For a PDF, `reading` keeps the text it was made from. Never edit it. Keep each claim's generated `id`,
`section`, `text`, `kind` and `hash`. Here is one entry inside `sources`.
Replace the example commit with the full hash printed by Git. Every source with
the same `repo` must use the same `commit`. Give historical runs a separate note.

```json
{
  "ratio": {
    "repo": "lab",
    "commit": "FULL_COMMIT_FROM_GIT",
    "path": "analysis.py",
    "title": "ratio function",
    "role": "implementation",
    "start": 12,
    "end": 14
  }
}
```

Optional `github` is an owner/repository pair. Identify the routine, class or
input in the title. Line numbers start at one and include both endpoints.
Roles are `implementation`, `configuration`, `input`, `run`, `test`, `result`,
`dependency` and `dataset`. The last two use whole files without line numbers.
`record` adds `sha256` from file bytes for whole files and from UTF-8 lines joined
by LF for excerpts. The audit includes the source text, target position,
reviewed URL and comparison state.

For a code check, each passage needs a `code` review or a nonempty
`code_exclusion` explaining why the text has no claim about the implementation
or run configuration. For a results-only passage, add `"needs_results": true`
alongside that reason. Never combine an exclusion with a code finding or pending code check. An exclusion is not a verdict. The audit reports
`code_status` as `assessed`, `open` (missing evidence or run), `excluded` or
`missing` (no decision or stale evidence). Citation checks are independent.

Before reviewing code, use `scope-code --review MAP` to read the ordered passages
and their inventory fingerprint. Write the following decision file, replacing
the example fingerprint and decisions with those for this manuscript.

```json
{
  "inventory": "fingerprint printed by scope-code",
  "groups": [
    {"indices": [0, 4], "check": "implementation"},
    {"indices": [1], "check": "configuration"},
    {"indices": [2], "check": "processing"},
    {"indices": [3], "results": "The plotted peak requires measured values."},
    {"indices": [5], "exclude": "The authors describe future work."}
  ]
}
```

Use every zero-based index exactly once. Group only passages sharing a decision
and reason. Use one of the three check categories above, or give a specific
reason for `results` or `exclude`. Apply with
`scope-code --review MAP --decisions FILE --out NEW.json`.
The helper records the selected category in `code_check`. A category is not a
verdict. Selected passages still require code reviews, even with a citation
assessment. The helper preserves existing reviews on selected passages. It removes obsolete code and math findings and
pending code checks on excluded rows, and retires any unused evidence. Other
layers remain independent. The audit counts results-only passages within
`excluded` and reports their subtotal as `coverage.needs_results`.

Add a `reviews` array to a claim. Here is one assessment.

```json
{
  "type": "code",
  "scope": "static",
  "verdict": "supported",
  "sources": ["ratio"],
  "reason": "The function divides the numerator by the denominator in the stated order.",
  "symbols": {"x": "`numerator`", "y": "`denominator`, never zero"},
  "calculation": [{"source": "ratio", "code": "return numerator / denominator"}],
  "conditions": "The denominator must be nonzero.",
  "limitations": "This establishes only the formula. Run inputs were unavailable.",
  "reviewer": "Example reviewer",
  "date": "2026-12-19"
}
```

Every finding says why. `reason` says what the code shows. Every verdict except
`supported` also needs `gap`, which names the exact part of the passage that the code does
not show, or that differs, and what the code does instead. For `unverifiable`,
`requires_runtime` and `interpretation`, it says why the code cannot settle the statement.
Here is a partial finding.

```json
{
  "verdict": "partially_supported",
  "reason": "The loop averages the hourly readings before the fit.",
  "gap": "The passage also says outliers are removed first. No step in the active routine removes them."
}
```

`record` and `review` list every finding whose `gap` is missing, too short, a copy of
`reason` or `limitations`, or shared by more than two passages. Keep general notes that
apply to the whole review in `limitations`. The report shows `gap` first.

Use `code` with `symbols` and `calculation` for equations. Each symbol maps to a short
text with its variable or expression in backticks, or to null when the code has no
counterpart. A `supported` finding cannot have a null symbol. Each `calculation` entry
gives a source key from the same finding and a statement copied from its lines. Line
breaks and repeated spaces do not matter. List the steps in order when the equation
is spread over several statements. `record` and `review` stop when code in backticks or
a calculation is missing from the linked lines, or when the calculation uses fewer than
two of the named symbols. `calculation` is required for `supported`,
`partially_supported`, `overstated` and `contradicted`. The report shows each step
with a link to its own lines. The reader also shows existing `math`
assessments under Code. Use `tests` and `results` for those checks.
Import citations only from the
checked workspace. Verdicts are `supported`, `partially_supported`, `overstated`,
`unsupported`, `contradicted`, `unverifiable`, `interpretation` and
`requires_runtime`. Include `correction` for an evidence-bounded suggestion.
Use scope `experiment` for a particular run. Support requires `enabled` true,
configuration and run evidence and a `run_commits` object mapping each repository
name to the matching revision used by that run. Audit state is separate. A stale
assessment describes only the earlier evidence.

After refresh, a passage can have a `pending` list of scientific layers whose evidence changed. Each stays unresolved until you review that layer again and remove its name.

The optional `link_base` contains the GitHub file URL of the manuscript at its
reviewed revision. A relative file link must resolve within that revision.
The reader uses these URLs for navigation only. Record evidence separately.

## Word locations in the audit

`audit.json` records `paper_hash`, the SHA-256 of the manuscript passed to review.
Word passage rows include the ingested paragraph ID in `para` and a zero-based
character `offset` in the normalized paragraph text. PDF rows identify the whole
paragraph with `para`. The exporter validates the manuscript hash and passage text
before anchoring comments. The selected checks come from `summary.coverage`.

## Cited displays

When a citation introduces a displayed equation, keep the complete lead-in as a cited claim. Inspect the next paragraph even across a chunk boundary. Consecutive displays are attached automatically to the last cited claim in the preceding body paragraph. For additional or nonadjacent displays list their paragraph IDs in the claim's optional `equation_paras` array. Check which references actually supply the formula.

For every display in `equations` and each full-text reference, read the original source equation and its definitions. If extraction distorts the math, inspect the local PDF page with a read-only viewer. Compare both sides, signs, factors, exponents, units, definitions, ranges, thresholds and branches. Record one object per display in `equation_checks`, in order. Include `location` (page and equation, table or section), `comparison` (the source expression or relevant terms and how they compare), and `match`.

Use `exact` only for the same formula apart from typography. For `equivalent`, show the algebra, substitutions or unit conversion. Use `partial` for omitted terms or conditions, `different` for a different expression, and `unverifiable` if the formula cannot be read or checked. Explain the missing evidence in the location and gap. These three outcomes cannot support the full claim. Reserve `context` for a reference that clearly supplies only background to the author's own equation. Explain that distinction. Do not assume a background citation when attribution is ambiguous. An abstract cannot verify a formula. Keep the usual verbatim evidence and gap requirements.
