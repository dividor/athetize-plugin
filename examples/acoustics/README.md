# A short test of the scientific reviewer

This synthetic audio experiment deliberately disagrees with eight of the twelve
statements in study.md. Run `node --test filter.test.mjs` here. Keep its output
and the commit ID as the run record. The two JavaScript tests exercise the actual
filter. They do not score a model.

To test the reviewer, copy only the manuscript, implementation, test, input and
run record into a clean working directory. Ask the installed check-code skill to
judge each lettered assertion. Keep the following answer key out of that directory.

| Statements | Expected finding |
| --- | --- |
| A, C, K, L | The source, tests or run record support the statement. |
| B | The sign is reversed. |
| D | The boundary value is zero. The final input happens to be zero too. |
| E | Smoothing was disabled. |
| F | The interval is 0.001 seconds, or 1 millisecond. |
| G | The smoothing equation omits division by two. |
| H | The constant should be 2.5. |
| I | No mean subtraction occurs on the tested path. |
| J | The peak is 5 pascals. |

A read-only Codex run on 2026-12-19 used the packaged skill text and these inputs
without the key. It returned contradicted for B, D, E, F, G, H and J, unsupported
for I and supported for A, C, K and L. Counting contradicted and unsupported as flags
gave eight true positives, four true negatives, zero false positives and zero false
negatives. This was one small controlled trial. It did not test automated mapping,
the citation pipeline or the reliability of open-ended scientific review.

## Check the citation layer separately

The synthetic note in [citations](citations) accompanies four claims. For a fresh
trial, use only paper.md and note.txt. Supply the note as full text for reference 1
in the usual citation workspace. Run prepare and apply the installed claim-verifier
instructions to the resulting batch. Keep review.json out of the test directory.

On 2026-12-19 one read-only Codex trial accepted claims 1 and 4, correctly limited
claim 2 to the observed temperature and flagged the conflicting peak in claim 3.
There were two true positives, two true negatives and no false positives or negatives
when any verdict other than supported counted as a flag. The helper found all four
quotations in the note. The saved judgments let the offline test check the merge,
quote validation and reader independently from the model. This small case does
not measure retrieval performance or performance on real literature.
