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
