# Privacy policy

You can run Athetize locally or use its skills in a compatible AI client.
Only provide private material to a client approved for that material.

## Scientific reviews

The inventory, record, refresh and review commands run locally. They read the manuscript, selected
Git repositories and any citation workspace you supply. Pandoc converts Markdown and LaTeX
with file access restricted. The helper embeds local figures and checks source snippets
without executing the project. The JSON map contains passage text, paths and reasoning.
The audit and HTML paper also contain code excerpts and may contain private data.
Delete those files separately. Git history, AI conversations and CI artifacts have their
own retention settings. Do not publish them without checking permissions.
Links to GitHub open only when clicked. No hosted service is required for these commands.

## Citation checks in Claude and Codex

- **The plugin's author collects nothing.** There is no telemetry, no account, no analytics and no server run by the author. Nothing about you or your papers is sent to the author.
- **Your AI client processes the material you provide.** The client may send manuscript text, sources and code to its model service under your account or organization settings. Check those settings before granting access.
- **Reference lookups.** The Python helper sends titles, authors and DOIs to the indexes below. It includes your contact email if you set one. It does not send the manuscript or code to those indexes.
- **Results and settings.** The helper writes results beside the paper and settings to `~/.athetize/config.json` in the environment where commands run. Delete those files when you no longer need them.
- **Not directed at children.** The plugin is a tool for authors, reviewers and editors.

Questions: [open an issue](https://github.com/dividor/athetize-plugin/issues). To report a vulnerability, see [SECURITY.md](../SECURITY.md).

## In detail

What the plugin runs, sends, fetches and writes:

- **Runs in the selected environment.** Python scripts in `athetize/scripts/`. If installed, they call the `pdftotext`, `pdftoppm` and `tesseract` command-line tools to read PDFs. They do not drive a browser and bundle no browser automation. The subagents are instructed to run only the `pl.py` helper.
- **Package installation.** With your agreement, the helper uses `pip` to install missing packages (`defusedxml`, `lxml`, `pymupdf` or `pypdf`) from PyPI (`pypi.org`).
- **Model access.** Local scripts can rebuild a recorded review without an AI service. Asking Claude or Codex to produce new assessments gives that client access to the relevant material.
- **PDF manuscripts.** The helper keeps a private copy as `manuscript.pdf` in the check folder. It renders detected equations, figures and tables locally and embeds those images in the report.
- **Files in the workspace.** The copies of the manuscript and your sources that the scripts work on. Results are written to the `<paper>-check/` folder next to the paper; settings go to `~/.athetize/config.json`.
- **Sent out.** Only reference metadata (titles, authors, DOIs) and, if you set one, your contact email as the polite-use identifier. It goes to Crossref (`api.crossref.org`), OpenAlex (`api.openalex.org`), Europe PMC (`www.ebi.ac.uk`), arXiv (`arxiv.org`, `export.arxiv.org`), ERIC (`api.ies.ed.gov`, `files.eric.ed.gov`), Semantic Scholar (`api.semanticscholar.org`) and Unpaywall (`api.unpaywall.org`). `pl.py doctor` sends one test query to each service to see whether it is reachable.
- **Fetched.** Full text only from open-access routes (arXiv, Europe PMC, ERIC full text, publisher-declared open links via OpenAlex, Unpaywall and Semantic Scholar, URLs printed in the reference), from files and URLs you provide, or through your own browser session with `fetch-sources`. Nothing goes through paywall workarounds, mirrors or bot-check evasion, and the skills never ask the client to enter credentials, solve captchas or buy access for you.
- **Checked before use.** A downloaded PDF or page is kept only if its text matches the reference title, and links from a doubtful metadata match are not used.
- **Network hardening.** The scripts fetch `http` and `https` URLs only, verify TLS certificates, cap response sizes, and parse XML from Word and XML files with `defusedxml`.
- **Word downloads.** When the report offers **Download Word**, the HTML includes the Word manuscript’s contents, including metadata, media, embedded files, comments and revision history. For a PDF, Athetize makes the Word copy from the text it checked and pictures of the formulas, figures and tables, and keeps it in the check folder as `manuscript_from_pdf.docx`. Anyone with the HTML can recover these and choose either check. Changing the selection affects only the document created in the browser. Check the manuscript before sharing the HTML.
- **Report.** The HTML file includes the reviewed text and evidence. The reader displays text and sanitized manuscript markup offline. Following an external link opens the destination in your browser.
- **Local helper that shows the report.** `pl.py open` opens the finished report in your browser from `127.0.0.1`, so the page can show your saved sources and hand over the files you choose. While it runs, its address is kept in `.report-address.json` in the check folder, readable only by you. Saved web pages are shown with their scripts turned off. It listens on your own computer only, puts a random token in its address, refuses requests whose Host or Origin is not the helper itself, accepts only the file types Athetize reads (up to 300 MB each) and stops when you finish or after two hours without activity. On a Mac it can open the system's file chooser, through `osascript`, when you press Add sources, and it reads only what you pick there. The helper copies the selected files into the check folder for review. The page's Settings can save or remove your contact email through the helper; only a plain address is accepted, it is stored in `~/.athetize/config.json`, and the page is only ever shown it with the name masked. The report page talks to this helper and to nothing else.
- **Links for you to click.** The report and the download list link each reference to its DOI (`doi.org`), your library proxy if you set one, and, for references without a link, Google Scholar (`scholar.google.com`) and WorldCat (`search.worldcat.org`) searches. On the Sources page, "Found in Crossref" and "Found in OpenAlex" link to the record there (`search.crossref.org`, `openalex.org`), and the information panel links to this repository (`github.com`). They are plain links: nothing is sent until you click one.
- No keys or credentials are bundled, and the plugin asks for none.

See [SECURITY.md](../SECURITY.md) for how to report a vulnerability.
