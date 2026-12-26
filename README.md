# Athetize Fact Checker

[![CI](https://github.com/dividor/athetize-plugin/actions/workflows/ci.yml/badge.svg)](https://github.com/dividor/athetize-plugin/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

*To athetize: to mark a passage as spurious or unsupported.*

Athetize Fact Checker works with **Claude** and **OpenAI Codex**. Check whether
a paper's citations support its claims, whether its methods match the code, or
both. Read the evidence in one HTML report alongside the paper. You can follow
a citation to the quoted passage or a code finding to a specific line on GitHub.

## Install

Choose one client. Use a session that can read the files you select and run
local commands. Only give it material you have permission to share.

For citation and code checks, install from GitHub. In [Claude desktop](#claude-desktop)
you can add the repository directly. For a local checkout, run these commands in a terminal.

```sh
git clone https://github.com/dividor/athetize-plugin.git
cd athetize-plugin
```

### Claude Code

From a checkout of the version you want, run these commands in a terminal.

```sh
claude plugin marketplace add "$PWD"
claude plugin install athetize@athetize-plugin
claude plugin list
```

For a single session, run `claude --plugin-dir ./athetize` from the repository
root. To use the default branch instead, enter these commands in Claude Code.

```text
/plugin marketplace add dividor/athetize-plugin
/plugin install athetize@athetize-plugin
```

### Codex CLI and ChatGPT desktop

From the repository root, run the following with the Codex CLI.

```sh
codex plugin marketplace add "$PWD"
codex plugin add athetize@athetize-plugin
codex plugin list --marketplace athetize-plugin
```

Check the installed version, then start a new session in your paper's project.
After updating the checkout, repeat the last two commands to refresh and check
the installed copy.

For **Codex in the ChatGPT desktop app**, follow [OpenAI's local marketplace instructions](https://developers.openai.com/plugins/build/plugins).
Open the checkout as a project, restart the app, then look for **Athetize**
in the Plugins Directory and install `athetize`. This route requires a client
that supports local marketplaces. We tested the CLI installation. The desktop
installation and hosted ChatGPT have not been verified.

### Claude desktop

In Cowork, choose **Customize > Plugins > Add > Add marketplace**. Select
**Add from a repository**, enter `dividor/athetize-plugin` and install **Athetize
Fact Checker**. This uses the default branch on GitHub.

To upload a zip instead, check the [release notes](https://github.com/dividor/athetize-plugin/releases/latest)
before downloading [athetize.zip](https://github.com/dividor/athetize-plugin/releases/latest/download/athetize.zip).
Version 0.8.11 checks citations only. Code checks require 0.9 or later.
Choose **Customize > Plugins > Add > Upload plugin** and select the zip.

We tested the original citation workflow in Claude Code and Claude desktop.
The new code workflow still needs a signed-in Claude trial.

## Requirements

Use Python 3.9 or newer. You can check Word (.docx), PDF, Markdown, single-file LaTeX and plain-text papers. Athetize can ask to install missing Python packages.
Code checks need Git, a local checkout with the reviewed commits and `defusedxml`.
Install Pandoc 3.8 for code checks on Markdown or LaTeX and for Markdown display
equations. See the [requirements by file type](docs/reference.md).

## Check a paper

Give Athetize the paper and the location of the code.

```text
Athetize, check paper.pdf and ./model.
```

You can also give a GitHub repository URL. Athetize checks the citations and
compares the paper with the code in one HTML report. If full texts are missing,
it asks whether to add sources or continue. You can always add them later.

With just the paper, Athetize checks citations. Say “code only” to skip citations.
For a code check it uses the checked-out Git commit unless you specify a revision.
To check what ran, include the settings, logs and outputs from that run.

For PDF manuscripts, use the original searchable file. Athetize uses PyMuPDF to
keep page locations and show recognized numbered equations as printed. Review
the imported text, especially columns, captions and tables. Scans need selectable
text first. Athetize does not read citations inside images.

- Open **Text**. **Citation Check** shows highlighted sentences. Hover or tap to read the quoted evidence. **Sources** lists the references and any missing full texts.
- **Citation Check** and **Code Check** start selected when both ran. Clear either checkbox to hide those findings and leave them out of the Word download.
- **Code Check** screens every passage for claims about how the software works, how it was configured or how it processed data. The report counts claims that need the underlying results separately. These get no code marker or Word comment. Open a code marker for the reason, paper location and matching lines. When GitHub links are available, the filename opens the reviewed range and a line number opens that specific line at the reviewed commit.
- Open **Code** to browse the reviewed files, search by path or text, and filter findings. The GitHub link beside a file opens the whole file.
- Athetize checks each passage for claims about the code, including sentences that cite other papers. An incomplete review shows a warning. The audit lists which passages still need attention and explains which ones have no code claim.

Both checks can be visible together. The controls show completed checks.
Ask Athetize to do any check you left out. Keep the review map if you want to
[compare a later revision](docs/scientific-review.md).

## Example prompts

- "Check the citations in draft.docx and suggest edits with tracked changes."
- "Add the sources in ~/Papers and update the report."
- "Compare the equations in study.md with the solver in ../model at HEAD. Check the units and signs."
- "Which tests cover the boundary condition in section 3? What do they leave untested?"
- "Use the saved run settings and output to check the peak reported in Table 2."
- "Which findings need another look after the code changed?"

## Try the examples

The [acoustics sample](examples/acoustics) includes a short paper, a filter, its
inputs and a test. The paper says smoothing was enabled. Open the finding to see
[the setting](examples/acoustics/run.json) and [where the filter uses it](examples/acoustics/filter.mjs).

![Code Check shows the paper's claim and the setting that turned smoothing off](docs/images/code-check-settings.png)

The [banana paper](examples/README.md) demonstrates citation checking and Word edits.

![The citation report highlights sentences in the paper](docs/images/report-highlights.png)

### How the citation check works

![How Athetize checks a paper: find the claims, look up each reference and flag retractions, download open-access sources, ask you for the rest, check each claim, build the report](docs/images/how-it-works.png)

## Citation features

A citation check writes `report.html` in the paper’s `<paper>-check/` folder. For a Word manuscript you can also request a separate copy with tracked edits and comments.

- **Claim-by-claim checking.** Athetize compares cited claims with available source text. A script checks that each quoted passage appears in the source. Missing evidence is marked in the report.
- **Finds the sources.** Downloads open-access copies, follows addresses printed in a reference, and looks on the web for reports that have no record in the academic indexes.
- **Uses your files.** Point it at a folder or pick files. Each one is read and matched to its reference by its content, whatever it is called.
- **Interactive report.** One HTML file: your paper with its figures and tables, claims highlighted by result, filters, a card for each claim, and a Sources tab where missing sources can be added.
- **Suggested edits.** Rewordings bounded by the evidence, and fixes to the reference list. Select **Citation Check**, **Code Check** or both. Use **Download Word** on the same row to create a new document with the selected checks. Citation edits you exclude stay out of the download. Check the counts shown after export and open **Comments** in Word to see the full list.
- **Citation comments in Word.** Each highlighted claim gets a comment with its verdict and the assessment of each cited source. Suggested edits have separate comments. Excluding an edit keeps the assessment.
- **Code comments in Word.** When you run Code Check, each reviewed passage gets a comment explaining the finding. Select a file and line range in the comment to open the reviewed revision on GitHub when available. A code-only review also works without citation edits.
- **Reference checks.** Flags a source as retracted when Crossref lists a retraction, withdrawal, removal or expression of concern for it, or OpenAlex marks it retracted. Each reference is matched to its Crossref or OpenAlex record, and the Sources tab shows when no record is found, when the record behind a printed DOI is a different work, or when the matched record's year is more than a year out, its title clearly differs, or it has a DOI the reference does not print.
- **Fast rechecks.** After new sources or a new draft, only what changed is checked again.

| Result | Meaning |
| --- | --- |
| Supported | A passage in the source backs the claim. |
| Partial | A readable passage supports only part of the claim, or the wording goes further than the source. |
| Not supported | The source does not back the claim, or contradicts it. |
| Abstract only | At least one cited paper was available only as an abstract. |
| Can't verify | Evidence is missing, unreadable or inconclusive. |
| Uncited | A specific claim with no citation. |

When several papers are cited together, a missing or unreadable source takes priority in the highlight, followed by an abstract. Click to see the separate findings for each source.

Click a claim for the analysis, the quoted passage and a suggested rewording:

![A claim's card: the result, the analysis and the evidence quoted from the source](docs/images/report-claim-card.png)

Switch to Suggested Edits to see every rewording and reference fix marked in the paper, as tracked changes:

![Suggested Edits: rewordings marked in the paper as tracked changes](docs/images/report-edits.png)

The Sources tab shows where each source's text came from and lets you add the missing ones:

![The Sources tab: each reference, where its text came from and the claims that cite it](docs/images/report-sources.png)

The Word copy, open in Microsoft Word:

![The Word copy: tracked changes with a comment explaining each one](docs/images/word-copy-in-word.png)

## What it runs, sends and fetches

- **Word downloads.** Reports with **Download Word** contain the Word manuscript, including its metadata, embedded files, existing comments and tracked changes. Check these before sharing the HTML. Downloads are created in your browser and work offline.
- **Scientific reviews.** The local helper reads selected Git files and uses Pandoc for Markdown and LaTeX. It writes a review map, a JSON report and optionally an HTML paper. Both reports contain the reviewed excerpts. Keep them private unless you have permission to share them.
- **Runs.** Python scripts run in your selected environment. With your agreement the helper uses `pip` to install missing packages (`defusedxml`, `lxml`, `pymupdf` or `pypdf`) from PyPI (`pypi.org`). It can use `pdftotext`, `pdftoppm` and `tesseract` to read PDFs. When you add sources, a local helper serves the report on `127.0.0.1`. On a Mac it opens the file chooser through `osascript`. It stops when you finish, or after two hours of inactivity.
- **Sends.** Reference details only (titles, authors, DOIs), to find the sources: Crossref (`api.crossref.org`), OpenAlex (`api.openalex.org`), Europe PMC (`www.ebi.ac.uk`), arXiv (`arxiv.org`, `export.arxiv.org`), ERIC (`api.ies.ed.gov`, `files.eric.ed.gov`), Semantic Scholar (`api.semanticscholar.org`) and, if you set a contact email, Unpaywall (`api.unpaywall.org`). The email, when set, goes to these services as their contact address.
- **Fetches.** Full text from open-access copies, from addresses printed in a reference, and from files or addresses you provide.
- **Writes.** A `<paper>-check` folder next to your paper, and `~/.athetize/config.json` for settings.
- **Links.** The report links to `doi.org`, `scholar.google.com`, `search.worldcat.org`, `search.crossref.org`, `openalex.org` and `github.com`. Nothing is sent until you click.
- **AI access.** Athetize has no hooks, MCP servers, telemetry or bundled keys. Your chosen AI service sees the material you give it. The local review commands need no AI service.

See the [privacy policy](docs/privacy.md). To report a vulnerability, see [SECURITY.md](SECURITY.md).

## Troubleshooting

| Problem | What to do |
| --- | --- |
| A Python package is missing | Ask Athetize to check the environment and approve installation of the missing packages. |
| A claim says "can't verify" | Its source could not be read. Add it from the Sources tab, or tell Athetize where the file is. |
| Few sources were downloaded | Many papers are not open access. Set a contact email in the report's Settings to also try Unpaywall, or add the files yourself. |
| No Word copy | Provide the Word manuscript or a matching Word copy of the reviewed PDF. After export, reopen the local report and select **Download Word**. |
| Something else | [Open an issue](https://github.com/dividor/athetize-plugin/issues). |

## Limitations

- A code check examines selected files and evidence. A matching calculation cannot establish which settings were used or whether a particular experiment ran.
- A report can include unpublished paper text and source excerpts. Check permissions before sharing it.
- The checking is done by AI and can be wrong. Read the quoted evidence before you change your paper.
- Without a source's text there is no result beyond "can't verify".
- Citation checks use source text and do not interpret figures, tables or equations in the cited papers, and scanned PDFs need OCR tools.

## More

- [docs/reference.md](docs/reference.md): every skill and agent, the files a check writes, and how results are kept honest.
- [CHANGELOG.md](CHANGELOG.md) and [CONTRIBUTING.md](CONTRIBUTING.md).

Development: `pip install -r requirements-dev.txt`, then `pytest`.

## License

[MIT](LICENSE)
