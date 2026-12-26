"""Exercise code and combined reviews through the Word export CLI."""

from __future__ import annotations

import json
import zipfile

import pytest

import pl_docx_package as package
from pl_manuscript import read_paper
from pl_report import attach_word_download
from pl_workspace import Work, jload, jsave
from pl_xml import parse_xml
from science_helpers import command


@pytest.fixture
def word_audit(project, tmp_path):
    root, _, review = project
    paper = tmp_path / "methods.docx"
    with zipfile.ZipFile(paper, "w") as archive:
        archive.writestr(
            package.DOCUMENT_PART,
            f'<w:document xmlns:w="{package.W_NS}"><w:body>'
            "<w:p><w:r><w:t>The inputs are positive. The function divides a by b.</w:t></w:r>"
            "</w:p></w:body></w:document>",
        )
        archive.writestr(
            package.RELS_PART,
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>',
        )
        archive.writestr(
            package.CONTENT_TYPES_PART,
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>',
        )
    work = tmp_path / "word-check"
    command("ingest", paper, "--work", work)
    data = jload(review)
    passages = read_paper(paper).items
    assert len(passages) == 2
    passages[0]["code_exclusion"] = "The input assertion is outside the calculation."
    passages[1]["reviews"] = data["claims"][0]["reviews"]
    data["claims"] = passages
    jsave(review, data)
    args = [paper, "--review", review, "--repo", f"lab={root}"]
    command("record", *args)
    command("review", *args, "--report", work / "audit.json", "--html", work / "report.html")
    return work


def test_code_only_word_export_anchors_sentence_and_links_pinned_source(word_audit):
    work = word_audit
    before = report_data(work / "report.html")
    command("export-docx", "--work", work)
    after = report_data(work / "report.html")
    assert after["rows"] == before["rows"]
    assert after["word"]["stem"] == "methods"
    with zipfile.ZipFile(work / "methods_athetize_suggestions.docx") as z:
        doc = parse_xml(z.read(package.DOCUMENT_PART))
        comments = parse_xml(z.read(package.COMMENTS_PART))
        rels = parse_xml(z.read(package.COMMENT_RELS))
    w = package.W
    p = next(doc.iter(w + "p"))
    assert p.find(w + "ins") is None and p.find(w + "del") is None
    assert p[1].tag == w + "commentRangeStart" and p[3].tag == w + "commentRangeEnd"
    assert "".join(p[2].itertext()) == "The function divides a by b."
    assert p[1].get(w + "id") == comments[0].get(w + "id") == p[3].get(w + "id")
    assert "The return expression divides a by b." in "".join(comments.itertext())
    link = next(comments.iter(w + "hyperlink"))
    assert link.get(f"{{{package.REL_NS}}}id") == rels[0].get("Id")
    assert rels[0].get("Target") == jload(work / "audit.json")["sources"]["ratio"]["url"]


def test_word_check_selection_and_stale_evidence(word_audit):
    work = word_audit
    out = work / "selected.docx"
    args = ["export-docx", "--work", work, "--out", out]
    audit = jload(work / "audit.json")
    audit["sources"]["ratio"].update(state="changed", url="file:///untrusted")
    jsave(work / "audit.json", audit)
    command(*args, "--checks", "code")
    with zipfile.ZipFile(out) as archive:
        notes = archive.read(package.COMMENTS_PART)
        assert b"Needs rechecking" in notes and b"Supported" not in notes
        assert b"file:" not in archive.read(package.COMMENT_RELS)
    for options in (["--checks", "citations"], ["--no-notes"]):
        command(*args, *options)
        with zipfile.ZipFile(out) as archive:
            assert package.COMMENTS_PART not in archive.namelist()
    with pytest.raises(SystemExit, match="combined review"):
        command(*args, "--checks", "both")
    audit["paper_hash"] = "different"
    jsave(work / "audit.json", audit)
    with pytest.raises(SystemExit, match="manuscript revision"):
        command(*args)
    (work / "audit.json").unlink()
    with pytest.raises(SystemExit, match="Run the code review"):
        command(*args, "--checks", "code")


