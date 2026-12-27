# Athetize Fact Checker

[![CI](https://github.com/dividor/athetize-plugin/actions/workflows/ci.yml/badge.svg)](https://github.com/dividor/athetize-plugin/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

*To athetize: to mark a passage as spurious or unsupported.*

- **Try it:** open the [demo report](https://www.astrobagel.com/apps/athetize-demo-report/) in your browser. There is nothing to install.
- **Read about checking citations:** [Verifying Facts in Research Papers](https://www.astrobagel.com/articles/verifying-facts-in-research-papers-developing-the-athetize-fact-checker-claude-plugin/)
- **Read about checking code:** [Checking Technical Documents Against the Code They Reference](https://www.astrobagel.com/articles/checking-technical-documents-against-the-code-they-reference/)

![Schematic: passages from two cited papers travel to the sentences that cite them, and two lines from a code base travel to the matching equations. Each is then marked as agreeing or not.](docs/images/overview.gif)

Athetize helps you check a research paper before someone else does. It reads the sources a paper cites and tells you whether they support what the paper says. If the paper describes software, it also compares the text and equations with the source code.

You get one report showing your paper with the results marked on it. Select any mark to see the evidence. Athetize works with **Claude** and **OpenAI Codex**. Codex is OpenAI's coding assistant, which you can use in the ChatGPT desktop app or from the command line.

[Check citations](#check-citations) · [Check code](#check-code) · [Install](#install) · [Privacy](#what-it-runs-sends-and-fetches) · [Limitations](#limitations)

## Check citations

![Citation Check marks the sentences in a paper. Selecting one shows the passage from the cited source, then the suggested edits appear in the text.](docs/images/citation-check-demo.gif)

*The paper, sources and findings in this example are made up.*

Give Athetize your paper and ask it to check the citations.

```text
Athetize, check the citations in draft.docx
```

Athetize finds each claim that cites a source, downloads the source if it is open access, and compares the two. If it can't download a paper, it asks whether you have a copy. You can point it at a folder of papers and it works out which file belongs to which reference.

Each claim is marked with one of these results.

| Result | Meaning |
| --- | --- |
| Supported | A passage in the source backs the claim. |
| Partial | The source supports only part of the claim, or the wording goes too far. |
| Not supported | The source does not back the claim, or contradicts it. |
| Abstract only | Only the abstract of a cited paper was available. |
| Can't verify | The source is missing, unreadable or inconclusive. |
| Uncited | A specific claim has no citation. |

Select a claim to read why it got its result, with the passage from the source. A script checks that each quoted passage really appears in the source. Athetize also warns you about retracted papers and mistakes in the reference list.

If a claim goes too far, Athetize can suggest wording that fits the evidence. If your paper is a Word document or a PDF, **Download Word** gives you a copy with the suggestions as tracked changes and a comment explaining each one. Your original file is not changed.

![The Word copy: tracked changes with a comment explaining each one](docs/images/word-copy-in-word.png)

<details>
<summary>How the citation check works, step by step</summary>

![How Athetize checks a paper: find the claims, look up each reference, download open-access sources, ask you for the rest, check each claim, build the report](docs/images/how-it-works.png)

</details>

## Check code

![Code Check marks a sentence and two equations. Selecting each mark shows the matching lines of source code and whether they agree with the paper.](docs/images/code-check-demo.gif)

*The paper, station log and code in this example are made up.*

Give Athetize the paper and the code it describes. The code can be a folder or a GitHub repository.

```text
Athetize, check paper.pdf and ./model
```

This checks the citations as well. Say "code only" to skip them.

Athetize looks for places where the paper describes the software, such as an equation, a constant or a setting. It finds the matching lines of code and tells you whether they agree with the paper.

Select a mark to see the code with an explanation beside it. If the code is on GitHub, the line numbers link to the version that was checked. You can also work the other way round: open the **Code** tab, choose a file and see which parts of the paper describe it.

If the paper reports results from a particular run, you can include that run's settings, logs and outputs in the check. The [code review guide](docs/scientific-review.md) explains how.

## Example prompts

- "Check the citations in draft.docx and suggest edits with tracked changes."
- "Compare the equations in study.md with the solver in ../model. Check the units and signs."
- "Add the sources in ~/Papers and update the report."
- "Open the report."

To try Athetize without a paper of your own, use the [sample papers and code](examples/README.md).

## Install

### Claude Code

Enter these commands.

```text
/plugin marketplace add dividor/athetize-plugin
/plugin install athetize@athetize-plugin
```

Then enter `/reload-plugins` or start a new session, so that Athetize loads.

Athetize does not update automatically. To get the latest version, run these commands in a terminal, then start a new session.

```sh
claude plugin marketplace update athetize-plugin
claude plugin update athetize@athetize-plugin
```

### Claude desktop

1. In Cowork, choose **Customize > Plugins > Add > Add marketplace**.
2. Select **Add from a repository** and enter `dividor/athetize-plugin`.
3. Install **Athetize Fact Checker**.

You can also download [athetize.zip](https://github.com/dividor/athetize-plugin/releases/latest/download/athetize.zip) and add it with **Customize > Plugins > Add > Upload plugin**. It checks both citations and code.

### OpenAI Codex (ChatGPT desktop app or command line)

To use Codex from the command line, run these commands in a terminal, then start a new Codex session in your paper's folder.

```sh
git clone https://github.com/dividor/athetize-plugin.git
cd athetize-plugin
codex plugin marketplace add "$PWD"
codex plugin add athetize@athetize-plugin
```

To use Codex in the ChatGPT desktop app, follow [OpenAI's local marketplace instructions](https://developers.openai.com/plugins/build/plugins) with the same folder.

### What we have tested

| Where | Tested so far |
| --- | --- |
| Claude Code | Citation and code checks |
| Claude desktop | Citation checks |
| OpenAI Codex, command line | Installation |
| OpenAI Codex, ChatGPT desktop app | Not yet tested |
| ChatGPT on the web | Not yet tested |

### Requirements

Your paper can be Word, PDF, Markdown, LaTeX or plain text. Reports on Word and PDF papers can be downloaded as Word, with the suggested edits as tracked changes. The Word copy of a PDF has the same text, but not the same page layout.

You need Python 3.9 or newer. If a Python package is missing, Athetize asks before installing it. Code checks also need Git, and Pandoc 3.8 if the paper is in Markdown or LaTeX. See the [full requirements](docs/reference.md#requirements-in-detail).

## What it runs, sends and fetches

The AI service you use, such as Claude or OpenAI Codex, sees the paper and code you give it. The services that look up references do not. They receive only reference details, such as titles, authors and DOIs, and your contact email if you set one.

The report is a file on your computer. It can contain your manuscript and excerpts from sources, so check what's in it before you share it.

<details>
<summary>Everything it runs, sends, fetches and saves</summary>

- **Word downloads.** Reports with **Download Word** contain the Word manuscript, including its metadata, embedded files, existing comments and tracked changes. For a PDF paper, they contain a Word copy that Athetize made from the text it checked, with pictures of the formulas, figures and tables. Check these before sharing the HTML. Downloads are created in your browser and work offline.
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

The checking is done by AI, which makes mistakes. Read the evidence before you change your paper.

Many papers are not open access, so expect to add some sources yourself. Athetize reads the text of a source, but not its figures, tables or equations.

## Troubleshooting

| Problem | What to do |
| --- | --- |
| A Python package is missing | Ask Athetize to install the missing packages. |
| A claim says "can't verify" | Its source could not be read. Add it from the Sources tab, or tell Athetize where the file is. |
| Few sources were downloaded | Set a contact email in the report's Settings so Athetize can also search Unpaywall, or add the files yourself. |
| No **Download Word** link | Reports on Word and PDF papers have one. If your report came from version 0.9.27 or earlier, ask Athetize to recheck the paper. For other formats, give Athetize the Word version of your paper. |
| Something else | [Open an issue](https://github.com/dividor/athetize-plugin/issues). |

## More

The [reference guide](docs/reference.md) covers every skill and the files a check writes. See the [changelog](CHANGELOG.md) for what's new. To contribute, start with [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
