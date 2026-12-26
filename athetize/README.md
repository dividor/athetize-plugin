# Athetize Fact Checker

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
equations. See the [requirements by file type](https://github.com/dividor/athetize-plugin/blob/main/docs/reference.md).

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

Both checks can be visible together. The controls show completed checks.
Ask Athetize to do any check you left out. Keep the review map if you want to
[compare a later revision](https://github.com/dividor/athetize-plugin/blob/main/docs/scientific-review.md).

## Example prompts

- "Check the citations in draft.docx and suggest edits with tracked changes."
- "Add the sources in ~/Papers and update the report."
- "Compare the equations in study.md with the solver in ../model at HEAD. Check the units and signs."
- "Which tests cover the boundary condition in section 3? What do they leave untested?"
- "Use the saved run settings and output to check the peak reported in Table 2."
- "Which findings need another look after the code changed?"

Try the [sample papers and code](https://github.com/dividor/athetize-plugin/tree/main/examples).

## Citation features

- **Claim-by-claim checking.** Athetize compares cited claims with available source text. A script checks that each quoted passage appears in the source. Missing evidence is marked in the report.
- **Finds the sources.** Downloads open-access copies, follows addresses printed in a reference, and looks on the web for reports that have no record in the academic indexes.
- **Uses your files.** Point it at a folder or pick files. Each one is read and matched to its reference by its content, whatever it is called.
- **Interactive report.** One HTML file: your paper with its figures and tables, claims highlighted by result, filters, a card for each claim, and a Sources tab where missing sources can be added.
- **Suggested edits.** Rewordings bounded by the evidence, and fixes to the reference list. Select **Citation Check**, **Code Check** or both. Use **Download Word** on the same row to create a new document with the selected checks. Citation edits you exclude stay out of the download. Check the counts shown after export and open **Comments** in Word to see the full list.
- **Citation comments in Word.** Each highlighted claim gets a comment with its verdict and the assessment of each cited source. Suggested edits have separate comments. Excluding an edit keeps the assessment.
- **Code comments in Word.** When you run Code Check, each reviewed passage gets a comment explaining the finding. Select a file and line range in the comment to open the reviewed revision on GitHub when available. A code-only review also works without citation edits.
- **Reference checks.** Flags a source as retracted when Crossref lists a retraction, withdrawal, removal or expression of concern for it, or OpenAlex marks it retracted. Each reference is matched to its Crossref or OpenAlex record, and the Sources tab shows when no record is found, when the record behind a printed DOI is a different work, or when the matched record's year is more than a year out, its title clearly differs, or it has a DOI the reference does not print.
- **Fast rechecks.** After new sources or a new draft, only what changed is checked again.

## What it runs, sends and fetches

- **Word downloads.** Reports with **Download Word** contain the Word manuscript, including its metadata, embedded files, existing comments and tracked changes. Check these before sharing the HTML. Downloads are created in your browser and work offline.
- **Scientific reviews.** The local helper reads selected Git files and uses Pandoc for Markdown and LaTeX. It writes a review map, a JSON report and optionally an HTML paper. Both reports contain the reviewed excerpts. Keep them private unless you have permission to share them.
- **Runs.** Python scripts run in your selected environment. With your agreement the helper uses `pip` to install missing packages (`defusedxml`, `lxml`, `pymupdf` or `pypdf`) from PyPI (`pypi.org`). It can use `pdftotext`, `pdftoppm` and `tesseract` to read PDFs. When you add sources, a local helper serves the report on `127.0.0.1`. On a Mac it opens the file chooser through `osascript`. It stops when you finish, or after two hours of inactivity.
- **Sends.** Reference details only (titles, authors, DOIs), to find the sources: Crossref (`api.crossref.org`), OpenAlex (`api.openalex.org`), Europe PMC (`www.ebi.ac.uk`), arXiv (`arxiv.org`, `export.arxiv.org`), ERIC (`api.ies.ed.gov`, `files.eric.ed.gov`), Semantic Scholar (`api.semanticscholar.org`) and, if you set a contact email, Unpaywall (`api.unpaywall.org`). The email, when set, goes to these services as their contact address.
- **Fetches.** Full text from open-access copies, from addresses printed in a reference, and from files or addresses you provide.
- **Writes.** A `<paper>-check` folder next to your paper, and `~/.athetize/config.json` for settings.
- **Links.** The report links to `doi.org`, `scholar.google.com`, `search.worldcat.org`, `search.crossref.org`, `openalex.org` and `github.com`. Nothing is sent until you click.
- **AI access.** Athetize has no hooks, MCP servers, telemetry or bundled keys. Your chosen AI service sees the material you give it. The local review commands need no AI service.

See the [privacy policy](https://github.com/dividor/athetize-plugin/blob/main/docs/privacy.md). To report a vulnerability, see [SECURITY.md](https://github.com/dividor/athetize-plugin/blob/main/SECURITY.md).

## Help

- [Documentation](https://github.com/dividor/athetize-plugin/blob/main/docs/reference.md)
- [Report a problem](https://github.com/dividor/athetize-plugin/issues)

## License

[MIT](LICENSE)