def test_word_rejects_misplaced_or_invalid_findings(word_audit):
    work = word_audit
    audit = jload(work / "audit.json")
    audit["rows"][1]["offset"] = 0
    jsave(work / "audit.json", audit)
    with pytest.raises(SystemExit, match="Cannot locate"):
        command("export-docx", "--work", work)


def test_combined_export_keeps_citation_edits_and_groups_checks_by_passage(word_audit):
    work = word_audit
    audit = jload(work / "audit.json")
    audit["summary"]["coverage"]["citations"] = {"pairs": 1}
    row = audit["rows"][1]
    row["reviews"].append(
        dict(row["reviews"][0], verdict="partially_supported", reason="Only one input is checked.")
    )
    jsave(work / "audit.json", audit)
    jsave(
        work / "suggestions.json",
        [
            dict(
                id="s1",
                para="p1",
                original="divides",
                suggested="usually divides",
                kind="rewrite",
                rationale="Qualify the calculation.",
            )
        ],
    )
    out = work / "combined.docx"
    args = ["export-docx", "--work", work, "--out", out]
    for selection, codes, edits in (
        ([], 1, 1),
        (["--checks", "both"], 1, 1),
        (["--checks", "citations"], 0, 1),
        (["--checks", "code"], 1, 0),
        (["--exclude", "s1"], 1, 0),
    ):
        command(*args, *selection)
        with zipfile.ZipFile(out) as archive:
            doc = parse_xml(archive.read(package.DOCUMENT_PART))
            comments = parse_xml(archive.read(package.COMMENTS_PART))
        assert len(comments) == codes + edits
        assert len(list(doc.iter(package.W + "commentReference"))) == codes + edits
        assert len(list(doc.iter(package.W + "ins"))) == edits
        assert "".join(comments.itertext()).count("Code Check") == codes * 2
        assert "".join(comments.itertext()).count("Qualify the calculation.") == edits


def test_word_preserves_existing_comment_links_and_rejects_changed_copy(word_audit):
    work = word_audit
    export = work / "first.docx"
    second = work / "second.docx"
    args = ["export-docx", "--work", work]
    command(*args, "--out", export)
    command(*args, "--paper", export, "--out", second)
    with zipfile.ZipFile(second) as archive:
        assert len(parse_xml(archive.read(package.COMMENT_RELS))) == 2
        notes = parse_xml(archive.read(package.COMMENTS_PART))
        assert len({c.get(package.W + "id") for c in notes}) == 2
    with zipfile.ZipFile(export) as old, zipfile.ZipFile(second, "w") as new:
        for name in old.namelist():
            new.writestr(name, old.read(name).replace(b"divides", b"multiplies"))
    with pytest.raises(SystemExit, match="differs from the code review"):
        command(*args, "--paper", second, "--out", work / "different.docx")


def report_data(path):
    raw = path.read_text("utf-8").rsplit("\nvar payload = ", 1)[1]
    return json.JSONDecoder().raw_decode(raw)[0]


@pytest.mark.parametrize("combined", [False, True])
def test_download_survives_review_and_preserves_evidence(word_audit, project, combined):
    work = word_audit
    root, _, review = project
    path = work / "report.html"
    audit = work / "audit.json"
    args = [
        "review",
        work.parent / "methods.docx",
        "--review",
        review,
        "--repo",
        f"lab={root}",
        "--report",
        audit,
    ]
    if combined:
        jsave(work / "claims.json", [])
        jsave(work / "refs.json", [])
        args.extend(["--citations", work])
    command(*args, "--html", path)
    before = report_data(path)
    evidence = audit.read_bytes()
    assert ("library" in before) == combined
    assert before["word"]["stem"] == "methods"
    command("export-docx", "--work", work, "--out", work.parent / "separate.docx")
    assert report_data(path) == before
    command("export-docx", "--work", work, "--checks", "both" if combined else "code")
    after = report_data(path)
    assert after["word"]["skipped"] == []
    assert after["rows"] == before["rows"]
    assert after["sources"] == before["sources"]
    assert audit.read_bytes() == evidence
    (work / "methods_athetize_suggestions.docx").unlink()
    command(*args, "--html", path)
    assert report_data(path)["word"]["stem"] == "methods"
    separate = work.parent / "separate.html"
    command(*args, "--html", separate)
    assert "word" not in report_data(separate)


