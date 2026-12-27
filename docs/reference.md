# Athetize reference

The details behind the [README](../README.md): every skill and agent, what to say, where results go and how verdicts are kept honest.

## Requirements in detail

Python 3.9 or newer. The helper scripts use the standard library plus a few small packages, depending on what you check:

| You want to | Needs | Install |
|---|---|---|
| Extract citations from Markdown, LaTeX or plain text | Python | |
| Typeset Markdown display equations | Pandoc 3.8 and `defusedxml` | Install Pandoc separately |
| Review code or compare versions | Git, the local history and `defusedxml` | Also install Pandoc 3.8 for Markdown or LaTeX |
| Check a Word (.docx) paper, or use Word and XML sources | `defusedxml` | `pip install defusedxml` |
| Check a searchable PDF manuscript | `pymupdf` for page layout and equations | Ask Athetize to install it |
| Use PDF sources | any one of `pymupdf` (fastest), poppler's `pdftotext`, or `pypdf` | `pip install pymupdf` |
| Export suggested edits as Word tracked changes | `lxml` | `pip install lxml` |
| Read scanned sources | the `tesseract` and `pdftoppm` command-line tools | your package manager |

Install the Python dependencies in a virtual environment with
`python3 -m pip install -r athetize/scripts/requirements.txt` from the repository root.
The helper can check for missing packages with `python3 athetize/scripts/pl.py doctor`.
For a PDF manuscript, add `--pdf` to `doctor` and, after consent, `install-packages`.
This command also tests access to the reference services.
The PDF reader needs selectable text. Check that the report captured the columns,
the reference section and numbered equations. Images of tables preserve their appearance
but their cells do not receive individual citation highlights.

