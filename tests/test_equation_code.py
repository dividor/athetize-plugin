"""An equation finding must link to the lines that calculate the equation."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest

from pl_equation_code import add_calculation_lines, check_equation_code, locate
from pl_evidence import Repository, inspect_source
from pl_review_schema import _equation_fields
from pl_word_code import _finding
from pl_workspace import jload, jsave
from science_helpers import command, git, save

LEVELS = "      real :: zpmid(nlev), zpint(nlev)\n"
CONSTANTS = """      p0 = 5.0e-4_rp   ! standard pressure
      expz(1) = exp(-z)
      do k=2,nlev
        expz(k) = expz(k-1)*expdz
      enddo
"""
DENSITY = """      rho(k) = p0*expz(k)*mbar(k)/
     |  (gask*tn(k))
"""


@pytest.fixture
def model(tmp_path):
    """The shape of a real miss: the level grid and p0 were linked, but not exp(-z)."""
    root = tmp_path / "model"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    for name, text in (("params.F", LEVELS), ("cons.F", CONSTANTS), ("rho.F", DENSITY)):
        (root / name).write_text(text)
    pin = save(root)
    paper = tmp_path / "paper.md"
    paper.write_text("# Model\n\n$$z = \\ln(p_0/p)$$\n")
    review = tmp_path / "map.json"
    command("inventory", paper, "--review", review)
    data = jload(review)

    def source(path, start, end):
        return dict(
            repo="model",
            path=path,
            commit=pin,
            role="implementation",
            title=path,
            start=start,
            end=end,
            github="example/model",
        )

    data["sources"] = {"grid": source("params.F", 1, 1), "p0": source("cons.F", 1, 1)}
    data["claims"][0]["reviews"] = [
        dict(
            type="code",
            scope="static",
            sources=["grid", "p0"],
            verdict="supported",
            reason="Pressure in the code is p0 times exp(-z).",
            symbols={"z": "`zpmid` levels", "p0": "`p0`", "p": "`p0*expz`"},
            conditions="Read at this commit.",
            limitations="No code was run.",
            date="2026-12-26",
            reviewer="Example",
        )
    ]
    args = [paper, "--review", review, "--repo", f"model={root}"]

    def fix():
        data["sources"]["expz"] = source("cons.F", 1, 5)
        data["sources"]["rho"] = source("rho.F", 1, 2)
        del data["sources"]["p0"]
        finding = data["claims"][0]["reviews"][0]
        finding["sources"] = ["grid", "expz", "rho"]
        finding["calculation"] = [
            {"source": "expz", "code": "expz(1) = exp(-z)"},
            {"source": "rho", "code": "rho(k) = p0*expz(k)*mbar(k)/ | (gask*tn(k))"},
        ]
        jsave(review, data)

    jsave(review, data)
    return data, args, review, fix


@pytest.mark.parametrize("action", ["record", "review"])
def test_a_symbol_missing_from_the_linked_lines_is_refused(model, tmp_path, action):
    _, args, review, _ = model
    before = review.read_bytes()
    extra = ["--report", tmp_path / "audit.json"] if action == "review" else []
    if action == "review":
        data = jload(review)
        for key, entry in data["sources"].items():
            entry["sha256"] = _digest(data, key, args)
        jsave(review, data)
        before = review.read_bytes()
    with pytest.raises(SystemExit) as error:
        command(action, *args, *extra)
    message = str(error.value)
    assert "p names `p0*expz`, which is not in the linked lines" in message
    assert "add `calculation`" in message
    assert review.read_bytes() == before
    assert not (tmp_path / "audit.json").exists()


def _digest(data, key, args):
    root = Path(args[-1].split("=", 1)[1])
    entry = copy.deepcopy(data["sources"][key])
    return inspect_source(Repository(root), entry, entry["commit"], True)["sha256"]


def test_the_report_links_each_step_to_its_own_lines(model, tmp_path):
    _, args, _, fix = model
    fix()
    command("record", *args)
    audit, page = tmp_path / "audit.json", tmp_path / "report.html"
    command("review", *args, "--report", audit, "--html", page)
    steps = jload(audit)["rows"][0]["reviews"][0]["calculation"]
    assert [(s["path"], s["start"], s["end"]) for s in steps] == [("cons.F", 2, 2), ("rho.F", 1, 2)]
    assert steps[0]["url"].endswith("/cons.F#L2")
    assert steps[1]["url"].endswith("/rho.F#L1-L2")
    assert steps[0]["excerpt"] == "      expz(1) = exp(-z)"
    assert "Where the code calculates this" in page.read_text()


def test_the_word_note_names_the_calculation():
    source = dict(
        repo="model", path="cons.F", commit="a" * 40, start=1, end=9, state="unchanged", github=""
    )
    step = dict(source="expz", code="expz(1) = exp(-z)", start=2, end=2)
    review = dict(
        sources=["expz"], state="current", verdict="supported", reason="Same.", calculation=[step]
    )
    line = next(x for x in _finding(review, {"expz": source}) if x[0] == "Calculation: ")
    assert line[1]["t"] == step["code"]
    assert line[-1]["t"].startswith("model/cons.F:2 ")


def _source(excerpt, start=10):
    return dict(excerpt=excerpt, start=start, path="a.F", commit="a" * 40, github="")


def test_code_is_found_whole_and_across_lines():
    source = _source("p0 = 5\n\nexpz(k) = expz(k-1)*\n     expdz")
    assert locate("p0", source) == (10, 10)
    assert locate("expz(k) = expz(k-1)* expdz", source) == (12, 13)
    assert locate("expz(k-1)", source) == (12, 12)
    for absent in ("p", "expd", "zpint", " "):
        assert locate(absent, source) is None


def _claim(verdict="supported", kind="equation", **review):
    finding = dict(type="code", verdict=verdict, sources=["a"], **review)
    return dict(kind=kind, text="Equation 1", id="1", reviews=[finding])


GOOD: dict[str, Any] = dict(
    symbols={"y": "`y`", "x": "`x` in metres"}, calculation=[dict(source="a", code="y = 2*x")]
)


def _check(claim, code="y = 2*x\nx = 3"):
    check_equation_code([claim], {"a": _source(code)})


def test_complete_and_inconclusive_findings_pass():
    _check(_claim(**GOOD))
    _check(_claim("unverifiable", symbols={"y": None, "x": "no variable was found"}))
    _check(_claim("unsupported"))
    _check(_claim(kind="sentence"))
    _check(_claim("contradicted", **dict(GOOD, symbols=dict(GOOD["symbols"], c=None))))


@pytest.mark.parametrize(
    "claim, problem",
    [
        (_claim(), "add `symbols`"),
        (_claim(symbols=GOOD["symbols"]), "add `calculation`"),
        (_claim(kind="sentence", symbols=GOOD["symbols"]), "add `calculation`"),
        (_claim(**dict(GOOD, symbols={"y": "`y`", "x": "distance"})), "in backticks"),
        (_claim(**dict(GOOD, symbols=dict(GOOD["symbols"], c=None))), "no counterpart"),
        (_claim("unverifiable", symbols={"y": "`other`"}), "not in the linked lines"),
        (_claim(**dict(GOOD, calculation=[dict(source="a", code="y = x")])), "not in source a"),
        (_claim(**dict(GOOD, calculation=[dict(source="a", code="x = 3")])), "at least two"),
    ],
)
def test_each_gap_is_named(claim, problem):
    with pytest.raises(ValueError, match=problem):
        _check(claim)


def test_every_problem_is_listed_at_once():
    with pytest.raises(ValueError) as error:
        check_equation_code([_claim(), _claim()], {"a": _source("x")})
    assert str(error.value).count("add `symbols`") == 2


def test_rows_without_a_calculation_are_left_alone():
    rows = [dict(reviews=[dict(type="citations")])]
    add_calculation_lines(rows, {})
    assert rows == [dict(reviews=[dict(type="citations")])]


@pytest.mark.parametrize(
    "fields",
    [
        dict(symbols=["x"]),
        dict(symbols={"x": 3}),
        dict(symbols={"x": " "}),
        dict(calculation=[dict(source="a", code="y")]),
        dict(symbols={"x": "`x`"}, calculation="y = x"),
        dict(symbols={"x": "`x`"}, calculation=[dict(source="a")]),
        dict(symbols={"x": "`x`"}, calculation=[dict(source="b", code="y")]),
    ],
)
def test_malformed_equation_fields_are_refused(fields):
    with pytest.raises(ValueError):
        _equation_fields(dict(sources=["a"], **fields))
