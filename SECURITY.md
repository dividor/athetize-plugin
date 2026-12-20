# Security Policy

Athetize runs in Claude and Codex. The skills and Python helper use the permissions you grant in the selected environment. This page explains how to report a problem and how Athetize handles untrusted material.

## Reporting Security Vulnerabilities

If you discover a security vulnerability in this project, please report it responsibly:

1. **Do NOT** create a public GitHub issue for security vulnerabilities
2. Report it privately through GitHub: the repository's **Security** tab, then **Report a vulnerability** ([direct link](https://github.com/dividor/athetize-plugin/security/advisories/new))
3. Include steps to reproduce the issue
4. Allow reasonable time for the issue to be addressed before public disclosure

We aim to acknowledge security reports within 48 hours and provide a fix timeline within 7 days.

## Supported Versions

Only the latest released version receives security fixes.

## What the Plugin Does and Does Not Do

- **No credentials.** The plugin bundles no keys, asks for none, and never enters passwords, solves captchas or buys access. The only setting it stores is an optional contact email in `~/.athetize/config.json`, readable only by the user.
- **No background activity.** There are no hooks, MCP servers or scheduled tasks. Scripts run only when a skill calls them.
- **Reference lookups.** The helper sends reference metadata and an optional contact email to the services in the README. Your chosen AI client can process the documents and code you supply under its own terms. See [privacy](docs/privacy.md).
- **Code checks.** The review commands read Git files without executing the reviewed project. Inspect tests and authorize execution separately. Reports, maps and CI artifacts may expose private passages or code.
- **Lawful sources only.** Full text comes from open-access routes, from files and URLs the user provides, or from the user's own browser session. The plugin does not work around paywalls or bot checks.

## Protections in the Code

| Risk | Protection |
|---|---|
| A reference or redirect pointing at a local file or another protocol | `scripts/pl_http.py` is the only network path. It fetches `http` and `https` only and has no file, ftp or data handlers. |
| Interception of downloads | TLS certificates are verified. |
| Automated browsing | The scripts drive no browser and bundle no browser automation. Pages that need one are opened by the client's available browser tools in the person's browser, through the `fetch-sources` skill. |
| Oversized downloads | Responses are capped at 60 MB. |
| Malicious XML in a Word or XML file (entity expansion, external entities) | Parsed with `defusedxml`; the Word export parses with entity resolution and network access switched off. |
| Shell injection through file names | External tools (`pdftotext`, `pdftoppm`, `tesseract`) are called with argument lists, never through a shell. |
| Script injection into the report | The reader displays values as text. The helper restricts manuscript markup, embeds local images and checks links. |
| Prompt injection from paper, source or web text | Every skill and agent is told to treat that text as data and ignore instructions in it. Subagents get the fewest tools they need. Citation verdicts based on source text must quote the source, and a script checks each quote is really there. |
| A wrong paper being downloaded | A downloaded file is kept only if its text matches the reference title; links from a doubtful metadata match are not used. |

Prompt-injection defences reduce risk but cannot remove it. Review what your client proposes to run, especially when checking documents from people you do not know.

## Automated Security Scanning

Every commit and pull request runs:

- **Bandit** (static analysis; medium and high findings fail the build, with no skipped checks)
- **detect-secrets** and **Gitleaks** (secret scanning)
- **pip-audit** (known vulnerabilities in dependencies)
- **CycloneDX** (software bill of materials)
- **Dependabot** (monthly dependency and GitHub Actions updates)

See [CONTRIBUTING.md](CONTRIBUTING.md#-security) for the rules contributors follow.
