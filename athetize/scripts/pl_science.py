"""Command line for building and auditing a separate, versioned review file."""

from __future__ import annotations

import argparse
import json
import subprocess
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

from pl_cites import coverage
from pl_compare import compare
from pl_equation_code import add_calculation_lines, check_equation_code
from pl_evidence import Repository, check_commits, inspect_source
from pl_manuscript import Paper, digest, read_paper
from pl_overlay_citations import add_citations
from pl_reading import check_reading, reading
from pl_reasons import check_reasons
from pl_report import attach_word_download, build_data, safe_json_for_html
from pl_scope import apply_scope, code_coverage, inventory
from pl_text import sha256_file
from pl_validate import validate_review
from pl_workspace import Work, jsave


def _unique(items: list) -> dict:
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Duplicate key in review")
    return result


def _mapping(values: list[str]) -> dict:
    pairs = []
    for value in values:
        key, sep, location = value.partition("=")
        if not key or not sep or not location:
            raise ValueError("Expected NAME=VALUE")
        pairs.append((key, location))
    return _unique(pairs)


def _sources(args: argparse.Namespace, data: dict) -> dict:
    if args.action == "record":
        check_commits(data["sources"])
    repos = {key: Repository(Path(path)) for key, path in _mapping(args.repo).items()}
    selected = _mapping(args.target)
    names = {e["repo"] for e in data["sources"].values()}
    if names != repos.keys() or selected.keys() - names:
        raise ValueError(f"Supply --repo NAME=PATH for exactly {sorted(names)}")
    targets = {
        key: ref if ref == "WORKTREE" else repos[key].revision(ref) for key, ref in selected.items()
    }
    result = {}
    for key, entry in data["sources"].items():
        name = entry["repo"]
        target = targets.get(name, entry["commit"])
        result[key] = inspect_source(repos[name], entry, target, args.action == "record")
    return result


def _page(paper: Paper, report: dict) -> str:
    # Scope manuscript IDs and local links together, including Pandoc footnotes.
    for element in paper.article.iter():
        if "id" in element.attrib:
            element.set("id", "paper-" + element.attrib["id"])
        if element.get("href", "").startswith("#"):
            element.set("href", "#paper-" + element.attrib["href"][1:])
    headings = [dict(h, anchor="paper-" + h["anchor"]) for h in paper.headings]
    for i, node in enumerate(paper.targets):
        ET.SubElement(node, "span", {"data-item": str(i)})
    template = (Path(__file__).resolve().parents[1] / "templates" / "report.html").read_text(
        "utf-8"
    )
    article = ET.tostring(paper.article, encoding="unicode", method="html")
    template = template.replace('<html lang="en">', '<html lang="en" data-code-review>', 1)
    shell = template.replace(
        "/*__ATHETIZE_DATA__*/null", safe_json_for_html(dict(report, headings=headings))
    )
    return shell.replace("<!--ARTICLE-->", article, 1)


def _combine_equations(reviews: list[dict]) -> list[dict]:
    """Keep distinct assessments, folding repeated equation findings into Code."""
    combined = list(reviews)
    for equation in reviews:
        if equation["type"] != "math" or not equation.get("symbols"):
            continue
        for code in combined:
            if code["type"] != "code" or code.get("symbols"):
                continue
            shared = {k: equation[k] for k in ("symbols", "calculation") if k in equation}
            if equation == dict(code, type="math", reviewer=equation["reviewer"], **shared):
                code.update(shared)
                code["symbol_reviewer"] = equation["reviewer"]
                combined.remove(equation)
                break
    return combined


def _coverage(rows: list[dict], citations: Path | None, check_code: bool) -> dict:
    result = code_coverage(rows) if check_code else {}
    if citations:
        markers = coverage(Work(citations))
        pairs = [
            v for r in rows for v in r["reviews"] if v["type"] == "citations" and "ref_id" in v
        ]
        result["citations"] = dict(
            markers=markers["citation_markers"],
            uncovered=markers["uncovered_markers"],
            pairs=len(pairs),
            missing=sum("basis" not in v for v in pairs),
            no_text=sum(v.get("basis") == "none" for v in pairs),
        )
    return result


def _problems(row: dict) -> list[str]:
    result = []
    if row["status"] not in {"unchanged", "moved"}:
        result.append(row["status"])
    if row.get("code_status") == "missing":
        result.append("code not reviewed")
    elif not row["reviews"] and not row.get("code_exclusion"):
        result.append("not reviewed")
    for review in row["reviews"]:
        if review["state"] == "stale":
            result.append("evidence changed")
        elif review["verdict"] not in {"supported", "interpretation"}:
            result.append(review["verdict"])
        if review.get("retracted"):
            result.append("retraction or concern")
    return result


