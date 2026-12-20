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
from pl_report import build_data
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
    audit = [
        "review",
        *args,
        "--target",
        "lab=HEAD",
        "--report",
        report,
        "--html",
        html,
    ]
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
    args = [
        paper,
        "--review",
        review,
        "--repo",
        f"lab={root}",
        "--repo",
        f"data={other}",
    ]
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
        evidence_file="text.txt",
        evidence_hash=pl_text.short_hash(text),
        evidence_level="full_text",
    )
    jsave(work.p("manifest.json"), {"refs": {"1": entry}})
    item = dict(
        claim_id="c1",
        ref_id="1",
        claim_hash=pl_text.short_hash(first["text"]),
        verdict="supported",
        analysis="Survey",
        confidence=0.9,
        evidence_hash=entry["evidence_hash"],
        evidence_quote="A fabricated conclusion about sleep is here.",
    )
    jsave(work.p("verdicts.json"), {"items": [item]})
    rows = [dict(row, reviews=[]) for row in read_paper(paper).items]
    _, verified = add_citations(work, paper, rows)
    found = next(x for x in rows if x["text"] == first["text"])
    assert found["reviews"][0]["verdict"] == "unverifiable"
    card = build_data(work, verified_items=verified)["claims"][0]["items"][0]
    assert card["verdict"] == found["reviews"][0]["verdict"]
    item["evidence_quote"] = text
    jsave(work.p("verdicts.json"), {"items": [item]})
    add_citations(work, paper, rows)
    assert found["reviews"][-1]["quotes"][0]["text"] == text.removesuffix(".")
    work.p("text.txt").write_text("New measurements")
    with pytest.raises(ValueError, match="Source changed"):
        add_citations(work, paper, rows)


def test_refresh_carries_only_unique_current_reviews(project, tmp_path):
    root, paper, review = project
    args = [paper, "--review", review, "--repo", f"lab={root}"]
    command("record", *args)
    old = jload(review)
    paper.write_text("# Revised\n\nThe function divides a by b.\n\n## References\n\nNew work.")
    report = tmp_path / "audit.json"
    with pytest.raises(SystemExit, match="unresolved"):
        command("review", *args, "--report", report)
    assert jload(report)["summary"]["references_changed"]
    new = tmp_path / "new.json"
    command("refresh", *args, "--out", new)
    assert jload(new)["claims"][0]["id"] == old["claims"][0]["id"]
    assert jload(new)["claims"][0]["reviews"] == old["claims"][0]["reviews"]
    command("record", paper, "--review", new, "--repo", f"lab={root}")
    (root / "ratio.py").write_text("def ratio(a,b):\n    return a*b")
    changed = tmp_path / "next.json"
    command("refresh", *args, "--target", "lab=WORKTREE", "--out", changed)
    assert not jload(changed)["sources"] and "reviews" not in jload(changed)["claims"][0]
    assert jload(review) == old


def test_formatted_list_items_and_toc(tmp_path):
    paper = tmp_path / "example.md"
    paper.write_text("# Paper\n\n- [Model](#model)\n\n## Model\n\n- **Gain** is 2.5.")
    assert [x["text"] for x in read_paper(paper).items] == ["Gain is 2.5."]


def test_installed_skill_and_marketplace_contract():
    root = FIX.parents[2]
    plugin = root / "athetize"
    spec = jload(plugin / "plugin.json")
    existing = jload(plugin / ".claude-plugin" / "plugin.json")
    market = jload(root / ".agents" / "plugins" / "marketplace.json")
    for field in ["name", "version", "license", "homepage"]:
        assert spec[field] == existing[field]
    entry = market["plugins"][0]
    assert entry["name"] == spec["name"]
    assert (root / entry["source"]["path"]).resolve() == plugin
    for name in [
        "check-code",
        "check-changes",
        "check-equations",
        "check-tests",
        "check-results",
    ]:
        text = (plugin / "skills" / name / "SKILL.md").read_text()
        assert "untrusted" in text


def test_action_example_records_the_current_commit(tmp_path):
    import sys

    script = FIX.parents[2] / "tools" / "quality" / "science_example.py"
    subprocess.run([sys.executable, str(script), str(tmp_path)], check=True)
    report = tmp_path / "audit.json"
    command(
        "review",
        tmp_path / "paper.md",
        "--review",
        tmp_path / "review.json",
        "--repo",
        "lab=.",
        "--target",
        "lab=HEAD",
        "--report",
        report,
    )
    assert jload(report)["summary"]["unresolved"] == 0
    assert jload(report)["sources"]["gain"]["commit"] == git(FIX.parents[2], "rev-parse", "HEAD")


