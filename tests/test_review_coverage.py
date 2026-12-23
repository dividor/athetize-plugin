"""Check that an unrelated verdict cannot hide a missing code or citation check."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

import pl_cites
import pl_cli
import pl_ingest
import pl_text
from pl_validate import validate_review
from pl_workspace import Work, jload, jsave


def command(*args):
    parsed = pl_cli.build_parser("tests").parse_args([str(a) for a in args])
    parsed.fn(parsed)


def test_code_coverage_distinguishes_citations_missing_and_open():
    from pl_science import _coverage, _problems

    citation = dict(type="citations", state="current", verdict="supported")
    code = dict(citation, type="code")
    rows = [
        dict(status="unchanged", reviews=[citation]),
        dict(status="unchanged", reviews=[citation, code]),
        dict(status="unchanged", reviews=[dict(code, verdict="requires_runtime")]),
        dict(status="unchanged", reviews=[], code_exclusion="Affiliations only."),
        dict(status="unchanged", reviews=[dict(code, state="stale")]),
        dict(status="unchanged", reviews=[code], pending=["code"]),
    ]
    assert _coverage(rows, None, True)["code"] == dict(assessed=1, open=1, excluded=1, missing=3)
    assert _problems(rows[0]) == ["code not reviewed"]
    assert not _problems(rows[3])


def test_code_exclusions_are_checked_and_only_follow_unchanged_text(tmp_path):
    paper = tmp_path / "example.md"
    paper.write_text("Another model uses polar coordinates.")
    review = tmp_path / "map.json"
    command("inventory", paper, "--review", review)
    data = jload(review)
    row = data["claims"][0]
    row["code_exclusion"] = " "
    with pytest.raises(ValueError, match="code_exclusion"):
        validate_review(data)
    row["code_exclusion"] = "A description of a different model."
    row["pending"] = ["code"]
    with pytest.raises(ValueError, match="code exclusion"):
        validate_review(data)
    del row["pending"]
    data["sources"] = {}
    jsave(review, data)
    new = tmp_path / "new.json"
    command("refresh", paper, "--review", review, "--out", new)
    assert jload(new)["claims"][0]["code_exclusion"] == row["code_exclusion"]
    paper.write_text("Our scheme uses centered differences in latitude and longitude.")
    audit = tmp_path / "audit.json"
    page = tmp_path / "report.html"
    with pytest.raises(SystemExit, match="Incomplete review"):
        command("review", paper, "--review", new, "--report", audit, "--html", page)
    saved = jload(audit)
    assert saved["summary"]["coverage"]["code"]["missing"] == 1
    assert "code_exclusion" not in saved["rows"][0]
    assert "Code review incomplete" in page.read_text()


def test_citation_coverage_requires_a_link_and_verdict(tmp_path):
    from pl_science import _coverage

    work = Work(tmp_path)
    text = "We use the method of Jones (2020)."
    jsave(work.p("paper.json"), dict(paragraphs=[dict(id="p1", kind="body", text=text)]))
    claim = dict(id="c1", para="p1", text=text, cites=[])
    jsave(work.p("claims.json"), [claim])
    assert _coverage([], tmp_path, False)["citations"]["uncovered"] == 1
    claim["cites"] = ["1"]
    jsave(work.p("claims.json"), [claim])
    rows = [dict(reviews=[dict(type="citations", ref_id="1")])]
    counts = _coverage(rows, tmp_path, False)["citations"]
    assert counts["missing"] == 1 and counts["uncovered"] == 0
    rows[0]["reviews"][0]["basis"] = "none"
    counts = _coverage(rows, tmp_path, False)["citations"]
    assert counts["missing"] == 0 and counts["no_text"] == 1


@pytest.mark.parametrize(
    "marker,ids",
    [
        ("[1–3]", ["1", "2", "3"]),
        ("[1, 3]", ["1", "3"]),
        ("(Jones, 2020; Smith, 2022)", ["1", "3"]),
        ("Jones (2020, 2021)", ["1", "2"]),
    ],
)
def test_one_link_cannot_cover_a_group(tmp_path, marker, ids):
    work = Work(tmp_path)
    text = f"The model uses the method of {marker}."
    jsave(work.p("paper.json"), dict(paragraphs=[dict(id="p1", kind="body", text=text)]))
    jsave(
        work.p("refs.json"),
        [
            dict(id="1", raw="Jones, A. (2020). First paper."),
            dict(id="2", raw="Jones, A. (2021). Second paper."),
            dict(id="3", raw="Smith, B. (2022). Third paper."),
        ],
    )
    claim = dict(id="c1", para="p1", text=text, cites=["1"])
    jsave(work.p("claims.json"), [claim])
    assert pl_cites.coverage(work)["uncovered_markers"] == 1
    claim["cites"] = ids
    jsave(work.p("claims.json"), [claim])
    assert pl_cites.coverage(work)["uncovered_markers"] == 0
    claim["checkworthy"] = False
    jsave(work.p("claims.json"), [claim])
    assert pl_cites.coverage(work)["uncovered_markers"] == 1


def test_citation_trial_with_partial_support_and_incorrect_number(tmp_path):
    from pl_verify import prepare, verify

    example = Path(__file__).resolve().parents[1] / "examples" / "acoustics" / "citations"
    paper = example / "paper.md"
    work = Work(tmp_path)
    jsave(work.p("paper.json"), pl_ingest.ingest(paper))
    paragraphs = work.paper()["paragraphs"]
    jsave(
        work.p("refs.json"),
        [
            dict(
                id="1",
                raw=paragraphs[-1]["text"],
                title="Sensor observations",
                authors=["Signal Lab"],
                year=2026,
            )
        ],
    )
    jsave(
        work.p("claims.json"),
        [
            dict(id=f"c{i}", para=p["id"], text=p["text"], type="empirical", cites=["1"])
            for i, p in enumerate(paragraphs[1:5], 1)
        ],
    )
    shutil.copy(example / "note.txt", work.p("note.txt"))
    source = work.p("note.txt").read_text()
    entry = dict(
        evidence_file="note.txt",
        evidence_level="full_text",
        evidence_hash=pl_text.short_hash(source),
        evidence_chars=len(source),
    )
    jsave(work.p("manifest.json"), {"refs": {"1": entry}})
    work.p("batches").mkdir()
    work.p("verdicts").mkdir()
    assert prepare(work)["pending_claims"] == 4
    shutil.copy(example / "review.json", work.p("verdicts", "batch-001.json"))
    assert verify(work)["downgraded_by_checks"] == 0
    review = work.p("map.json")
    command("inventory", paper, "--review", review)
    output = work.p("audit.json")
    with pytest.raises(SystemExit, match="unresolved"):
        command("review", paper, "--review", review, "--citations", tmp_path, "--report", output)
    audit = jload(output)
    assert audit["summary"]["unresolved"] == 2
    assert [r["reviews"][0]["verdict"] for r in audit["rows"]] == [
        "supported",
        "partially_supported",
        "contradicted",
        "supported",
    ]
    for row in audit["rows"]:
        assert row["reviews"][0]["quotes"][0]["text"] in source