def _review_totals(rows: list[dict]) -> dict:
    totals: dict[str, Counter] = defaultdict(Counter)
    for row in rows:
        for layer in row.get("pending", []):
            row["reviews"].append(
                dict(
                    type=layer,
                    verdict="unverifiable",
                    state="current",
                    sources=[],
                    reason="Evidence changed. Review this layer again.",
                )
            )
        row["reviews"] = _combine_equations(row["reviews"])
        for review in row["reviews"]:
            label = "stale" if review["state"] == "stale" else review["verdict"]
            totals[review["type"]][label] += 1
    return totals


def _check_completion(summary: dict) -> None:
    coverage_counts = summary["coverage"]
    cited = coverage_counts.get("citations", {})
    if (
        coverage_counts.get("code", {}).get("missing")
        or cited.get("missing")
        or cited.get("uncovered")
    ):
        raise SystemExit("Incomplete review. Check the unresolved coverage gaps in the audit.")
    if summary["unresolved"]:
        raise SystemExit("Review unresolved items in the report.")


def _checks_code(args: argparse.Namespace, data: dict, totals: dict) -> bool:
    return bool(
        args.repo
        or not args.citations
        or {"code", "math"} & totals.keys()
        or any("code_exclusion" in c or "code_check" in c for c in data["claims"])
    )


def _audit(args: argparse.Namespace, data: dict, paper: Paper, sources: dict) -> None:
    rows, removed = compare(data["claims"], paper.items, sources)
    add_calculation_lines(rows, sources)
    references = None
    if args.citations:
        references, verified = add_citations(Work(args.citations), args.paper, rows)
    totals = _review_totals(rows)
    coverage_counts = _coverage(rows, args.citations, _checks_code(args, data, totals))
    for row in rows:
        row["issues"] = _problems(row)
    references_changed = data["references_hash"] != digest("\n".join(paper.references))
    summary = dict(
        compared=bool(
            args.target or removed or references_changed or any(r["changes"] for r in rows)
        ),
        references_changed=references_changed,
        references=references,
        verdicts=totals,
        coverage=coverage_counts,
        paper_changes=sum(r["status"] != "unchanged" for r in rows),
        source_changes=sum(s["state"] != "unchanged" for s in sources.values()),
        passages=len(rows),
        sources=len(sources),
        removed=len(removed),
        changed=sum(bool(r["changes"]) for r in rows),
        unresolved=sum(bool(r["issues"]) for r in rows) + len(removed) + int(references_changed),
    )
    paper_hash = sha256_file(args.paper)
    report = dict(
        summary=summary,
        paper=args.paper.name,
        paper_hash=paper_hash,
        paper_url=(data.get("link_base", "") if data.get("paper_hash") == paper_hash else ""),
        rows=rows,
        removed=removed,
        sources=sources,
        headings=paper.headings,
    )
    if args.report:
        jsave(args.report, report)
    if args.html:
        if args.citations:
            library = build_data(Work(args.citations), verified_items=verified)
            del library["meta"]["generated"]
            report["library"] = library
        if args.html.parent.resolve() == args.report.parent.resolve():
            workspace = Work(args.html.parent)
            if workspace.p("paper.json").is_file():
                attach_word_download(report, workspace)
        args.html.write_text(_page(paper, report), "utf-8")
    print(json.dumps(summary))
    _check_completion(summary)


def _output(path: Path, suffix: str, inputs: list) -> None:
    if path.suffix != suffix or path.is_symlink() or path.resolve() in inputs:
        raise ValueError(f"Choose a separate {suffix} output")
    if path.exists() and path.stat().st_nlink > 1:
        raise ValueError("Refusing to write a linked file")
    inputs.append(path.resolve())


def _same_text(data: dict, paper: Paper) -> bool:
    if data["references_hash"] != digest("\n".join(paper.references)):
        return False
    keys = ("hash", "section", "text", "kind")
    return [[x[k] for k in keys] for x in data["claims"]] == [
        [x[k] for k in keys] for x in paper.items
    ]


def _refresh(data: dict, paper: Paper, sources: dict, out: Path) -> None:
    rows, removed = compare(data["claims"], paper.items, sources)
    retained: set[str] = set()
    carried = 0
    for item, row in zip(paper.items, rows):
        current = [
            {k: v for k, v in r.items() if k != "state"}
            for r in row["reviews"]
            if r["state"] == "current"
        ]
        item["id"] = row["id"]
        for key in ("code_exclusion", "needs_results", "code_check"):
            if key in row:
                item[key] = row[key]
        pending = set(row.get("pending", []))
        pending.update(r["type"] for r in row["reviews"] if r["state"] == "stale")
        if pending:
            item["pending"] = sorted(pending)
        if current:
            item["reviews"] = current
            carried += len(current)
            retained.update(k for review in current for k in review["sources"])
    data["claims"] = paper.items
    data["references_hash"] = digest("\n".join(paper.references))
    data["sources"] = {k: v for k, v in data["sources"].items() if k in retained}
    validate_review(data)
    jsave(out, data)
    print(json.dumps(dict(carried=carried, removed=len(removed), passages=len(rows))))