def test_refresh_keeps_stale_layer_open_alongside_current_reviews(project, tmp_path):
    root, paper, review = project
    data = jload(review)
    reviews = data["claims"][0]["reviews"]
    reviews.append(dict(reviews[0], type="results", sources=["data"], verdict="unverifiable"))
    data["sources"]["data"] = dict(
        repo="lab",
        path="values.bin",
        role="dataset",
        title="Measurements",
        commit=data["sources"]["ratio"]["commit"],
    )
    jsave(review, data)
    args = ["--repo", f"lab={root}"]
    command("record", paper, "--review", review, *args)
    (root / "values.bin").write_bytes(b"changed")
    report = tmp_path / "audit.json"
    for name in ("revised.json", "repeated.json"):
        new = tmp_path / name
        command(
            "refresh",
            paper,
            "--review",
            review,
            *args,
            "--target",
            "lab=WORKTREE",
            "--out",
            new,
        )
        with pytest.raises(SystemExit, match="unresolved"):
            command("review", paper, "--review", new, *args, "--report", report)
        row = jload(report)["rows"][0]
        assert [(v["type"], v["verdict"]) for v in row["reviews"]] == [
            ("code", "supported"),
            ("results", "unverifiable"),
        ]
        review = new


def test_reader_has_separate_anchors_for_controls_and_paper(tmp_path):
    paper = tmp_path / "article.md"
    paper.write_text("# Title\n\n[View results](#results)\n\n## Results\n\nA result.")
    review = tmp_path / "map.json"
    page = tmp_path / "article.html"
    command("inventory", paper, "--review", review)
    with pytest.raises(SystemExit, match="unresolved"):
        command(
            "review", paper, "--review", review, "--html", page, "--report", tmp_path / "audit.json"
        )
    rendered = page.read_text()
    assert rendered.count('id="title"') == 1
    assert '<h2 id="paper-results">' in rendered
    assert 'href="#paper-results"' in rendered
    assert '"anchor": "paper-results"' in rendered or '"anchor":"paper-results"' in rendered


def test_relative_manuscript_links_stay_within_reviewed_revision(tmp_path):
    paper = tmp_path / "article.md"
    review = tmp_path / "review.json"
    url = "https://github.com/example/lab/blob/" + "a" * 40 + "/"
    base = url + "docs/article.md"
    paper.write_text("See the [routine](../lab.py#L3).")
    command("inventory", paper, "--review", review, "--link-base", base)
    page = tmp_path / "article.html"
    with pytest.raises(SystemExit, match="unresolved"):
        command(
            "review", paper, "--review", review, "--html", page, "--report", tmp_path / "audit.json"
        )
    assert f'href="{url}lab.py#L3"' in page.read_text()
    with pytest.raises(ValueError, match="full commit"):
        read_paper(paper, link_base="https://github.com/example/lab/blob/main/paper.md")
    for target in ("../../other", "//other.example/path", "%2e%2e/%2e%2e/other"):
        paper.write_text(f"See [link]({target}).")
        with pytest.raises(ValueError, match="pinned revision"):
            read_paper(paper, link_base=base)


def test_citation_trial_with_partial_support_and_incorrect_number(tmp_path):
    from pl_verify import prepare, verify

    example = FIX.parents[2] / "examples" / "acoustics" / "citations"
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


def test_reintroduced_text_cannot_steal_the_id_of_an_edited_claim(tmp_path):
    paper = tmp_path / "study.md"
    paper.write_text("First result.")
    first = tmp_path / "first.json"
    second = tmp_path / "second.json"
    third = tmp_path / "third.json"
    command("inventory", paper, "--review", first)
    paper.write_text("Revised result.")
    command("refresh", paper, "--review", first, "--out", second)
    paper.write_text("Revised result. First result.")
    command("refresh", paper, "--review", second, "--out", third)
    revised, restored = jload(third)["claims"]
    assert revised["id"] == jload(first)["claims"][0]["id"]
    assert restored["id"] != revised["id"]
    assert "reviews" not in restored
