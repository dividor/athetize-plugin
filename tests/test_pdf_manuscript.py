"""Use real PDFs through the same reader for citations and code."""

from __future__ import annotations

from unittest.mock import patch

import pymupdf
import pytest

import pl_cli
import pl_ingest
import pl_packages
import pl_pdf_display
from pl_manuscript import read_paper
from pl_overlay_citations import _locate
from pl_report import build_data, build_report
from pl_review_schema import validate_review
from pl_workspace import Work, jload


def command(*args):
    parsed = pl_cli.build_parser("tests").parse_args([str(a) for a in args])
    parsed.fn(parsed)


def document(path, coefficient=7):
    with pymupdf.open() as doc:
        doc.set_metadata({"title": "A short study"})
        page = doc.new_page()
        page.insert_text((64, 95), "A short study", fontsize=16)
        page.insert_text((64, 140), "Reference", fontname="hebo")
        page.insert_text((64, 180), "A label is repeated.")
        page.insert_text((64, 222), "We get the following equation.")
        page.insert_text((120, 246), f"y = {coefficient}x")
        page.insert_text((516, 246), "(1)")
        page.insert_text((64, 294), "A label is repeated.")
        page.insert_text((64, 700), "The value is")
        page = doc.new_page()
        page.insert_text((64, 120), "reported by Lee (2005). Another sentence.")
        page.insert_text((64, 180), "References", fontname="hebo")
        page.insert_text((64, 212), "Lee, A. (2005). The long title of")
        page.insert_text((85, 232), "a journal paper. https://doi.org/10.1234/")
        page.insert_text((85, 252), "paper")
        page.insert_text((64, 285), "Smith, B. (2020). Another reference.")
        page.insert_text((64, 365), "Appendix", fontname="hebo")
        page.insert_text((64, 421), "Extra content.")
        doc.save(str(path))


def test_pdf_original_for_both_workflows(tmp_path):
    path = tmp_path / "paper.pdf"
    document(path)
    work = Work(tmp_path / "paper-check")
    command("ingest", path, "--work", work.root)
    assert work.p("manuscript.pdf").read_bytes() == path.read_bytes()
    paragraphs = work.paper()["paragraphs"]
    refs = [p["text"] for p in paragraphs if p["kind"] == "reference"]
    assert len(refs) == 2
    assert refs[0].endswith("https://doi.org/10.1234/paper")
    assert paragraphs[-1]["kind"] == "body"
    assert any(p["text"] == "We get the following equation." for p in paragraphs)
    command("inventory", path, "--review", work.p("review.json"))
    review = jload(work.p("review.json"))
    validate_review(review)
    rows = review["claims"]
    crossing = next(r for r in rows if r["text"] == "The value is reported by Lee (2005).")
    assert (crossing["page"], crossing["end_page"]) == (1, 2)
    copies = [r for r in rows if r["text"] == "A label is repeated."]
    assert len(copies) == 2
    assert _locate(rows, copies[1]) == copies[1]
    eq = next(r for r in rows if r["kind"] == "equation")
    assert eq["text"] == "Equation 1" and eq["page"] == 1
    assert len(read_paper(path).references) == 2
    data = build_data(work)
    assert data["figures"][eq["para"]].startswith("data:image/png;base64,")
    assert not build_data(work, verified_items=[])["figures"]
    work.p("manuscript.pdf").write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        build_data(work)


def test_formula_changes_invalidate_previous_review(tmp_path):
    before, after = tmp_path / "before.pdf", tmp_path / "after.pdf"
    document(before)
    document(after, 9)
    rows = [
        next(x for x in read_paper(file).items if x["kind"] == "equation")
        for file in (before, after)
    ]
    assert rows[0]["text"] == rows[1]["text"]
    assert rows[0]["hash"] != rows[1]["hash"]


def test_pdf_preflight_needs_layout_even_if_text_extractor_present():
    for action in ("doctor", "install-packages"):
        assert pl_cli.build_parser("tests").parse_args([action, "--pdf"]).pdf
    with patch(
        "importlib.util.find_spec", side_effect=lambda name: None if name == "pymupdf" else object()
    ):
        assert pl_packages.missing_packages(pdf=True) == ["pymupdf"]
    with patch.dict("sys.modules", {"pymupdf": None}), pytest.raises(ValueError, match="PyMuPDF"):
        pl_pdf_display.reader()


def test_scan_requires_selectable_text(tmp_path):
    path = tmp_path / "scan.pdf"
    with pymupdf.open() as doc:
        doc.new_page()
        doc.save(str(path))
    with pytest.raises(ValueError, match="selectable text"):
        pl_ingest.ingest(path)


def test_build_keeps_existing_code_report(tmp_path):
    path = tmp_path / "paper.pdf"
    document(path)
    work = Work(tmp_path / "check")
    command("ingest", path, "--work", work.root)
    review = work.p("review.json")
    command("inventory", path, "--review", review)
    report = work.p("report.html")
    with pytest.raises(SystemExit, match="unresolved"):
        command(
            "review", path, "--review", review, "--report", work.p("audit.json"), "--html", report
        )
    initial = report.read_bytes()
    assert b"data:image/png;base64," in initial
    with pytest.raises(ValueError, match="preserve code"):
        build_report(work)
    assert initial == report.read_bytes()


def test_sidebar_and_table_stay_out_of_body_text(tmp_path):
    path = tmp_path / "table.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((40, 115), "Author")
        page.insert_text((40, 160), "A. Lee")
        page.insert_textbox((180, 95, 530, 280), "A long body paragraph. " * 12)
        page.insert_text((180, 340), "Table 1. Measured values", fontsize=9)
        page.insert_text((180, 362), "Reference", fontsize=9)
        page.insert_text((180, 384), "Lee (2023)", fontsize=9)
        page.insert_text((180, 434), "Body after the table.")
        doc.save(str(path))
    paper = read_paper(path)
    assert paper.article.find("details") is not None
    assert paper.article.find('.//p[@data-visual="table"]/img') is not None
    assert not paper.references
    assert paper.items[-1]["text"] == "Body after the table."
