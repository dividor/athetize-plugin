"""Check citation placement, source lines and offline math in the shared reader."""

from __future__ import annotations

import pytest

import pl_ingest
from pl_manuscript import display_equations, read_paper
from pl_overlay_citations import _locate
from pl_science import _combine_equations
from pl_xml import parse_xml


def test_markdown_contents_table_citations_and_reference_subheadings(tmp_path):
    paper = tmp_path / "sample.md"
    paper.write_text(
        "- **[References](#references)**\n\n## Analysis\n\n"
        "| Gas | Source |\n|---|---|\n| O₂ | Lee (2025) |\n| | Garcia (2026) |\n\n"
        "## References\n\n### Articles\n\n[Lee](https://example.org/10.1/(a)b).\n\n"
        "## Author notes\n\nFinish this section.\n",
        encoding="utf-8",
    )
    rows = pl_ingest.ingest(paper)["paragraphs"]
    assert [r["text"] for r in rows if r["kind"] == "reference"] == ["Lee."]
    assert rows[0]["kind"] == "other"
    assert rows[-1]["kind"] == "body"
    assert rows[2]["text"] == "O2 | Lee (2025)"
    article = read_paper(paper, group_rows=True)
    assert len(article.references) == 1
    assert (article.items[0]["start"], article.items[0]["end"]) == (7, 8)
    assert article.items[-1]["start"] == 18


def test_citation_locations_use_normalized_text_and_reject_collisions():
    row = {"text": "O₂ | Lee (2025)"}
    claim = {"text": "O2 | Lee (2025)", "id": "c1"}
    assert _locate([row], claim) is row
    with pytest.raises(ValueError, match="uniquely"):
        _locate([row, {"text": claim["text"]}], claim)


def test_display_equations_keep_fraction_and_integral():
    markup = display_equations([r"$$F=\tfrac12 a$$", r"$$N=\int n\,dr$$"])
    assert markup.count('<math display="block">') == 2
    assert "<mfrac>" in markup
    assert "∫" in markup
    with pytest.raises(ValueError, match="typeset"):
        display_equations(["No equation"])


def test_grouped_equations_keep_one_anchor_and_internal_commas(tmp_path):
    tex = r"p(x,y)\propto f(a,b),\qquad (M^{-1})_{ss}=v_{i,j}, w=\max(0,x)."
    paper = tmp_path / "group.md"
    paper.write_text("$$" + tex + "$$\n\nInline $x=1,y=2$.", encoding="utf-8")
    article = read_paper(paper)
    assert [item["kind"] for item in article.items].count("equation") == 1
    assert article.article.find('.//math[@display="inline"]//mtable') is None
    math = article.article.find('.//math[@display="block"]')
    assert math.findtext("semantics/annotation") == tex
    lines = ["".join(row.itertext()) for row in math.findall(".//mtr")]
    assert lines == ["p(x,y)∝f(a,b)", "(M−1)ss=vi,j", "w=max\u2061(0,x)."]


def test_aligned_rows_break_only_between_equations():
    tex = r"$$\begin{aligned}a&=1,\quad b=2,\\ c&=f(x,y)=d.\end{aligned}$$"
    math = parse_xml(display_equations([tex]).encode())
    lines = math.findall(".//mtr")
    assert ["".join(line.itertext()) for line in lines] == ["a=1", "b=2", "c=f(x,y)=d."]
    assert all(len(line) == 2 for line in lines)


def test_lists_and_continuations_are_not_new_equations():
    for tex in [r"$$A=(x=1,y=2)$$", r"$$A=1,2,3$$", r"$$F(a,b)=x_{i,j}$$"]:
        assert "<mtable" not in display_equations([tex])
    tex = r"$$\begin{aligned}a&=1,\\ &+2\end{aligned}$$"
    math = parse_xml(display_equations([tex]).encode())
    assert "".join(math.find(".//mtr").itertext()) == "a=1,"


def test_equation_key_attaches_only_to_the_same_code_finding():
    code = dict(type="code", reason="Same ratio", reviewer="A", sources=["ratio"])
    equation = dict(code, type="math", reviewer="B", symbols={"x": "numerator"})
    other = dict(equation, sources=["scale"])
    assert _combine_equations([equation, other, code.copy()]) == [
        other,
        dict(code, symbols=equation["symbols"], symbol_reviewer="B"),
    ]
    assert _combine_equations([equation]) == [equation]
