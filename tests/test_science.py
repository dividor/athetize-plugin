"""Offline exercises for the real CLI, reader, Git snapshots and scientific review guards."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

import pl_cli
import pl_ingest
import pl_text
from pl_compare import compare
from pl_evidence import Repository, inspect_source
from pl_manuscript import read_paper
from pl_overlay_citations import add_citations
from pl_validate import validate_review
from pl_workspace import Work, jload, jsave

FIX = Path(__file__).parent / "fixtures" / "sample"


def command(*args):
    parsed = pl_cli.build_parser("tests").parse_args([str(a) for a in args])
    parsed.fn(parsed)


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, text=True).strip()


def save(root):
    git(root, "add", ".")
    git(
        root,
        "-c",
        "user.name=Reviewer",
        "-c",
        "user.email=review@example.org",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "-qm",
        "test: record a lab revision",
    )
    return git(root, "rev-parse", "HEAD")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "experiment"
    root.mkdir()
    git(root, "init", "-q", "-b", "experiment")
    (root / "ratio.py").write_text("def ratio(a,b):\n    return a/b\n")
    (root / "values.bin").write_bytes(bytes(range(256)))
    pin = save(root)
    paper = tmp_path / "study.md"
    paper.write_text("# Analysis\n\nThe function divides a by b.\n")
    review = tmp_path / "map.json"
    command("inventory", paper, "--review", review)
    data = jload(review)
    data["sources"]["ratio"] = dict(
        repo="lab",
        path="ratio.py",
        commit=pin,
        role="implementation",
        title="ratio",
        start=1,
        end=2,
        github="example/lab",
    )
    data["claims"][0]["reviews"] = [
        dict(
            type="code",
            scope="static",
            sources=["ratio"],
            verdict="supported",
            reason="The return expression divides a by b.",
            conditions="b != 0",
            limitations="No run record.",
            date="2026-12-19",
            reviewer="Example",
        )
    ]
    jsave(review, data)
    return root, paper, review


def test_record_and_audit(project, tmp_path):
    root, paper, review = project
    args = [paper, "--review", review, "--repo", f"lab={root}"]
    report = tmp_path / "audit.json"
    html = tmp_path / "reader.html"
    with pytest.raises(SystemExit, match="Fingerprint"):
        command("review", *args, "--report", report)
    command("record", *args)
    stored = review.read_bytes()
    (root / "ratio.py").write_text("# Heading\ndef ratio(a,b):\n    return a/b\n")
    revision = save(root)
    audit = ["review", *args, "--target", "lab=HEAD", "--report", report, "--html", html]
    command(*audit)
    result = jload(report)
    source = result["sources"]["ratio"]
    assert source["position"] == 2 and source["state"] == "moved"
    assert source["target"] == revision
    assert source["url"].endswith(f"/{source['commit']}/ratio.py#L1-L2")
    assert result["summary"]["unresolved"] == 0
    assert 'data-item="0"' in html.read_text()
    page = html.read_bytes()
    command(*audit)
    assert html.read_bytes() == page
    (root / "ratio.py").write_text("def ratio(a,b):\n    return b/a\n")
    save(root)
    with pytest.raises(SystemExit, match="unresolved"):
        command(*audit)
    assert jload(report)["rows"][0]["reviews"][0]["state"] == "stale"
    assert review.read_bytes() == stored


def test_multiple_repositories_and_binary_input(project, tmp_path):
    root, paper, review = project
    other = tmp_path / "inputs"
    git(tmp_path, "clone", "-q", str(root), str(other))
    data = jload(review)
    data["sources"]["inputs"] = dict(
        repo="data",
        role="dataset",
        title="Measurements",
        path="values.bin",
        commit=git(other, "rev-parse", "HEAD"),
    )
    data["claims"][0]["reviews"][0]["sources"].append("inputs")
    jsave(review, data)
    args = [paper, "--review", review, "--repo", f"lab={root}", "--repo", f"data={other}"]
    command("record", *args)
    (other / "values.bin").write_bytes(b"changed")
    out = tmp_path / "audit.json"
    with pytest.raises(SystemExit, match="unresolved"):
        command("review", *args, "--target", "data=WORKTREE", "--report", out)
    assert jload(out)["sources"]["inputs"]["state"] == "changed"
    assert jload(out)["sources"]["inputs"]["excerpt"] == ""


def test_unsafe_paths_and_output_collisions(project):
    root, paper, review = project
    with pytest.raises(SystemExit, match="separate"):
        command("review", paper, "--review", paper, "--report", review)
    with pytest.raises(SystemExit, match="new review"):
        command("inventory", paper, "--review", review)
    with pytest.raises(SystemExit, match="NAME=VALUE"):
        command("record", paper, "--review", review, "--repo", "lab")
    for path in ("../f", "/f", "a/../../b", "bad:revision", "folder\\file"):
        with pytest.raises(ValueError):
            Repository(root).content("WORKTREE", path)
    (root / "link").symlink_to(paper)
    with pytest.raises(ValueError):
        Repository(root).content("WORKTREE", "link")


def test_worktree_ambiguity_missing_and_invalid_hash(project):
    root, _, review = project
    entry = jload(review)["sources"]["ratio"]
    pin = entry["commit"]
    original = inspect_source(Repository(root), entry, pin, True)
    assert original["state"] == "unchanged"
    file = root / "ratio.py"
    file.write_text(file.read_text() * 2)
    assert inspect_source(Repository(root), entry, "WORKTREE")["state"] == "ambiguous"
    file.unlink()
    assert inspect_source(Repository(root), entry, "WORKTREE")["state"] == "missing"
    with pytest.raises(ValueError, match="Fingerprint"):
        inspect_source(Repository(root), dict(entry, sha256="wrong"), pin, True)
    with pytest.raises(ValueError, match="range"):
        inspect_source(Repository(root), dict(entry, start=0), pin)
    with pytest.raises(ValueError, match="GitHub"):
        inspect_source(Repository(root), dict(entry, github="../example"), pin)


def test_manuscript_changes(tmp_path):
    p = tmp_path / "paper.md"
    p.write_text("## First\n\nOne claim. Two claims.\n\n$$a=b$$")
    old = read_paper(p).items
    p.write_text("## Later\n\nTwo claims. One claim.\n\n$$a=-b$$")
    rows, deleted = compare(old, read_paper(p).items, {})
    assert rows[0]["id"] == old[1]["id"] and rows[0]["status"] == "moved"
    assert rows[-1]["status"] == "modified" and not rows[-1]["reviews"]
    p.write_text("## First\n\nOne claim. One claim.\n\nA new sentence. Another one.")
    rows, deleted = compare(old, read_paper(p).items, {})
    assert rows[0]["status"] == "ambiguous" and rows[-1]["status"] == "new"
    assert deleted


def test_table_figure_and_safety(tmp_path):
    p = tmp_path / "paper.md"
    shutil.copy(FIX.parents[2] / "athetize" / "logo.png", tmp_path / "plot.png")
    p.write_text(
        "# Model\n\n![Plot](plot.png)\n\n|A|B|\n|---|---|\n|x|1|\n||2|\n\n"
        "[text](javascript:alert)\n\n## Appendix\n\nExtra text."
    )
    paper = read_paper(p, True, "Appendix")
    assert [x["kind"] for x in paper.items] == ["caption", "row", "sentence"]
    assert paper.article.find(".//img").get("src").startswith("data:image/png")
    assert paper.article.find(".//a").get("href") is None
    assert paper.article.find(".//br") is not None
    with pytest.raises(ValueError, match="Missing end"):
        read_paper(p, False, "No such heading")
    p.write_text("![Do not load](../plot.png)")
    with pytest.raises(ValueError, match="Figures"):
        read_paper(p)


def test_read_latex_and_plain_text(tmp_path):
    p = tmp_path / "study.tex"
    p.write_text(
        r"\documentclass{article}\begin{document}\section{Model}Some text. "
        r"\[x=1\]\end{document}"
    )
    assert [x["text"] for x in read_paper(p).items] == ["Some text.", "x=1"]
    p = tmp_path / "study.txt"
    p.write_text("Two sentences. One paragraph.")
    assert len(read_paper(p).items) == 2


def test_review_guards(project):
    _, _, review = project
    data = jload(review)
    finding = data["claims"][0]["reviews"][0]
    finding.update(scope="experiment", enabled=False)
    with pytest.raises(ValueError, match="enabled"):
        validate_review(data)
    for role in ["configuration", "run"]:
        data["sources"][role] = dict(data["sources"]["ratio"], role=role)
        finding["sources"].append(role)
    finding["enabled"] = True
    with pytest.raises(ValueError, match="revisions"):
        validate_review(data)
    finding["run_commits"] = {"lab": data["sources"]["ratio"]["commit"]}
    validate_review(data)
    for kind in ["tests", "results", "math"]:
        finding.update(type=kind)
        with pytest.raises(ValueError):
            validate_review(data)
    finding.update(symbols={"a": "numerator", "b": "denominator"})
    validate_review(data)
    finding.update(reason="")
    with pytest.raises(ValueError, match="reason"):
        validate_review(data)


def test_citation_overlay_rechecks_evidence(tmp_path):
    work = Work(tmp_path)
    paper = FIX / "paper.md"
    jsave(work.p("paper.json"), pl_ingest.ingest(paper))
    for name in ("refs.json", "claims.json"):
        shutil.copy(FIX / name, work.p(name))
    first = work.claims()[0]
    text = "The measured sleep duration fell by eighteen minutes."
    work.p("text.txt").write_text(text)
    entry = dict(
        evidence_file="text.txt", evidence_hash=pl_text.short_hash(text), evidence_level="full_text"
    )
    jsave(work.p("manifest.json"), {"refs": {"1": entry}})
    item = dict(
        claim_id="c1",
        ref_id="1",
        claim_hash=pl_text.short_hash(first["text"]),
        verdict="supported",
        analysis="Survey",
        evidence_hash=entry["evidence_hash"],
        evidence_quote="A fabricated conclusion about sleep is here.",
    )
    jsave(work.p("verdicts.json"), {"items": [item]})
    rows = [dict(row, reviews=[]) for row in read_paper(paper).items]
    add_citations(work, paper, rows)
    found = next(x for x in rows if x["text"] == first["text"])
    assert found["reviews"][0]["verdict"] == "unverifiable"
    item["evidence_quote"] = text
    jsave(work.p("verdicts.json"), {"items": [item]})
    add_citations(work, paper, rows)
    assert found["reviews"][-1]["quotes"][0]["text"] == text.removesuffix(".")
    work.p("text.txt").write_text("New measurements")
    with pytest.raises(ValueError, match="Source changed"):
        add_citations(work, paper, rows)
