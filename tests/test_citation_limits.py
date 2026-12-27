"""Citation checks distinguish evidence access from substantive disagreement."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

import pl_ingest
import pl_text
from pl_manuscript import read_paper
from pl_overlay_citations import add_citations
from pl_report import build_data
from pl_suggest import suggest_prepare
from pl_verify import prepare, verify
from pl_workspace import Work, jload, jsave
from science_helpers import command

PAPER = Path(__file__).parent / "fixtures" / "sample" / "paper.md"
TEXT = "The study measured recall in adults only."


@pytest.fixture
def work(tmp_path):
    w = Work(tmp_path)
    jsave(w.p("paper.json"), pl_ingest.ingest(PAPER))
    for name in ("refs.json", "claims.json"):
        shutil.copy(PAPER.with_name(name), w.p(name))
    jsave(w.p("claims.json"), [w.claims()[-1]])
    refs = {}
    for rid in ("1", "2"):
        name = f"{rid}.txt"
        w.p(name).write_text(TEXT, encoding="utf-8")
        refs[rid] = dict(
            status="user_provided",
            evidence_file=name,
            evidence_level="full_text",
            evidence_hash=pl_text.short_hash(TEXT),
        )
    jsave(w.p("manifest.json"), {"refs": refs})
    return w


def submit(work, **second):
    result = prepare(work)
    assert result["pending_claims"] == 1
    batch = jload(work.p("batches", "batch-001.json"))
    row = batch["claims"][0]
    raw = []
    for ref in row["refs"]:
        item = dict(
            claim_id=row["claim_id"],
            ref_id=ref["ref_id"],
            verdict="partially_supported",
            analysis="The sample covers adults only.",
            gap="The claim covers every age group, and children were not studied.",
            evidence_quote=TEXT,
            readable=True,
        )
        if ref["ref_id"] == "2":
            item.update(second)
        raw.append(item)
    jsave(work.p(batch["output_file"]), raw)
    return verify(work)


def check_both(work, expected):
    rows = [dict(row, reviews=[]) for row in read_paper(PAPER).items]
    _, checked = add_citations(work, PAPER, rows)
    assert [r["verdict"] for row in rows for r in row["reviews"]] == [
        "partially_supported",
        expected,
    ]
    for items in [None, checked]:
        claim = build_data(work, verified_items=items)["claims"][0]
        assert claim["verdict"] == expected
        assert [v["verdict"] for v in claim["items"]] == ["partially_supported", expected]


@pytest.mark.parametrize(
    "attempt",
    [
        "supported",
        "partially_supported",
        "contradicted",
        "unverifiable",
        "unsupported",
        "overstated",
    ],
)
def test_abstract_is_its_own_outcome(work, attempt):
    manifest = work.manifest()
    manifest["refs"]["2"].update(status="abstract_only", evidence_level="abstract")
    jsave(work.p("manifest.json"), manifest)
    counts = submit(work, verdict=attempt)
    assert counts["by_verdict"] == {"partially_supported": 1, "abstract_only": 1}
    check_both(work, "abstract_only")
    assert build_data(work)["claims"][0]["items"][1]["excerpts"]
    assert suggest_prepare(work)["flagged_claims"] == 0


@pytest.mark.parametrize("data", [None, b"  \n", b"\xff", b"\x00\x00\x00"])
def test_lost_text_invalidates_cached_partial_and_can_be_restored(work, data):
    submit(work)
    check_both(work, "partially_supported")
    assert prepare(work)["pending_claims"] == 0
    path = work.p("2.txt")
    if data is None:
        path.unlink()
    else:
        path.write_bytes(data)
    check_both(work, "unverifiable")
    assert build_data(work)["sources_needed"]["no_text"] == 1
    assert prepare(work)["pending_claims"] == 0
    assert verify(work)["by_verdict"]["unverifiable"] == 1
    path.write_text(TEXT, encoding="utf-8")
    assert prepare(work)["pending_claims"] == 1


def test_readability_is_assessed_for_the_cited_detail(work):
    submit(work, readable=False, analysis="The table is illegible.")
    check_both(work, "unverifiable")
    assert prepare(work)["pending_claims"] == 0
    assert suggest_prepare(work)["flagged_claims"] == 0


def test_malformed_readability_is_rejected(work):
    with pytest.raises(ValueError, match="readable"):
        submit(work, readable="false")


def test_older_partial_matches_are_rechecked_once(work):
    submit(work)
    prepare(work)
    saved = work.verdicts()
    del saved["items"][1]["readable"]
    jsave(work.p("verdicts.json"), saved)
    check_both(work, "unverifiable")
    assert prepare(work)["pending_claims"] == 1
    row = jload(work.p("batches", "batch-001.json"))["claims"][0]
    assert [r["ref_id"] for r in row["refs"]] == ["2"]
    assert row["refs"][0]["previous_partial"]["evidence_quote"] == TEXT
    submit(work, readable=True)
    check_both(work, "partially_supported")
    assert prepare(work)["pending_claims"] == 0


def test_abstract_replaced_by_full_text_needs_a_new_check(work):
    manifest = work.manifest()
    manifest["refs"]["2"].update(status="abstract_only", evidence_level="abstract")
    jsave(work.p("manifest.json"), manifest)
    submit(work)
    prepare(work)
    manifest["refs"]["2"].update(status="user_provided", evidence_level="full_text")
    jsave(work.p("manifest.json"), manifest)
    assert prepare(work)["pending_claims"] == 1
    submit(work)
    check_both(work, "partially_supported")


def test_unreadable_status_overrides_stale_full_text(work):
    submit(work)
    manifest = work.manifest()
    manifest["refs"]["2"]["status"] = "unreadable"
    jsave(work.p("manifest.json"), manifest)
    check_both(work, "unverifiable")
    assert build_data(work)["sources_needed"]["no_text"] == 1


def test_verifier_can_identify_an_abstract_in_a_supplied_file(work):
    submit(work, verdict="abstract_only")
    check_both(work, "abstract_only")
    data = build_data(work)
    assert data["claims"][0]["evidence_basis"] == "abstract"
    assert data["refs"][1]["status"] == "abstract_only"
    assert data["sources_needed"]["abstract_only"] == 1
    assert data["claims"][0]["items"][1]["excerpts"]
    prepare(work)
    text = TEXT + " The paper also reports results for children."
    work.p("2.txt").write_text(text, encoding="utf-8")
    manifest = work.manifest()
    manifest["refs"]["2"]["evidence_hash"] = pl_text.short_hash(text)
    jsave(work.p("manifest.json"), manifest)
    submit(work)
    assert build_data(work)["sources_needed"]["abstract_only"] == 0
    check_both(work, "partially_supported")


@pytest.mark.parametrize(
    "verdict", ["partially_supported", "overstated", "unsupported", "contradicted", "unverifiable"]
)
@pytest.mark.parametrize("gap", [None, " ", "Adults only.", "The sample covers adults only."])
def test_a_check_without_a_clear_reason_is_not_saved(work, verdict, gap):
    with pytest.raises(ValueError, match="do not say why") as error:
        submit(work, verdict=verdict, gap=gap)
    assert "reference 2" in str(error.value) and "reference 1" not in str(error.value)
    assert not work.verdicts()["items"]


@pytest.mark.parametrize("analysis", [None, "  "])
def test_support_must_be_explained(work, analysis):
    with pytest.raises(ValueError, match="analysis"):
        submit(work, verdict="supported", gap="", analysis=analysis)


def test_the_reason_reaches_the_report_and_the_suggestion_writer(work):
    submit(work, verdict="overstated", gap="The claim says every age group, not adults.")
    items = build_data(work)["claims"][0]["items"]
    assert items[1]["gap"] == "The claim says every age group, not adults."
    suggest_prepare(work)
    batch = jload(work.p("suggest_batches", "suggest-001.json"))
    assert batch["claims"][0]["sources"][1]["gap"] == items[1]["gap"]


def test_older_checks_without_a_reason_are_checked_again_once(work):
    submit(work)
    saved = work.verdicts()
    del saved["items"][1]["gap"]
    jsave(work.p("verdicts.json"), saved)
    raw = jload(work.p("verdicts", "batch-001.json"))
    del raw[1]["gap"]
    jsave(work.p("verdicts", "batch-001.json"), raw)
    with pytest.raises(ValueError, match="Run prepare"):
        check_both(work, "partially_supported")
    with pytest.raises(SystemExit, match="do not say why"):
        command("build", "--work", work.root)
    with pytest.raises(SystemExit, match="run prepare"):
        command("verify", "--work", work.root)
    assert prepare(work)["pending_claims"] == 1
    refs = jload(work.p("batches", "batch-001.json"))["claims"][0]["refs"]
    assert [r["ref_id"] for r in refs] == ["2"]
    assert refs[0]["previous_check"]["verdict"] == "partially_supported"
    submit(work)
    check_both(work, "partially_supported")
    assert prepare(work)["pending_claims"] == 0


FORMULA = r"$$y = 2x \tag{36}$$"
EXACT = dict(
    match="exact",
    location="p. 7, Eq. 8",
    comparison="Both equations multiply x by two to obtain y.",
)


def add_display(work, formula=FORMULA):
    p = work.paper()
    p["paragraphs"][7:7] = [dict(id="display", kind="body", text=formula)]
    jsave(work.p("paper.json"), p)
    jsave(work.p("claims.json"), [dict(work.claims()[0], cites=["2"])])


def test_equation_required_for_full_support_and_cached_until_edited(work):
    add_display(work)
    with pytest.raises(ValueError, match="equation_checks"):
        submit(work)
    submit(work, verdict="supported", gap="", equation_checks=[EXACT])
    item = build_data(work)["claims"][0]["items"][0]
    assert "Equation (36) — Exact match" in item["analysis"]
    assert EXACT["comparison"] in item["analysis"]
    assert prepare(work)["pending_claims"] == 0
    p = work.paper()
    p["paragraphs"][7]["text"] = r"$$y=3x$$"
    jsave(work.p("paper.json"), p)
    with pytest.raises(ValueError, match="changed"):
        build_data(work)
    assert prepare(work)["pending_claims"] == 1
    assert not work.verdicts()["items"]
    assert jload(work.p("batches", "batch-001.json"))["claims"][0]["equations"] == ["$$y=3x$$"]


@pytest.mark.parametrize("match", ["partial", "different", "unverifiable"])
def test_mismatch_prevents_full_support(work, match):
    add_display(work)
    with pytest.raises(ValueError, match="full support"):
        submit(work, verdict="supported", gap="", equation_checks=[dict(EXACT, match=match)])


def test_displays_stay_intact_and_number_is_visible():
    from pl_manuscript import display_equations

    for parser in (pl_ingest.parse_markdown, pl_ingest.parse_tex):
        rows = parser("From [1]\n" + FORMULA + r"\[a=1\]")
        assert [p["text"] for p in rows] == ["From [1]", FORMULA, r"\[a=1\]"]
    html = display_equations([FORMULA])
    assert "(36)" in html and r"\tag{36}" in html


def test_explicit_display_moves_with_revised_paper(work, tmp_path):
    from pl_claims import carry_over

    add_display(work)
    jsave(work.p("claims.json"), [dict(work.claims()[0], equation_paras=["display"])])
    submit(work, equation_checks=[EXACT])
    revised = Work(tmp_path / "next")
    paper = work.paper()
    paper["paragraphs"][7]["id"] = "moved"
    jsave(revised.p("paper.json"), paper)
    jsave(revised.p("refs.json"), work.refs())
    assert carry_over(revised, work)["verdicts_carried"] == 1
    assert revised.claims()[0]["equation_paras"] == ["moved"]
