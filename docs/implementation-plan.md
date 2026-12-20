# How Athetize will check scientific claims

## Phase 0. Keep one engine in this repository

Keep the MIT-licensed engine in `athetize/scripts`. The released zip already includes
that directory. The CLI, local plugins, CI and a future web adapter can run the same
version of `pl.py`. The web app already has document offsets, a model provider,
per-reference judgments and a review UI. Let it translate between its document IDs
and the engine's JSON. Keep credentials, provider calls and user sessions in the app.
Do not copy private application or research code into this project.

Keep the existing citation workspace. `check-paper` assigns paragraph and claim IDs,
`resolve` obtains reference records, and `prepare` selects passages and uses claim
and evidence hashes to avoid repeat work. `verify` locates quotes and limits verdicts
to what the available source can show. `build` combines per-reference findings and
preserves the Word suggestion workflow. A code review must never alter these verdicts.

Use a separate review JSON file per paper under a user-chosen versioned directory.
Keep repository locations on the command line. The review stores logical repository
names, revision IDs, paths and line ranges, with fingerprints and reviewer reasoning.
Read source from local Git objects. Keep full excerpts in the generated private
reader. Sharing a reader discloses those excerpts. An authorized checkout containing
the pinned objects is required to rebuild it. Keep downloads and credentials out of Git.

The prototype combines a manuscript, text-to-source mappings and pinned excerpts.
Separate a statement's identity from its content. Keep earlier IDs when an exact
passage moves uniquely. Expose uncertain matches for review. Never infer a verdict
from an intact excerpt. Treat the experiment revision and reviewed revision separately.
The private integration stays outside this repository. Distribution requires permission.

Preserve the plugin ID, marketplace name, Claude folder and release filename.
Follow [Anthropic's manifest](https://code.claude.com/docs/en/plugins-reference)
and the [OpenAI package guide](https://developers.openai.com/plugins/build/plugins).
Use separate discovery metadata and shared skills. Local checks need no server.
A remote [MCP connection](https://developers.openai.com/plugins/deploy/connect-chatgpt)
would need a reachable endpoint and an explicit data-sharing decision. Never upload
an unpublished manuscript to make a local workflow available online.

## Work and acceptance checks

- [x] 0. Rename the repository and verify Git resolution and the release redirect.
  Check both article copies. The website change awaits review. On 2026-12-19 all
  247 existing tests and all pre-commit checks passed on Python 3.11. Only the
  homepage changed in the two affected golden records.
- [x] 1. Inventory prose, math, captions and table rows. Validate review metadata,
  pin evidence in multiple repositories, compare revisions, handle ambiguous moves
  and produce an offline paper. Compare against the private prototype locally.
- [x] 2. Teach the reviewer to trace the actual run, conditions and equations.
  Test wrong constants, signs, factors, units, switches, boundary conditions and absent
  behavior. Measure false positives and negatives independently of structural checks.
- [x] 3. Add citation and change markers, filters, accessible dialogs and direct
  links. Check quotation rejection, abstract restrictions and citation-only output.
  Check a Word export for tracked edits. Visual inspection in Word remains open.
- [x] 4. Validate both plugin packages, install in isolated homes and exercise each
  available client. Check updates from an earlier marketplace installation. Provide
  a reusable workflow that emits a review even when validation fails.
- [x] 5. Add tests and results as independent assessments. Track declared callers,
  configuration, datasets and analysis dependencies. Compare a second scientific
  project with different source and manuscript formats. Keep hosted services optional.
  Defer the private web adapter to a separate integration.

## Risks to check before release

Repeated text can invalidate automatic matches. An unchanged routine can run under
different settings. A model may mistake an implementation for proof of its use.
Missing history, incomplete source access and unreviewed run records must stay
visible. Require a reviewer for changed scientific judgments. Keep generated
artifacts private until the owner has checked their contents and distribution rights.

## Engine milestone on 2026-12-19

The CLI now inventories manuscripts, records fingerprints, compares revisions and
builds an offline reader. Original private mappings were compared locally against
the new inventory and Git objects. All 712 passage fingerprints, 618 excerpts and
their pinned links matched. This measured mapping fidelity only. The reader marked
633 judgments unresolved and retained interpretation labels for the rest.
No private content is included. Both Python 3.9 and 3.11 passed 256 tests.
Local browser checks covered the original and new readers, hidden and visible
markers and the source dialog. File renames, arbitrary typesetting, changes outside
declared evidence and automatic migration of reviewed replacements remain open.

## Scientific review and packaging milestone on 2026-12-19

- [x] The code and equation skills follow actual run settings and compare terms.
  A single blinded trial on the synthetic JavaScript signal filter found all eight
  planted errors and accepted four controls. That gives zero false positives and
  zero false negatives on this fixture only. See the acoustics example for details.
- [x] The reader combines validated citations with code (including equations), tests,
  results and change markers. A changed dependency leaves its own layer open after
  refresh even when another assessment remains current. The original stays intact.
- [x] A second, independent Python project supplied 56 passages and four excerpts.
  One calculation was traced through its implementation and tests. All 56 passages
  remained open, including that calculation because test coverage was partial.
- [x] Both marketplace installations succeeded in isolated CLI profiles. The reusable
  action and positive fixture ran locally without a model. Python 3.9 and 3.11
  passed 261 tests. The Word sample produced one requested tracked edit and comment.
- [ ] Confirm hosted clients, signed-in Claude execution, visual Word output and the
  private web app integration before claiming those environments are validated.
  The current integration boundary for the app is the CLI and its JSON files.

## Integration checks on 2026-12-19

- The private paper rebuilt byte for byte. Its 145 external article links and
  all 202 reaction row assignments matched the previous reader. The map and
  reports stay local. The original research repository remains unchanged.
- The combined demo showed separate citation, code, mathematics, tests, results
  and changes controls at 375 and 1,130 pixels wide. The filter isolated the
  incorrect peak. A second model trial identified both citation discrepancies
  and accepted both controls. All four quotations passed the helper's checks.
- A local Claude marketplace upgraded from 0.8.11 to 0.9.0. The Codex CLI installed
  and refreshed the Git marketplace. Both installed helpers returned identical
  reports for the positive example. The GitHub Action passed and the downloaded
  HTML opened offline. The sample Word file contained the expected insertion
  and comment. This was a targeted export check on one uncited sentence.
- The desktop and hosted clients, authenticated Claude session, visual inspection
  in Word and private app adapter remain unverified. No hosted service is needed
  to build existing reviews. The action needs access to the cited Git revisions.
  No evaluation here establishes performance on an arbitrary research paper.
- Local runs passed 265 tests on both Python 3.9 and 3.11 after adding regression
  tests for manuscript links, reader navigation, restored passages and citation
  judgments. All pre-commit checks passed.

## Reader corrections on 2026-12-19

The scientific reader now uses the citation report's icon, wordmark and palette.
The private import distinguishes background links from links awaiting assessment.
Neither category is proof of agreement or contradiction. The reader keeps the
manuscript's typeset equations in the dialog. I opened all 64 equation dialogs
in the private paper. Desktop and mobile browser tests cover layer controls,
the marker key, filtering, table rows, math and dismissal inside and outside
the dialog. The imported verdicts and source fingerprints remain unchanged.
