"""An unchanged PDF keeps its passages, even when PDF software splits its text differently."""

from __future__ import annotations

import json

import pytest

import pl_pdf
from pl_reading import reading
from pl_validate import validate_review
from pl_workspace import Work, jload, jsave
from science_helpers import command
from test_pdf_manuscript import document


@pytest.fixture
def paper(tmp_path):
    path = tmp_path / "paper.pdf"
    document(path)
    return path


@pytest.fixture
def updated(monkeypatch):
    """Split paragraphs as another PyMuPDF version might: one is divided, so later ids move."""
    real = pl_pdf.parse

    def parse(*args):
        paragraphs = real(*args)
        at = next(i for i, p in enumerate(paragraphs) if "following equation" in p["text"])
        words = paragraphs[at]["text"].split()
        halves = [dict(paragraphs[at], text=" ".join(t)) for t in (words[:3], words[3:])]
        paragraphs[at : at + 1] = halves
        return [dict(p, id=f"p{n}") for n, p in enumerate(paragraphs, 1)]

    return lambda: monkeypatch.setattr(pl_pdf, "parse", parse)


def reviewed(paper, folder):
    """A recorded review with no findings, as inventory and record leave it."""
    review = folder / "review.json"
    command("inventory", paper, "--review", review)
    command("record", paper, "--review", review)
    return review


def audit(paper, review, *extra):
    report = review.parent / "audit.json"
    with pytest.raises(SystemExit, match="Incomplete|unresolved"):
        command("review", paper, "--review", review, "--report", report, *extra)
    return jload(report)


def forget(review):
    """Make the review look like one from a version that did not keep the paper's text."""
    data = jload(review)
    del data["reading"]
    jsave(review, data)


def test_a_code_review_keeps_its_passages_after_an_update(paper, tmp_path, updated):
    review = reviewed(paper, tmp_path)
    before = [c["text"] for c in jload(review)["claims"]]
    updated()
    result = audit(paper, review)
    assert [r["text"] for r in result["rows"]] == before
    assert result["summary"]["paper_changes"] == result["summary"]["removed"] == 0
    command("record", paper, "--review", review)
    out = tmp_path / "next.json"
    command("refresh", paper, "--review", review, "--out", out)
    assert [c["text"] for c in jload(out)["claims"]] == before
    assert jload(out)["reading"] == jload(review)["reading"]


def test_an_older_combined_review_uses_its_check_folder(paper, tmp_path, updated):
    work = Work(tmp_path / "check")
    command("ingest", paper, "--work", work.root)
    review = reviewed(paper, tmp_path)
    forget(review)
    crossing = next(p for p in work.paper()["paragraphs"] if "reported by Lee" in p["text"])
    claim = dict(id="c1", para=crossing["id"], text=crossing["text"])
    jsave(work.p("claims.json"), [dict(claim, cites=[], type="result")])
    jsave(work.p("refs.json"), [])
    jsave(work.p("manifest.json"), {"refs": {}})
    updated()
    result = audit(paper, review, "--citations", work.root)
    assert [r["text"] for r in result["rows"] if r["reviews"]] == [claim["text"]]
    assert result["summary"]["paper_changes"] == 0


def test_an_older_review_without_its_text_says_what_to_do(paper, tmp_path, updated):
    review = reviewed(paper, tmp_path)
    forget(review)
    audit(paper, review)
    updated()
    for action in (["record"], ["review", "--report", tmp_path / "new.json"]):
        with pytest.raises(SystemExit, match="PyMuPDF was updated.*Run refresh"):
            command(action[0], paper, "--review", review, *action[1:])
    out = tmp_path / "next.json"
    command("refresh", paper, "--review", review, "--out", out)
    command("record", paper, "--review", out)
    assert audit(paper, out)["summary"]["paper_changes"] == 0


def test_a_revised_pdf_is_read_afresh(paper, tmp_path):
    review = reviewed(paper, tmp_path)
    document(paper, 9)
    result = audit(paper, review)
    assert [r["kind"] for r in result["rows"] if r["status"] == "modified"] == ["equation"]


def test_the_saved_text_belongs_to_one_file(paper, tmp_path):
    first = reading(paper, {}, [])
    assert reading(paper, {"reading": first}, []) == first
    jsave(tmp_path / "paper.json", {"sha256": "other", "paragraphs": []})
    assert reading(paper, {}, [tmp_path]) == first
    note = tmp_path / "note.md"
    note.write_text("Text.", "utf-8")
    assert reading(note, {}, []) is None


@pytest.mark.parametrize("kept", [[], {"sha256": 1, "paragraphs": []}, {"sha256": "a"}])
def test_a_damaged_saved_text_is_refused(paper, tmp_path, kept):
    data = json.loads(reviewed(paper, tmp_path).read_text("utf-8"))
    validate_review(data)
    with pytest.raises(ValueError, match="saved text"):
        validate_review(dict(data, reading=kept))
