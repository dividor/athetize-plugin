"""Make the Word copy of a PDF manuscript and put edits and comments in it."""

from __future__ import annotations

import json
import zipfile

import pymupdf
import pytest
from lxml import etree

import pl_docx
import pl_docx_package as package
import pl_pdf_display
import pl_pdf_word
from pl_report import build_report
from pl_workspace import Work, jload, jsave
from pl_xml import parse_xml
from science_helpers import command

REFERENCE = "Lee, A. (2005). Pumps & valves. https://doi.org/10.1234/pump."
CLAIM = "The pump always works at every pressure."


def write_pdf(path):
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((64, 95), "A study of pumps", fontsize=16)
        page.insert_text((64, 140), "Results", fontname="hebo")
        page.insert_text((64, 180), CLAIM)
        page.insert_text((64, 222), "We get the following equation.")
        page.insert_text((120, 246), "y = 7x")
        page.insert_text((516, 246), "(1)")
        page.insert_text((64, 420), "References", fontname="hebo")
        page.insert_text((64, 452), REFERENCE)
        doc.save(str(path))


@pytest.fixture
def pdf_check(tmp_path):
    paper = tmp_path / "pumps.pdf"
    write_pdf(paper)
    work = Work(tmp_path / "pumps-check")
    command("ingest", paper, "--work", work.root)
    return paper, work


def body(path):
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        return etree.fromstring(archive.read(package.DOCUMENT_PART))


def saved_data(path):
    text = path.read_text("utf-8").rpartition("\nvar payload = ")[2]
    return json.JSONDecoder().raw_decode(text)[0]


def add_edit(work):
    para = next(p for p in work.paper()["paragraphs"] if p["text"] == CLAIM)["id"]
    jsave(work.p("refs.json"), [])
    claim = dict(id="c1", para=para, text=CLAIM, type="empirical", cites=[])
    jsave(work.p("claims.json"), [claim])
    edit = dict(id="s1", para=para, claim_id="c1", kind="rewrite", refs=[], original=CLAIM)
    edit.update(suggested="The pump works.", rationale="Limit the claim to what was tested.")
    jsave(work.p("suggestions.json"), [edit])


def test_copy_has_every_checked_paragraph_in_order(pdf_check):
    _, work = pdf_check
    paper = work.paper()
    root = body(pl_pdf_word.make_copy(work, paper))
    places = pl_docx._index_paragraphs(root)
    texts = [
        pl_docx._norm_with_map(pl_docx._raw_text(pl_docx._segments(p)), ".pdf")[0].strip()
        for p in places.values()
    ]
    assert list(places) == [p["id"] for p in paper["paragraphs"]]
    assert texts == [p["text"] for p in paper["paragraphs"]]


def test_copy_has_the_formula_picture_and_a_working_reference_link(pdf_check):
    _, work = pdf_check
    paper = work.paper()
    formula = next(p for p in paper["paragraphs"] if "visual" in p)
    with zipfile.ZipFile(pl_pdf_word.make_copy(work, paper)) as archive:
        png = archive.read(pl_pdf_word.media_name(formula["id"]))
        links = parse_xml(archive.read(package.RELS_PART))
    assert dict(pl_pdf_display.pictures(work.p("manuscript.pdf"), [formula])) == {
        formula["id"]: png
    }
    outside = [r.get("Target") for r in links if r.get("TargetMode") == "External"]
    assert outside == ["https://doi.org/10.1234/pump"]


def test_copy_refuses_a_pdf_that_was_not_the_one_checked(pdf_check):
    _, work = pdf_check
    work.p("manuscript.pdf").write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed since ingest"):
        pl_pdf_word.make_copy(work, work.paper())


@pytest.mark.parametrize(
    "para, first, style",
    [
        (dict(kind="heading", level=1), True, "Title"),
        (dict(kind="heading", level=1), False, "Heading1"),
        (dict(kind="heading", level=3), False, "Heading2"),
        (dict(kind="heading", level=6), False, "Heading4"),
        (dict(kind="body", visual="table"), False, "Picture"),
        (dict(kind="other", sidebar=True), False, "PublisherNotes"),
        (dict(kind="reference"), False, "Reference"),
        (dict(kind="body", text="Figure 2. Flow"), False, "Legend"),
        (dict(kind="body", text="The pump works."), False, "Normal"),
    ],
)
def test_each_kind_of_paragraph_has_its_own_look(para, first, style):
    assert pl_pdf_word._style_of(para, first) == style


def test_citation_report_offers_word_and_holds_each_picture_once(pdf_check):
    _, work = pdf_check
    add_edit(work)
    data = saved_data(build_report(work))
    formula = next(p["id"] for p in work.paper()["paragraphs"] if "visual" in p)
    name = pl_pdf_word.media_name(formula)
    assert data["word"]["stem"] == "pumps"
    assert data["word"]["edits"] == ["s1"]
    assert data["word"]["skipped"] == []
    assert data["word"]["pictures"] == {name: formula}
    assert name not in data["word"]["files"]
    assert data["figures"][formula].startswith("data:image/png;base64,")


def test_export_from_a_pdf_tracks_the_edit_and_keeps_the_pdf(pdf_check, capsys):
    paper, work = pdf_check
    before = paper.read_bytes()
    add_edit(work)
    build_report(work)
    command("export-docx", "--work", work.root)
    assert "differs from the one that was checked" not in capsys.readouterr().out
    root = body(work.p("pumps_athetize_suggestions.docx"))
    removed = "".join(t.text for t in root.iter(f"{{{package.W_NS}}}delText"))
    assert "always" in removed
    assert paper.read_bytes() == before


def test_code_review_of_a_pdf_offers_word(pdf_check):
    paper, work = pdf_check
    review = work.p("review.json")
    command("inventory", paper, "--review", review)
    args = [paper, "--review", review, "--report", work.p("audit.json")]
    with pytest.raises(SystemExit, match="unresolved"):
        command("review", *args, "--html", work.p("report.html"))
    data = saved_data(work.p("report.html"))
    assert data["word"]["stem"] == "pumps"
    assert set(data["word"]["pictures"].values()) == {
        p["id"] for p in work.paper()["paragraphs"] if "visual" in p
    }


def test_export_still_needs_word_for_other_formats(tmp_path):
    paper = tmp_path / "pumps.md"
    paper.write_text("# Pumps\n\nThe pump works.\n", "utf-8")
    work = tmp_path / "pumps-check"
    command("ingest", paper, "--work", work)
    jsave(work / "suggestions.json", [])
    assert jload(work / "paper.json")["source_file"] == "pumps.md"
    with pytest.raises(SystemExit, match="needs a Word or PDF paper"):
        command("export-docx", "--work", work)
