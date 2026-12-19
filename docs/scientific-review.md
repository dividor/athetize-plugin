# How to review a paper against code

Use a separate review file for each paper. Both outputs contain source excerpts.
Anyone with the manuscript, review map and full Git history can rebuild the paper
without a model or API key. Use a complete authorized local checkout for each source
repository. No repository code is executed by the review commands.

## Make an inventory

Run these commands from the plugin repository with Python 3.9 or later, Git,
`defusedxml` and Pandoc 3.8 for Markdown or LaTeX.

```sh
python3 athetize/scripts/pl.py inventory study.md --review reviews/study.json
```

This creates a new file and refuses to replace one. It lists passages, text and
fingerprints. IDs distinguish repeated passages within a section. The manuscript
stays unchanged. Use `--end-before "References"` for a specified stopping point.
Use `--group-rows` only when every empty leading cell continues the previous row.
Otherwise each row stands alone. Check sentence boundaries and coverage. Rich
paragraphs may contain multiple assertions. Assess each one separately.

## Record what you found

Read [the schema](../athetize/skills/check-paper/references/schemas.md).
Add locations to `sources` and judgments to each item's `reviews`.
Use full commit IDs from `git rev-parse HEAD` in the relevant clone.
Choose a repository name such as `model`. Keep local paths out of the map.

```sh
python3 athetize/scripts/pl.py record study.md --review reviews/study.json --repo model=../model
python3 athetize/scripts/pl.py review study.md --review reviews/study.json \
  --repo model=../model --report audit.json --html paper.html
```

Record reads the pinned excerpts and fills missing fingerprints. It rejects changed
fingerprints. Never delete a hash to get past a failed check. After scientific review,
give new evidence a new key and update affected judgments. Retire unused keys.
Review checks the pinned revisions unless you add `--target model=HEAD`, another
Git revision or `--target model=WORKTREE`. Repeat the repository and target options
for additional projects. A block moves automatically only if it occurs once in the
changed file. The report shows the new line and preserves the reviewed link.
File renames, missing sources and repeated blocks require review.

For a combined report, add `--citations study-check` after completing the ordinary
citation check on the identical manuscript. The reader locates each claim uniquely,
checks hashes and verifies quotations again. Ambiguous claims and changed evidence
require another check. Keep using the citation workflow for suggested edits and Word.

Select layers and choose **Needs review** to find open issues. The JSON audit lists
every passage and source. A nonzero exit after the summary means unresolved items
remain. A malformed map or missing Git history stops the build before output.
After editing the paper, compare it with the old map first. Make a new inventory
and transfer only current findings for unique matches. Check context after moves.

## Limits

The reader uses GitHub-flavored Markdown, single-file LaTeX and locally embedded
PNG, JPEG, GIF and WebP figures. It uses existing text extraction for Word,
plain text and PDF. Use the Word workflow for layout and tracked edits.
Pandoc does not run external LaTeX commands. Bibliography generation, custom macros,
raw HTML and multi-file TeX projects may need preparation. Check the rendered paper
against the original. Only declared evidence is monitored. An unchanged excerpt
says nothing about unlinked callers or whether an experiment ran as described.
