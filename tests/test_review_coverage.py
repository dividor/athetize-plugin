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

    from pl_scope import inventory

    # Even when every passage has a citation verdict and none are excluded,
    # selecting the passages for Code Check must expose missing code reviews.
    plan = tmp_path / "scope.json"
    scoped = tmp_path / "scoped.json"
    jsave(
        plan,
        dict(
            inventory=inventory(jload(review))["inventory"],
            groups=[dict(indices=[0, 1, 2, 3], check="processing")],
        ),
    )
    command("scope-code", "--review", review, "--decisions", plan, "--out", scoped)
    with pytest.raises(SystemExit, match="Incomplete review"):
        command("review", paper, "--review", scoped, "--citations", tmp_path, "--report", output)
    assert jload(output)["summary"]["coverage"]["code"]["missing"] == 4


def test_scope_screens_every_passage_without_creating_verdicts(tmp_path, capsys):
    import json

    paper = tmp_path / "paper.md"
    paper.write_text(
        "We use a centered difference.\n\nThe peak rose by 20%.\n\nFuture work will add tides."
    )
    original = tmp_path / "inventory.json"
    command("inventory", paper, "--review", original)
    capsys.readouterr()
    command("scope-code", "--review", original)
    listing = json.loads(capsys.readouterr().out)
    assert [p["index"] for p in listing["passages"]] == [0, 1, 2]
    assert listing["passages"][1]["text"] == "The peak rose by 20%."
    decisions = tmp_path / "scope.json"
    groups = [
        dict(indices=[0], check="implementation"),
        dict(indices=[1], results="The peak requires the output series."),
        dict(indices=[2], exclude="A proposal for future work."),
    ]
    jsave(decisions, dict(inventory=listing["inventory"], groups=groups))
    review = tmp_path / "review.json"
    args = ("scope-code", "--review", original, "--decisions", decisions, "--out", review)
    command(*args)
    assert json.loads(capsys.readouterr().out)["decisions"] == dict(check=1, results=1, exclude=1)
    with pytest.raises(SystemExit, match="new review file"):
        command(*args)
    audit = tmp_path / "audit.json"
    with pytest.raises(SystemExit, match="Incomplete"):
        command("review", paper, "--review", review, "--report", audit)
    saved = jload(audit)
    assert [r["code_status"] for r in saved["rows"]] == ["missing", "excluded", "excluded"]
    assert saved["summary"]["coverage"]["needs_results"] == 1
    assert saved["summary"]["unresolved"] == 1
    refreshed = tmp_path / "refreshed.json"
    command("refresh", paper, "--review", review, "--out", refreshed)
    assert jload(refreshed)["claims"][1]["needs_results"]
    changed = jload(original)
    changed["claims"][1]["section"] = "Other context"
    jsave(original, changed)
    with pytest.raises(SystemExit, match="do not match"):
        command(*args[:-1], tmp_path / "different.json")


def test_scope_keeps_other_layers_and_shared_evidence(tmp_path):
    from pl_scope import apply_scope, inventory

    paper = tmp_path / "paper.md"
    paper.write_text("The peak rose.\n\nWe enabled smoothing.")
    review = tmp_path / "review.json"
    command("inventory", paper, "--review", review)
    data = jload(review)
    first, second = data["claims"]
    source = dict(
        repo="model",
        path="run.py",
        role="implementation",
        title="Run",
        commit="a" * 40,
        start=1,
        end=1,
    )
    data["sources"] = dict(shared=source, old=source)
    code = dict(
        type="code",
        scope="static",
        verdict="unverifiable",
        reason="Missing inputs.",
        sources=["shared", "old"],
        reviewer="Tester",
        date="2026-12-26",
        conditions="No logs.",
        limitations="No data.",
    )
    test = dict(code, type="tests", sources=["shared"])
    first.update(reviews=[code, dict(code, type="math"), test], pending=["results", "code"])
    second.update(code_exclusion="Old decision.", needs_results=True)
    groups = [
        dict(indices=[0], results="Need a time series."),
        dict(indices=[1], check="configuration"),
    ]
    summary = apply_scope(data, dict(inventory=inventory(data)["inventory"], groups=groups))
    assert summary["removed_findings"] == 2
    assert first["reviews"] == [test] and first["pending"] == ["results"]
    assert first["needs_results"] and set(data["sources"]) == {"shared"}
    assert "needs_results" not in second and "code_exclusion" not in second
    assert second["code_check"] == "configuration"
    second["code_exclusion"] = "Cannot also be excluded."
    with pytest.raises(ValueError, match="code_check"):
        validate_review(data)
    del second["code_exclusion"]
    second["needs_results"] = True
    with pytest.raises(ValueError, match="needs_results"):
        validate_review(data)


@pytest.mark.parametrize(
    "group",
    [
        dict(indices=[0, 0], check="processing"),
        dict(indices=[True], check="configuration"),
        dict(indices=[-1], check="processing"),
        dict(indices=[0], check="other"),
        dict(indices=[0], exclude=" "),
        dict(indices=[0], exclude="Old", check="processing"),
        dict(indices=[], results="No data."),
        dict(indices=[0], check="processing"),
    ],
)
def test_scope_rejects_invalid_or_incomplete_plans(tmp_path, group):
    from pl_scope import inventory

    paper = tmp_path / "paper.md"
    paper.write_text("We averaged the readings.\n\nThe peak fell.")
    review = tmp_path / "map.json"
    command("inventory", paper, "--review", review)
    plan = tmp_path / "plan.json"
    jsave(plan, dict(inventory=inventory(jload(review))["inventory"], groups=[group]))
    output = tmp_path / "new.json"
    with pytest.raises(SystemExit, match="Cannot scope-code"):
        command("scope-code", "--review", review, "--decisions", plan, "--out", output)
    assert not output.exists()
