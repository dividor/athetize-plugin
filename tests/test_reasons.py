"""Every decision, for a cited source or for code, says why it was reached."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from pl_reasons import (
    JUDGED,
    MAX_PASSAGES,
    NEEDS_GAP,
    WHY,
    check_reasons,
    citation_problem,
    gap_problem,
    limit_gap,
    reason_parts,
)
from pl_review_schema import VERDICTS
from pl_workspace import jload, jsave
from science_helpers import command

ROOT = Path(__file__).resolve().parent.parent
GAP = "The passage also says the units are pascals, and no line sets them."


def finding(**changes):
    review = dict(verdict="partially_supported", reason="The gain doubles.", limitations="Not run.")
    return dict(review, **changes)


def claims(*reviews):
    return [
        dict(id=f"i{n}", text=f"Passage {n}.", reviews=[review]) for n, review in enumerate(reviews)
    ]


def test_every_verdict_has_a_heading_and_the_report_uses_the_same_ones():
    assert {*VERDICTS, "abstract_only", "interpretation", "requires_runtime"} <= WHY.keys()
    template = (ROOT / "athetize" / "templates" / "report.html").read_text("utf-8")
    copy = re.search(r"var WHY=\{(.*)\};", template)
    assert copy is not None
    assert dict(re.findall(r'(\w+):"([^"]*)"', copy[1])) == WHY


@pytest.mark.parametrize("verdict", sorted(NEEDS_GAP))
@pytest.mark.parametrize(
    "gap, problem",
    [
        (None, "say in `gap`"),
        ("  ", "say in `gap`"),
        ("Not shown.", "full sentence"),
        ("  the GAIN  doubles every hour ", "repeats"),
        ("No simulations were run here.", "repeats"),
        (GAP, ""),
    ],
)
def test_a_decision_short_of_support_needs_its_own_gap(verdict, gap, problem):
    found = gap_problem(
        verdict, gap, "The gain doubles every hour.", "No simulations were run here."
    )
    assert problem in found and bool(found) == bool(problem)


def test_support_has_no_gap():
    assert gap_problem("supported", "") == ""
    assert "cannot have" in gap_problem("supported", GAP)


def test_code_findings_are_listed_until_each_says_why():
    with pytest.raises(ValueError, match=r"Passage 1\. \(i1\), partially_supported") as error:
        check_reasons(claims(finding(gap=GAP), finding()))
    assert "i0" not in str(error.value)
    check_reasons(claims(finding(gap=GAP), finding(verdict="supported")))


@pytest.mark.parametrize("verdict", sorted(JUDGED))
def test_one_gap_cannot_explain_many_passages(verdict):
    same = [finding(verdict=verdict, gap=GAP)] * MAX_PASSAGES
    check_reasons(claims(*same))
    with pytest.raises(ValueError, match="the same `gap` is used"):
        check_reasons(claims(*same, finding(verdict=verdict, gap=GAP.upper())))


def test_missing_run_records_can_explain_several_passages():
    row = finding(verdict="unverifiable", gap="The repository has no output from the paper's run.")
    check_reasons(claims(*[row] * (MAX_PASSAGES + 1)))


def test_a_citation_check_says_what_the_source_shows():
    item = dict(verdict="supported", analysis="")
    assert "analysis" in citation_problem(item)
    assert citation_problem(dict(item, analysis="The source reports a rise.")) == ""


@pytest.mark.parametrize(
    "flag, words",
    [
        ("abstract_only", "Only the abstract"),
        ("quote_not_found", "could not be found in the source"),
        ("readability_pending", "Recheck"),
        ("invalid_verdict", "Recheck"),
        ("unreadable", "could not be read"),
    ],
)
def test_limits_set_by_the_helper_explain_themselves(flag, words):
    assert words in limit_gap([flag])
    item = dict(verdict="unverifiable", analysis="The source reports a rise.", flags=[flag])
    assert citation_problem(item) == ""


def test_a_verifier_can_say_what_was_unreadable():
    assert limit_gap(["unreadable"], "Table 2 is blurred.") == "Table 2 is blurred."
    assert limit_gap([], GAP) == GAP


def test_the_gap_comes_before_the_finding():
    assert reason_parts("supported", "", "The gain doubles.", "code") == [
        ("Why supported", "The gain doubles.")
    ]
    assert reason_parts("contradicted", GAP, "The gain doubles.", "code") == [
        ("Why contradicted", GAP),
        ("What the code shows", "The gain doubles."),
    ]


@pytest.mark.parametrize("action", ["record", "review"])
def test_a_review_without_reasons_is_not_saved_or_reported(project, tmp_path, action):
    root, paper, review = project
    command("record", paper, "--review", review, "--repo", f"lab={root}")
    data = jload(review)
    data["claims"][0]["reviews"][0]["verdict"] = "partially_supported"
    jsave(review, data)
    before = review.read_text("utf-8")
    report = tmp_path / "audit.json"
    args = [action, paper, "--review", review, "--repo", f"lab={root}"]
    args += ["--report", report] if action == "review" else []
    with pytest.raises(SystemExit, match="do not say why"):
        command(*args)
    assert review.read_text("utf-8") == before and not report.exists()
    data["claims"][0]["reviews"][0]["gap"] = 7
    review.write_text(json.dumps(data), "utf-8")
    with pytest.raises(SystemExit, match="Expected text for gap"):
        command(*args)
