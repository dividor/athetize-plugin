# Examples

## Does the paper describe what the code does?

Open the repository in Claude Code or Codex with [Athetize installed](../README.md#install).
Use the [acoustics paper](acoustics/study.md), [filter](acoustics/filter.mjs),
[settings](acoustics/run.json) and [test](acoustics/filter.test.mjs).

> Check examples/acoustics/study.md against filter.mjs, run.json and filter.test.mjs in the same directory at HEAD. Use only those four files. Explain each finding and show the source lines in an HTML report.

Open **Text**, enable **Code Check** and select statement E. Compare the setting
with the branch in the filter. Open **Code** and search for `smooth` to approach
the same question from the files. The [answer key](acoustics/README.md) lists
the deliberately introduced discrepancies.

To run the filter test yourself from the repository root, use
`node --test examples/acoustics/filter.test.mjs`. The tests check the filter.
The separate review checks what the paper says about it.

## Bananas: a sample paper to try Athetize on

`bananas/` holds a short, made-up review paper about bananas. It exists so that you can see
what an Athetize check looks like without using a paper of your own. Some of its claims are
deliberately wrong.

| File | What it is |
| --- | --- |
| `banana_sample.md` | The paper's text: title, sections, figure captions and nine references |
| `fig1_trade.png`, `fig2_provitamin.png` | Its two figures, drawn from numbers in the cited sources |
| `banana_sample.docx` | The paper as a Word file, laid out like a paper with a SAMPLE watermark |
| `make_docx.py` | Rebuilds the Word file from the text and figures |

Ask Athetize to check the sample.

```text
Check the citations in examples/bananas/banana_sample.docx
```

The Word file is built from the text. After changing `banana_sample.md`, rebuild it; the
builder needs nothing beyond Python itself, and a test fails if the two fall out of step.

```bash
python3 examples/bananas/make_docx.py
```

### What the sample shows

Seven of the nine references are open-access papers that Athetize downloads by itself. One is a
report published on the web by the Food and Agriculture Organization, with its address printed
in the reference. One is a 1955 paper behind a paywall, for which only the abstract is available.

The claims were written to produce every kind of result:

- claims the cited source supports, such as the share of bananas that are traded
- claims that go further than the source, such as how long the wilt fungus survives in soil
- a claim the source contradicts, about fruit ripened with ethylene
- a claim that cites the wrong reference
- a claim with no citation at all
- a claim that rests on an abstract only, so its result is provisional
- a reference whose year is wrong in the reference list, which the check corrects

The picture of the Word copy in the main [README](../README.md) comes from a check of this paper.