def test_export_does_not_attach_word_to_a_different_review(word_audit):
    work = word_audit
    path = work / "report.html"
    digest = jload(work / "paper.json")["sha256"]
    other = path.read_text("utf-8").replace(digest, "different")
    path.write_text(other, "utf-8")
    with pytest.raises(SystemExit, match="Run review again"):
        command("export-docx", "--work", work)
    assert path.read_text("utf-8") == other


def test_word_download_keeps_prior_comments_and_rejects_modified_manuscript(word_audit):
    work = word_audit
    original = work / "manuscript.docx"
    prior = work / "prior.docx"
    command("export-docx", "--work", work, "--out", prior)
    command("export-docx", "--work", work, "--paper", prior)
    plan = report_data(work / "report.html")["word"]
    assert plan["skipped"] == []
    assert package.COMMENT_RELS in plan["xml"]
    assert len([part for part in plan["xml"][package.COMMENTS_PART] if isinstance(part, list)]) == 1
    before = (work / "report.html").read_bytes()
    original.write_bytes(prior.read_bytes())

    with pytest.raises(ValueError, match="changed since ingest"):
        attach_word_download({}, Work(work))
    assert (work / "report.html").read_bytes() == before


def test_old_reader_cannot_offer_a_stale_download(word_audit):
    path = word_audit / "report.html"
    old = path.read_text("utf-8").replace('id="wordStatus"', 'id="oldStatus"')
    path.write_text(old, "utf-8")
    with pytest.raises(SystemExit, match="Run review again"):
        command("export-docx", "--work", word_audit)
    assert path.read_text("utf-8") == old


def test_every_highlight_gets_a_comment_without_an_edit(word_audit, capsys):
    work = word_audit
    jsave(
        work / "claims.json",
        [
            dict(id="first", para="p1", text="The inputs are positive.", cites=["1", "2"]),
            dict(id="last", para="p1", text="The function divides a by b.", cites=["1"]),
        ],
    )
    (work / "abstract.txt").write_text("Positive inputs.", "utf-8")
    jsave(work / "refs.json", [dict(id="1", raw="Lee (2020)"), dict(id="2", raw="Li (2025)")])
    jsave(
        work / "manifest.json",
        {
            "refs": {
                "1": {
                    "status": "abstract_only",
                    "evidence_file": "abstract.txt",
                    "evidence_level": "abstract",
                },
                "2": {"status": "missing"},
            }
        },
    )
    jsave(
        work / "verdicts.json",
        {
            "items": [
                dict(
                    claim_id=cid,
                    ref_id="1",
                    verdict="abstract_only",
                    evidence_level="abstract",
                    analysis="Only the abstract was available.",
                    confidence=None,
                )
                for cid in ["first", "last"]
            ]
        },
    )
    out = work / "reviewed.docx"
    args = ["export-docx", "--work", work, "--out", out, "--checks", "citations"]
    command(*args)
    assert "Added 2 citation comments covering 3 source checks." in capsys.readouterr().out
    with zipfile.ZipFile(out) as archive:
        comments = parse_xml(archive.read(package.COMMENTS_PART))
        doc = parse_xml(archive.read(package.DOCUMENT_PART))
    w = package.W
    assert len(comments) == 2
    first, second = ["".join(c.itertext()) for c in comments]
    assert first.startswith("Citation Check")
    assert "Lee (2020)" in first and "Li (2025)" in first
    assert "Abstract only" in second and "Li (2025)" not in second
    assert "Code Check" not in first + second
    assert not list(doc.iter(w + "ins")) and not list(doc.iter(w + "del"))
    assert len(list(doc.iter(w + "commentReference"))) == 2
    for claim, comment in zip(jload(work / "claims.json"), comments):
        active = False
        parts = []
        for node in doc.iter():
            if node.tag == w + "commentRangeStart" and node.get(w + "id") == comment.get(w + "id"):
                active = True
            if node.tag == w + "commentRangeEnd" and active:
                break
            if active and node.tag == w + "t":
                parts.append(node.text)
        assert "".join(parts) == claim["text"]
    command(*args, "--no-notes")
    with zipfile.ZipFile(out) as archive:
        assert package.COMMENTS_PART not in archive.namelist()