def _scope(args: argparse.Namespace) -> None:
    data = json.loads(args.review.read_text("utf-8"), object_pairs_hook=_unique)
    validate_review(data)
    if not args.decisions and not args.out:
        print(json.dumps(inventory(data), ensure_ascii=False))
        return
    if not args.decisions or not args.out:
        raise ValueError("Supply --decisions and --out together")
    _output(args.out, ".json", [args.review.resolve(), args.decisions.resolve()])
    if args.out.exists():
        raise ValueError("Choose a new review file to preserve earlier judgments")
    plan = json.loads(args.decisions.read_text("utf-8"), object_pairs_hook=_unique)
    summary = apply_scope(data, plan)
    jsave(args.out, data)
    print(json.dumps(summary))


def _read(args: argparse.Namespace, data: dict) -> Paper:
    """Read the paper as the review did, and keep a PDF's text in ``data`` for next time."""
    files = (args.review, getattr(args, "out", None))
    folders = [getattr(args, "citations", None), *(f.parent for f in files if f)]
    read = reading(args.paper, data, [Path(f) for f in folders if f])
    paragraphs = None
    if read is None:
        data.pop("reading", None)
    else:
        data["reading"] = read
        paragraphs = read["paragraphs"]
    return read_paper(
        args.paper, data["group_rows"], data["end_before"], data.get("link_base", ""), paragraphs
    )


def _run(args: argparse.Namespace) -> None:
    if args.action == "scope-code":
        _scope(args)
        return
    inputs = [args.paper.resolve()]
    if args.action == "inventory":
        _output(args.review, ".json", inputs)
        if args.review.exists():
            raise ValueError("Choose a new review file to preserve earlier judgments")
        scope = dict(
            group_rows=args.group_rows, end_before=args.end_before, link_base=args.link_base
        )
        paper = _read(args, scope)
        jsave(
            args.review,
            dict(
                format=1,
                references_hash=digest("\n".join(paper.references)),
                claims=paper.items,
                sources={},
                **scope,
            ),
        )
        print(json.dumps(dict(passages=len(paper.items))))
        return
    _output(args.review, ".json", inputs)
    data = json.loads(args.review.read_text("utf-8"), object_pairs_hook=_unique)
    validate_review(data)
    paper = _read(args, data)
    sources = _sources(args, data)
    if args.action == "refresh":
        _output(args.out, ".json", inputs)
        if args.out.exists():
            raise ValueError("Use a fresh output path for the revised map")
        _refresh(data, paper, sources, args.out)
        return
    check_reading(data, _same_text(data, paper))
    check_equation_code(data["claims"], sources)
    check_reasons(data["claims"])
    if args.action == "record":
        if not _same_text(data, paper):
            raise ValueError("Manuscript changed. Inventory and review the changed passages.")
        data["paper_hash"] = sha256_file(args.paper)
        jsave(args.review, data)
        print(json.dumps(dict(passages=len(paper.items), sources=len(sources))))
        return
    _output(args.report, ".json", inputs)
    if args.html:
        _output(args.html, ".html", inputs)
    _audit(args, data, paper, sources)


def run(args: argparse.Namespace) -> None:
    try:
        _run(args)
    except (
        ValueError,
        TypeError,
        KeyError,
        OSError,
        subprocess.CalledProcessError,
    ) as exc:
        raise SystemExit(f"Cannot {args.action} this review: {exc}") from exc


def commands(sub) -> None:
    scope = sub.add_parser("scope-code")
    scope.set_defaults(fn=run, action="scope-code")
    scope.add_argument("--review", required=True, type=Path)
    scope.add_argument("--decisions", type=Path)
    scope.add_argument("--out", type=Path)
    for name in ("inventory", "record", "review", "refresh"):
        parser = sub.add_parser(name)
        parser.set_defaults(fn=run, action=name, target=[])
        parser.add_argument("paper", type=Path)
        parser.add_argument("--review", required=True, type=Path)
        if name == "inventory":
            parser.add_argument("--group-rows", action="store_true")
            parser.add_argument("--end-before", default="")
            parser.add_argument("--link-base", default="", metavar="PINNED_GITHUB_FILE_URL")
        else:
            parser.add_argument("--repo", action="append", default=[], metavar="NAME=PATH")
        if name in {"review", "refresh"}:
            parser.add_argument("--target", action="append", metavar="NAME=REVISION")
        if name == "refresh":
            parser.add_argument("--out", required=True, type=Path)
        if name == "review":
            parser.add_argument("--citations", type=Path)
            parser.add_argument("--report", required=True, type=Path)
            parser.add_argument("--html", type=Path)
