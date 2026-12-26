# Athetize Fact Checker

[![CI](https://github.com/dividor/athetize-plugin/actions/workflows/ci.yml/badge.svg)](https://github.com/dividor/athetize-plugin/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

*To athetize: to mark a passage as spurious or unsupported.*

Athetize helps you check a research paper before someone else does. It reads the
sources a paper cites and tells you whether they support what the paper says. If
the paper describes software, it also compares the text and equations with the
source code.

You get one report showing your paper with the results marked on it. Select any
mark to see the evidence. Athetize works with **Claude** and **OpenAI Codex**.

Want to see one first? Open the [demo report](https://www.astrobagel.com/apps/athetize-demo-report/) in your browser. It shows a citation and code check of a research paper, and there is nothing to install.

[Check citations](#check-citations) · [Check code](#check-code) · [Install](#install) · [Privacy](#what-it-runs-sends-and-fetches) · [Limitations](#limitations)

## Check citations

![Citation Check marks the sentences in a paper. Selecting one shows the passage from the cited source, then the suggested edits appear in the text.](docs/images/citation-check-demo.gif)

*The paper, sources and findings in this example are made up.*

Give Athetize your paper and ask it to check the citations.

```text
Athetize, check the citations in draft.docx
```

Athetize finds each claim that cites a source, downloads the open-access papers
and compares the two. For papers it can't download, it asks whether you have a
copy. Point it at a folder and it works out which file belongs to which reference.

Each claim is then marked with a result.

| Result | Meaning |
| --- | --- |
| Supported | A passage in the source backs the claim. |
| Partial | The source supports only part of the claim, or the wording goes too far. |
| Not supported | The source does not back the claim, or contradicts it. |
| Abstract only | Only the abstract of a cited paper was available. |
| Can't verify | The source is missing, unreadable or inconclusive. |
| Uncited | A specific claim has no citation. |

Every quotation is searched for in the source text, so a result can't rest on a
passage that isn't there. Athetize also warns you about retracted papers and
mistakes in the reference list.

If a claim goes too far, Athetize can suggest wording that fits the evidence.
For a Word manuscript, **Download Word** gives you a copy with the edits as
tracked changes and a comment explaining each result. Your original file is not
changed.

![The Word copy: tracked changes with a comment explaining each one](docs/images/word-copy-in-word.png)

<details>
<summary>How the citation check works, step by step</summary>

![How Athetize checks a paper: find the claims, look up each reference, download open-access sources, ask you for the rest, check each claim, build the report](docs/images/how-it-works.png)

</details>

## Check code

![Code Check marks a sentence and two equations. Selecting each mark shows the matching lines of source code and whether they agree with the paper.](docs/images/code-check-demo.gif)

*The paper, station log and code in this example are made up.*

Give Athetize the paper and the code it describes. The code can be a folder or a
GitHub repository.

```text
Athetize, check paper.pdf and ./model
```

This checks the citations and the code together. Say "code only" to skip the
citations.

Code Check looks for statements about how the software works, how it was set up
and how it processed data. It finds the lines that carry them out and compares
the equations, constants, units and settings. Select a mark to read the
explanation beside the code. When the code is on GitHub, the line numbers link to
the exact version that was reviewed. You can also start from the **Code** tab and
find the parts of the paper that describe a file.

The code shows what the software can do. To check what happened in a particular
run, include its settings, logs and outputs. The [code review guide](docs/scientific-review.md)
explains how to do this and how to compare a later version.

## Example prompts

- "Check the citations in draft.docx and suggest edits with tracked changes."
- "Compare the equations in study.md with the solver in ../model. Check the units and signs."
- "Add the sources in ~/Papers and update the report."
- "Open the report."

To try Athetize without a paper of your own, use the [sample papers and code](examples/README.md).

## Install

The easiest way is to add this repository as a plugin marketplace. Use a session
that can read your files and run commands on your computer.

### Claude Code

Enter these commands in Claude Code.

```text
/plugin marketplace add dividor/athetize-plugin
/plugin install athetize@athetize-plugin
```

### Claude desktop

In Cowork, choose **Customize > Plugins > Add > Add marketplace**. Select
**Add from a repository**, enter `dividor/athetize-plugin` and install **Athetize
Fact Checker**.

You can also upload [athetize.zip](https://github.com/dividor/athetize-plugin/releases/latest/download/athetize.zip)
with **Customize > Plugins > Add > Upload plugin**. Check the
[release notes](https://github.com/dividor/athetize-plugin/releases/latest) first.
Version 0.8.11 checks citations only, and code checks need 0.9 or later.

### Codex

Run these commands in a terminal, then start a new Codex session in your paper's folder.

```sh
git clone https://github.com/dividor/athetize-plugin.git
cd athetize-plugin
codex plugin marketplace add "$PWD"
codex plugin add athetize@athetize-plugin
```

To use Codex in the ChatGPT desktop app, follow [OpenAI's local marketplace instructions](https://developers.openai.com/plugins/build/plugins)
with the same folder.

### What we have tested

We have run citation checks in Claude Code and Claude desktop, and a combined
citation and code check in Claude Code. We have tested installation with the Codex
command line. We have not yet tested the ChatGPT desktop app or ChatGPT on the web.

### Requirements

You need Python 3.9 or newer. Athetize asks before installing any missing Python
packages. Code checks also need Git, and Pandoc 3.8 if the paper is in Markdown or
LaTeX. Papers can be Word, PDF, Markdown, LaTeX or plain text. See the
[full requirements](docs/reference.md#requirements-in-detail).

## What it runs, sends and fetches

Your paper is not sent to the services Athetize uses to look up references. They
receive reference details, such as titles, authors and DOIs, and your contact email
if you set one. The AI service you use, such as Claude or Codex, does see the
material you give it. The report is
a file on your computer. It can contain your manuscript and excerpts from sources,
so check what's in it before you share it.

<details>
<summary>Everything it runs, sends, fetches and saves</summary>

- **Word downloads.** Reports with **Download Word** contain the Word manuscript, including its metadata, embedded files, existing comments and tracked changes. Check these before sharing the HTML. Downloads are created in your browser and work offline.
- **Scientific reviews.** The local helper reads selected Git files and uses Pandoc for Markdown and LaTeX. It writes a review map, a JSON report and optionally an HTML paper. Both reports contain the reviewed excerpts. Keep them private unless you have permission to share them.
- **Runs.** Python scripts run in your selected environment. With your agreement the helper uses `pip` to install missing packages (`defusedxml`, `lxml`, `pymupdf` or `pypdf`) from PyPI (`pypi.org`). It can use `pdftotext`, `pdftoppm` and `tesseract` to read PDFs. When a report opens, a local helper serves it on `127.0.0.1`. On a Mac it opens the file chooser through `osascript`. It stops when you finish, or after two hours of inactivity.
- **Sends.** Reference details only (titles, authors, DOIs), to find the sources: Crossref (`api.crossref.org`), OpenAlex (`api.openalex.org`), Europe PMC (`www.ebi.ac.uk`), arXiv (`arxiv.org`, `export.arxiv.org`), ERIC (`api.ies.ed.gov`, `files.eric.ed.gov`), Semantic Scholar (`api.semanticscholar.org`) and, if you set a contact email, Unpaywall (`api.unpaywall.org`). The email, when set, goes to these services as their contact address.
- **Fetches.** Full text from open-access copies, from addresses printed in a reference, and from files or addresses you provide.
- **Writes.** A `<paper>-check` folder next to your paper, and `~/.athetize/config.json` for settings.
- **Links.** The report links to `doi.org`, `scholar.google.com`, `search.worldcat.org`, `search.crossref.org`, `openalex.org` and `github.com`. Nothing is sent until you click.
- **AI access.** Athetize has no hooks, MCP servers, telemetry or bundled keys. Your chosen AI service sees the material you give it. The local review commands need no AI service.

</details>

See the [privacy policy](docs/privacy.md). To report a vulnerability, see [SECURITY.md](SECURITY.md).

## Limitations

The checking is done by AI and it makes mistakes. Read the quoted evidence before
you change your paper.

Athetize can only judge a citation if it has the source. Many papers are not open
access, so expect to add some yourself. It does not interpret figures, tables or
equations in the cited papers. Scanned PDFs need text recognition first.

Code that matches the paper does not prove that an experiment ran with those
settings.

## Troubleshooting

| Problem | What to do |
| --- | --- |
| A Python package is missing | Ask Athetize to check the environment and approve installation of the missing packages. |
| A claim says "can't verify" | Its source could not be read. Add it from the Sources tab, or tell Athetize where the file is. |
| Few sources were downloaded | Many papers are not open access. Set a contact email in the report's Settings to also try Unpaywall, or add the files yourself. |
| No Word copy | Provide the Word manuscript or a matching Word copy of the reviewed PDF. After export, reopen the local report and select **Download Word**. |
| Something else | [Open an issue](https://github.com/dividor/athetize-plugin/issues). |

## More

The [reference guide](docs/reference.md) covers every skill, the files a check
writes and how results are kept honest. See the [changelog](CHANGELOG.md) for
what's new. To contribute, start with [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
