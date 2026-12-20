"""Check citation placement, source lines and offline math in the shared reader."""

from __future__ import annotations

import pytest

import pl_ingest
from pl_manuscript import display_equations, read_paper
from pl_overlay_citations import _locate
from pl_science import _combine_equations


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


def test_equation_key_attaches_only_to_the_same_code_finding():
    code = dict(type="code", reason="Same ratio", reviewer="A", sources=["ratio"])
    equation = dict(code, type="math", reviewer="B", symbols={"x": "numerator"})
    other = dict(equation, sources=["scale"])
    assert _combine_equations([equation, other, code.copy()]) == [
        other,
        dict(code, symbols=equation["symbols"], symbol_reviewer="B"),
    ]
    assert _combine_equations([equation]) == [equation]
