# Athetize Fact Checker

[![CI](https://github.com/dividor/athetize-plugin/actions/workflows/ci.yml/badge.svg)](https://github.com/dividor/athetize-plugin/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

*To athetize: to mark a passage as spurious or unsupported.*

Athetize checks a paper against its references, source code, equations, tests and
results. Read the paper with just the evidence you want to see. You can inspect
quotations and code at the reviewed revision or find claims affected by later
changes. Athetize helps screen a paper. A human reviewer still needs to assess
each finding.

![The report: a paper with each claim highlighted by its result](docs/images/report-highlights.png)

## Install

**Codex and ChatGPT desktop**

For clients that support local marketplaces, run these commands in a clone of this
repository with the Codex CLI installed.

```sh
codex plugin marketplace add "$PWD"
codex plugin add athetize@athetize-plugin
codex plugin list --marketplace athetize-plugin
```

After updating your local checkout, run `codex plugin add athetize@athetize-plugin`
again to refresh the installed copy. For a Git marketplace, first run
`codex plugin marketplace upgrade athetize-plugin`.

Start a new session in the project and ask Athetize to check a paper against its
source code. The portable plugin and Claude package share one skills directory
and Python helper. The local marketplace is tested with the Codex CLI. ChatGPT
desktop installation and hosted ChatGPT sessions still need independent testing.
A browser-only session cannot read your local repository without authorized access.

**Claude Code**

```
/plugin install athetize --marketplace dividor/athetize-plugin
```

On Claude Code older than 2.1.275, use two steps: `/plugin marketplace add dividor/athetize-plugin`, then `/plugin install athetize@athetize-plugin`.

**Claude desktop app (Cowork) and claude.ai**

Download [`athetize.zip`](https://github.com/dividor/athetize-plugin/releases/latest/download/athetize.zip), then go to **Customize > Plugins > Add > Upload plugin** and pick it.

An uploaded copy does not update itself. To get updates automatically, choose **Add marketplace** instead of Upload plugin, enter `dividor/athetize-plugin`, and turn on **Sync automatically**.

An organisation admin can add it for everyone under Organization settings, Plugins & skills.

**Without a marketplace**

The plugin is the [`athetize`](athetize) folder. Load a copy of it, or a zip of it, for one session:

```bash
claude --plugin-dir /path/to/athetize
```

The original citation workflow was tested in Claude Code and the Claude desktop
app. The scientific skills still need a signed-in Claude trial. We have not
verified the workflow in claude.ai chat.

**Requirements**

Python 3.9 or newer. Athetize also uses three small Python packages, `defusedxml`, `lxml` and `pypdf`, the ones Claude's own Word and PDF skills use. If any is missing, Claude offers to install it when a check starts.

## Check citations and optionally compare the paper with code

Ask Athetize to check the citations in your paper. Provide a folder of source PDFs
if you have one. To include code, name the local repository and the revision in
the same request. For example, “Check the references in study.md and compare the
methods with the code in ../model at HEAD. Give me one report.”

Open **Text**. Hover over a highlighted sentence or tap it to read the quoted
evidence. **Sources** lists the references and missing full texts. **Citation Check**
toggles the highlights. Turn on **Code Check** to see the implementation alongside them.
Select a code marker for the finding, the paper location and the source lines.
The **Code** tab beside **Sources** lets you browse the reviewed files. Use the
GitHub link beside a filename to open the full file at the reviewed commit.
Each control shows work already performed. Ask for a new check to add a layer.

To compare versions later, keep the review map and ask what changed after updating
the paper or repository. **Compare versions** shows differences from that review.
Supply settings and logs to check what ran in an experiment.

Code checks require Git, Python and `defusedxml`. Install Pandoc 3.8 for Markdown
display equations and for scientific reviews of Markdown or LaTeX papers.
Read the [review guide](https://github.com/dividor/athetize-plugin/blob/main/docs/scientific-review.md).

## Use

Ask Athetize to check your paper.

```text
Check the citations in draft.docx
```

Athetize reads the paper (Word, PDF, Markdown, LaTeX or text), downloads open-access copies of the sources, and asks you for the ones it could not get. You can point it at a folder of papers, pick files, or skip. Results go in a folder next to the paper:

- `report.html`: your paper with every claim highlighted, the evidence behind each result, and a Sources tab.
- A Word copy with each suggested edit as a tracked change and a comment that says why, for Word manuscripts.

## How it works

![How Athetize checks a paper: find the claims, look up each reference and flag retractions, download open-access sources, ask you for the rest, check each claim, build the report](docs/images/how-it-works.png)

## Example prompts

- "Check the paper against its references and the source code in this repository."
- "Which statements need review after the solver changed?"

- "Check the citations in draft.docx"
- "Add the sources in ~/Papers and update the report"
- "Open the report so I can add sources"
- "Suggest fixes and give me a Word version with tracked changes"
- "Which papers do I still need to download?"

To try it without a paper of your own, check the sample in [examples](examples/README.md).

## Features

- **Claim-by-claim checking.** Every cited claim is compared with the text of its source. Each result quotes the passage it rests on, and a script confirms that the quote is really in the source.
- **Finds the sources.** Downloads open-access copies, follows addresses printed in a reference, and looks on the web for reports that have no record in the academic indexes.
- **Uses your files.** Point it at a folder or pick files. Each one is read and matched to its reference by its content, whatever it is called.
- **Interactive report.** One HTML file: your paper with its figures and tables, claims highlighted by result, filters, a card for each claim, and a Sources tab where missing sources can be added.
- **Suggested edits.** Rewordings bounded by the evidence, and fixes to the reference list. View them in the report, or download a Word copy with tracked changes and comments.
- **Reference checks.** Flags a source as retracted when Crossref lists a retraction, withdrawal, removal or expression of concern for it, or OpenAlex marks it retracted. Each reference is matched to its Crossref or OpenAlex record, and the Sources tab shows when no record is found, when the record behind a printed DOI is a different work, or when the matched record's year is more than a year out, its title clearly differs, or it has a DOI the reference does not print.
- **Fast rechecks.** After new sources or a new draft, only what changed is checked again.

| Result | Meaning |
| --- | --- |
| Supported | A passage in the source backs the claim. |
| Partial | Partly backed, or the claim goes further than the source. |
| Not supported | The source does not back the claim, or contradicts it. |
| Can't verify | The source could not be read. Never guessed. |
| Uncited | A specific claim with no citation. |

A result that rests on an abstract only is marked provisional.

Click a claim for the analysis, the quoted passage and a suggested rewording:

![A claim's card: the result, the analysis and the evidence quoted from the source](docs/images/report-claim-card.png)

Switch to Suggested Edits to see every rewording and reference fix marked in the paper, as tracked changes:

![Suggested Edits: rewordings marked in the paper as tracked changes](docs/images/report-edits.png)

The Sources tab shows where each source's text came from and lets you add the missing ones:

![The Sources tab: each reference, where its text came from and the claims that cite it](docs/images/report-sources.png)

The Word copy, open in Microsoft Word:

![The Word copy: tracked changes with a comment explaining each one](docs/images/word-copy-in-word.png)

## What it runs, sends and fetches

- **Scientific reviews.** The local helper reads selected Git files and uses Pandoc for Markdown and LaTeX. It writes a review map, a JSON report and optionally an HTML paper. Both reports contain the reviewed excerpts. Keep them private unless you have permission to share them.

- **Runs.** Python scripts in `athetize/scripts` run in the environment you select. With your agreement, `pip` to install any of the three Python packages that are missing, from PyPI (`pypi.org`). If they are installed, the `pdftotext`, `pdftoppm` and `tesseract` tools to read PDFs. While you add sources from the report, a small web server on `127.0.0.1` that only the report page can reach; on a Mac it opens the system file chooser through `osascript`. It stops when you finish, or after two hours.
- **Sends.** Reference details only (titles, authors, DOIs), to find the sources: Crossref (`api.crossref.org`), OpenAlex (`api.openalex.org`), Europe PMC (`www.ebi.ac.uk`), arXiv (`arxiv.org`, `export.arxiv.org`), ERIC (`api.ies.ed.gov`, `files.eric.ed.gov`), Semantic Scholar (`api.semanticscholar.org`) and, if you set a contact email, Unpaywall (`api.unpaywall.org`). The email, when set, goes to these services as their contact address.
- **Fetches.** Full text from open-access copies, from addresses printed in a reference, and from files or addresses you provide.
- **Writes.** A `<paper>-check` folder next to your paper, and `~/.athetize/config.json` for settings.
- **Links.** The report links to `doi.org`, `scholar.google.com`, `search.worldcat.org`, `search.crossref.org`, `openalex.org` and `github.com`. Nothing is sent until you click.
- **Does not.** No hooks, no MCP servers, no telemetry, no bundled keys. Your chosen AI service sees the material you give it. The local review commands need no AI service.

See the [privacy policy](docs/privacy.md). To report a vulnerability, see [SECURITY.md](SECURITY.md).

## Troubleshooting

| Problem | What to do |
| --- | --- |
| A Python package is missing | Say Install when Claude offers it. To do it yourself: `pip install defusedxml lxml pypdf` |
| A claim says "can't verify" | Its source could not be read. Add it from the Sources tab, or tell Claude where the file is. |
| Few sources were downloaded | Many papers are not open access. Set a contact email in the report's Settings to also try Unpaywall, or add the files yourself. |
| No Word copy | It is made only when the paper is a Word file. |
| Something else | [Open an issue](https://github.com/dividor/athetize-plugin/issues). |

## Limitations

- The checking is done by AI and can be wrong. Read the quoted evidence before you change your paper.
- Without a source's text there is no result beyond "can't verify".
- Figures, tables and equations in sources are not interpreted, and scanned PDFs need OCR tools.

## More

- [docs/reference.md](docs/reference.md): every skill and agent, the files a check writes, and how results are kept honest.
- [CHANGELOG.md](CHANGELOG.md) and [CONTRIBUTING.md](CONTRIBUTING.md).

Development: `pip install -r requirements-dev.txt`, then `pytest`.

## License

[MIT](LICENSE)
