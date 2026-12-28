# How to review a paper against code

## Ask the plugin

[Install Athetize](../README.md#install) in Claude Code or Codex. Start a new
session with access to the paper and the repository. Try this request.

> Compare the methods and equations in study.md with ../model at HEAD. Show why each statement agrees or disagrees, with links to the paper and code. Check the citations too and put both in one report.

Omit the last sentence for code alone. To check an experiment, supply the actual
revision, configuration, logs and outputs. To try a public example, use the
[acoustics study](../examples/README.md).

## Build a review from the command line

The commands below record or rebuild a review. A reviewer supplies the judgments.
The inventory lists the passages to check.

Use a separate review file for each paper. Both outputs contain source excerpts.
Anyone with the manuscript, review map and full Git history can rebuild the paper
without a model or API key. Use a complete authorized local checkout for each source
repository. No repository code is executed by the review commands.

## Make an inventory

Run these commands from the plugin repository with Python 3.9 or later, Git,
`defusedxml` and Pandoc 3.8 for Markdown or LaTeX.

```sh
python3 athetize/scripts/pl.py inventory study.md --review reviews/inventory.json
```

This creates a new file and refuses to replace one. It lists passages, text and
fingerprints. IDs distinguish repeated passages within a section. The manuscript
stays unchanged. Use `--end-before "References"` for a specified stopping point.
Use `--group-rows` only when every empty leading cell continues the previous row.
Otherwise each row stands alone. Check sentence boundaries and coverage. Rich
paragraphs may contain multiple assertions. Assess each one separately.

If a manuscript links to other files in its repository, add `--link-base URL` to
inventory. Use the manuscript's GitHub file URL with a full commit in place of
a branch. The helper resolves relative links within that revision without fetching
them. Without this option relative file links appear as plain text. A link by
itself supplies no evidence. Declare any relevant files as sources below.

## Decide which passages describe the software

The plugin reads every passage in context. For example, “We applied a five-point
moving average” describes a calculation. “The peak fell 20%” needs the underlying
results. When both appear together, Code Check assesses the moving average.
Citations are checked independently.

For a command-line review, read the first command’s output and write a decision
for each passage using [the decision format](../athetize/skills/check-paper/references/schemas.md).
Then run the second command to apply the decisions to a new map.

```sh
python3 athetize/scripts/pl.py scope-code --review reviews/inventory.json
python3 athetize/scripts/pl.py scope-code --review reviews/inventory.json \
  --decisions reviews/code-scope.json --out reviews/study.json
```

## Record what you found

Read [the schema](../athetize/skills/check-paper/references/schemas.md).
Add locations to `sources` and judgments to each item's `reviews`.
Use the requested commit or resolve `git rev-parse HEAD` once per repository.
Check every cited line at that commit. Record historical runs separately.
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
require another check.

## Exporting Word comments

For a Word or PDF manuscript, run `pl.py ingest draft.docx --work study-check` before
review. Save the audit as `study-check/audit.json`. Then run
`pl.py export-docx --work study-check`. The export follows the checks in the
audit. Choose `--checks code`, `--checks citations` or `--checks both` to request
a specific selection. Display toggles in an open HTML file do not change the audit.

Word groups the code findings for each passage into one comment. It says why
the passage got its verdict and lists the reviewed source locations. A stale finding asks for another
check. Citation suggestions remain separate tracked edits with their own comments.
`--only` and `--exclude` select citation edits. `--no-notes` removes all comments.
The original manuscript stays unchanged. Save the HTML as `study-check/report.html`.
The report opens with each available check selected. Clear any check you want to omit, then select
**Download Word** on the same row. The browser creates a new document each time.
Citation Check adds a comment to every highlighted claim with its verdict and
the assessment of each source. An edit gets its own explanation. Excluding an
edit keeps the citation assessment. Code Check adds comments on reviewed passages. With both
checks off, the link is disabled. The command-line options control the separate
file written by the helper.

The HTML includes the Word manuscript, its metadata and any existing revisions.
Check these before sharing the HTML. Downloads work offline even if the separate
Word export has been moved or deleted.

For a PDF, Athetize makes the Word copy itself. It has the text that was checked, in the
same order, with pictures of the formulas, figures and tables. It does not repeat the PDF's
page layout. To use your own Word manuscript instead, run the default export with
`--paper draft.docx` after building the report, then reload the report. Its paragraph
order and text must match the review. If an earlier audit lacks the manuscript
fingerprint or Word locations, rerun `review` with the saved map before exporting.

## Read the report

The **Text** tab shows the paper. In a combined report, **Citation Check** starts on. Hover over a
sentence or tap it to read the source card. Use the original filters, **Sources**
and **Suggested Edits** as usual. Select **Code Check** to see the implementation and
equation checks together. Grouped display equations appear on separate lines and share one marker. Open an equation marker to see how its symbols
correspond to variables in the source and the exact lines that calculate it. A symbol key alone does not verify
a derivation or the units. **Compare versions** summarizes differences when you compare
against a saved review. The controls only display checks already performed.
Store the HTML beside the citation workspace’s `paper.json` so local files open
from the **Sources** tab.

The **Code** tab beside **Sources** appears when the report includes code
checks. Expand a repository and folder, then a file. Search for a path, code
excerpt or paper passage and filter by verdict. Select a finding to open its
paper passage and the matching source lines. The tree lists reviewed files only.
When the review records a GitHub repository, the **GitHub** link beside each
filename opens the full file at that commit. In a finding, select the filename
to open the reviewed range or a line number to open just that line on GitHub.
A finding linked to several files appears under each one and counts once in the
overall total. Findings without a file appear under **No linked file**.

Use the arrows to move between findings that need review in the paper.
A selected citation filter limits the arrows to those highlighted claims.
The key explains each marker. **Unverified**
means the reviewer could not establish support from the available evidence.
**Context only** identifies background for an interpretation. A check mark means
the reviewer recorded support. A cross indicates a contradiction. Open a marker
to read why. For anything short of full support, the report starts with what is missing
or different, and then says what the code shows. Athetize will not build a
report from findings that leave this out. Click outside the dialog, press Escape or select **Close**
to return to the same passage.

Choose **Needs review** to find open issues. The JSON audit lists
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

## Update a review

Run `pl.py refresh PAPER --review OLD.json --repo model=DIR --target model=HEAD --out NEW.json`.
This writes a new map. It retains IDs for uniquely matched passages and copies current
assessments with their original pins. Changed evidence is omitted from the new map.
The new map lists those layers in `pending`. Remove a pending layer only after
recording a new assessment for it. Keep the previous audit to identify what needs fresh investigation. A change in the
bibliography is reported separately. Recheck citations on the new manuscript.

## Check evidence in GitHub Actions

Use this only where the workflow and everyone with access to artifacts may read the
manuscript and code. Use a full checkout for each repository, including the reviewed
commits. Install Python 3.9 or later, defusedxml and Pandoc 3.8 on the runner. Add this
step after checkout and setup. Replace REVIEWED_COMMIT with the reviewed action commit.
The action needs no model key. Give the job read access to contents.

```yaml
- uses: dividor/athetize-plugin@REVIEWED_COMMIT
  with:
    paper: study.md
    review: reviews/study.json
    repositories: |
      model=.
      measurements=experiments
    targets: |
      model=HEAD
      measurements=HEAD
    artifact: methods-review
```

The job fails for unresolved findings. It uploads the JSON audit and offline paper
even when there are unresolved items. Invalid input can prevent both files from being
generated. Use the CLI instead when the evidence must stay on your machine.