See [installation for Claude and Codex](../README.md#install). Both use the same
skills, helper and HTML reader. In Codex the skills direct the client to read
the agent instructions and process each batch in order. Browser and local file
actions depend on the permissions of your session.

## Components

| Type | Name | Purpose |
|---|---|---|
| Skill | `check-paper` | Check cited statements against sources and build a report |
| Skill | `check-code` | Trace a method to the implementation and settings. Combine with `check-paper` for one report. |
| Skill | `check-equations` | Follow symbols, units and operations into the code. The findings appear under Code Check. |
| Skill | `check-tests` | Identify which parts of a claim the tests exercise. |
| Skill | `check-results` | Compare reported numbers with data, processing steps and run records. |
| Skill | `check-changes` | Find passages and evidence that need another review after edits. |
| Skill | `open-report` | Open any report in your browser with one command: citations, code or both |
| Skill | `add-source` | Add files, a folder of files or a URL as sources; each file is read and matched to its reference |
| Skill | `recheck` | Re-verify only what changed and rebuild the report |
| Skill | `suggest-edits` | Draft minimal rewordings for flagged claims and reference-list fixes, show them in the report, export a tracked-changes .docx |
| Skill | `request-sources` | Write a download list (links, library proxy) for references still lacking full text; import whatever you save into a folder, under any file names |
| Skill | `fetch-sources` | Open still-missing references in your own browser (your sign-ins), save the full text, then recheck |
| Agent | `claim-extractor` | Finds claims in a range of paragraphs (parallel, for long papers) |
| Agent | `claim-verifier` | Compares claims with source passages for one batch (parallel) |
| Agent | `suggestion-writer` | Drafts evidence-bounded rewordings for one batch of flagged claims (parallel) |
| Scripts | `athetize/scripts/pl.py` and `pl_*.py` modules | Ingest, reference lookup, downloads, passage retrieval, quote verification, report build |
| Template | `athetize/templates/report.html` | The report: one file, no external requests |

The plugin has no hooks and no MCP servers. The skills run when requested. The one background process is the local helper described in the [privacy policy](privacy.md), which runs while a report is open.

## Review the paper and code together

Ask for both checks on the same file. For instance, “Check the citations in
`study.md` and compare its equations with `../model` at the commit used in the
run. Show both in one report.” Give Athetize that commit, the
settings and the run records.

The [code review guide](scientific-review.md) explains the separate review map,
JSON audit, HTML report and revision comparisons. The map records judgments and
the evidence locations. Every citation check and code finding says why it reached its
verdict. A review saved by an earlier version may lack this for some findings. Athetize
lists them and checks them again before it builds the report. Rebuilding a report checks the recorded excerpts. It does
not ask a model for fresh judgments or execute the experiment.

## Citation requests

- "Check the citations in `draft.docx`." Athetize runs `check-paper`.
- "Here is the PDF for reference 4." Athetize runs `add-source`, then offers `recheck`.
- "Add the sources in `~/Papers`." or "Add the attached files as sources." Athetize runs `add-source`. You do not name or number the files: each one is read and matched to its reference.
- "Show me the report." Athetize runs `pl.py open`, which opens the finished report in your browser from an address on your own computer. It is the same command for citations, code and both together, and it runs at the end of every check. If the report is already open, it is shown again.
- "Open the report so I can add sources." The same command. On the report's Sources page, **Add sources** then lets you choose files or a whole folder (one system chooser on a Mac); you can also drop them on the page. Each file is matched to its reference straight away, duplicates are skipped and named, and **Finish and recheck** hands the list back to Athetize. The report itself changes only when the claims are rechecked, so its code findings stay. On that page a claim link such as `c5` opens the claim's analysis in place. This works when commands run on your own computer.
- "Update the report." Athetize runs `recheck`.
- "Run it on the new draft." Athetize starts a new workspace and runs `pl.py carry-over` from the old one. Unchanged claims keep their sources and verdicts, so only new or edited text is checked again.
- "Get the missing sources through my browser." Athetize uses `fetch-sources` if the session provides browser access.
- When sources are missing, Athetize asks how you want to add them: choose a folder that holds the papers, pick the files, fetch them through your browser, or skip. You never rename or sort anything.
- "Which papers do I need to download?" Athetize runs `pl.py request-sources`, which writes `source_request.md`: one short table with a link for each missing reference (add `pl.py config set-proxy https://doi-org.<library>.idm.oclc.org` for library links). "I saved them" then runs `pl.py import-sources FOLDER`, which reads each file, identifies its reference from the DOI or arXiv number on its first pages or from the title and first author, and skips anything already imported. File names do not matter.
- "Suggest fixes and give me a Word version with tracked changes." Athetize runs `suggest-edits`.

Results live in a folder next to the paper called `<paper>-check/`:

```
paper.json  refs.json  claims.json  notes.json  manifest.json  verdicts.json  suggestions.json
manuscript.docx                      private copy of a Word manuscript (used for the export)
manuscript.pdf                       private copy of a PDF manuscript
manuscript_from_pdf.docx             Word copy made from the PDF (used for the export)
<paper>_athetize_suggestions.docx    tracked changes plus an explanatory comment on each
sources/        the sources you supplied, filed by reference
sources/_auto/  downloaded full text and abstracts
report.html     open in any browser; Text and Sources tabs, plus Code when checked; Download Word creates a .docx using the checked layers
```

"Open local copy" links, and "Open at p. N" links on each evidence excerpt (which jump to that page of the PDF), appear only when `report.html` is opened from the check folder on your own computer (they point into `sources/`). Browsers do not let a web page open files on your computer. A hosted copy of the report never includes the source PDFs; its citation links go to the publisher or DOI instead.

A source you provide always wins over a downloaded one.

## How citation checks work

- Every green, amber or red verdict must quote the source. The script searches the source text for that quote; if it is not there, or if numbers or negations differ, the verdict becomes "can't verify".
- Missing sources and unreadable passages get “Can’t verify”. Abstracts get “Abstract only”. A partial match requires readable full text. The highlight shows gaps across all cited works. Each source keeps its own result in the details.
- Verdicts are cached against hashes of the claim and the source, so a recheck only redoes what changed.
- The report shows page numbers when the source is a PDF.

## Reference checks

Athetize matches each reference to its Crossref or OpenAlex record. It marks a source as retracted when Crossref lists a retraction, withdrawal, removal or expression of concern, or when OpenAlex marks it retracted.

The Sources tab shows when no record is found or when a printed DOI belongs to a different work. It also shows when the matched record has a year more than one year out, a clearly different title, or a DOI that the reference does not print.

## Reading the report

**Text** shows the paper with its results. **Citation Check** and **Code Check** start selected when both ran. Clear a checkbox to hide those findings and leave them out of the Word download.

Code Check looks at every passage, including sentences that cite other papers. It counts the claims that need the underlying results separately, and these get no code marker or Word comment. A review that is not finished shows a warning. The audit lists the passages that still need attention and explains which ones make no claim about the code.

**Code** lists the reviewed files. Search by path or text, or filter the findings. When GitHub links are available, a filename opens the reviewed range, a line number opens that line at the reviewed commit, and the link beside a file opens the whole file.

## PDF manuscripts

Use the original searchable file. Athetize keeps the page locations and shows the numbered equations it recognizes as printed. Review the imported text, especially columns, captions and tables. Scans need selectable text first, and citations inside images are not read.

## Suggested edits

`suggest-edits` adds, for each partly supported, overstated or contradicted claim, the smallest rewording that stays within the quoted evidence, plus factual reference-list fixes confirmed by Crossref or the source PDF (years, DOIs, missing volume and pages, leftover working notes, orphan fragments). Cards show each suggestion as a phrase-level diff with a copy button. For a Word or PDF manuscript, exclude individual edits in the cards and choose the checks to include before selecting **Download Word**. The browser creates a fresh file offline. `pl.py export-docx` writes a new copy of the Word manuscript, or a Word copy of the PDF, with the included suggestions as tracked changes (needs `lxml`); the original file and its existing tracked changes are left as they are.

Word includes a citation comment on each highlighted claim, even when the wording needs no change. Each source has its own verdict in the comment.

If `audit.json` includes Code Check, Word also gets a comment for each assessed passage,
even where there is no proposed edit. See [Word export options](scientific-review.md#exporting-word-comments)
for selecting the checks to include.

## Contact email

Unpaywall asks for a contact email with each lookup. Set one in the report's Settings, or tell Athetize and it runs `pl.py config set-email you@example.org`. It is stored in `~/.athetize/config.json`, readable only by you, and sent only to the lookup services. Without it, Unpaywall is skipped and everything else still works.
