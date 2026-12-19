"""Command line for building and auditing a separate, versioned review file."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from xml.etree import ElementTree as ET

from pl_compare import compare
from pl_evidence import Repository, inspect_source
from pl_manuscript import Paper, read_paper
from pl_overlay_citations import add_citations
from pl_report import safe_json_for_html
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
    for i, node in enumerate(paper.targets):
        ET.SubElement(node, "span", {"data-item": str(i)})
    template = (Path(__file__).resolve().parents[1] / "templates" / "reader.html").read_text(
        "utf-8"
    )
    article = ET.tostring(paper.article, encoding="unicode", method="html")
    shell = template.replace("/*DATA*/null", safe_json_for_html(report))
    return shell.replace("<!--ARTICLE-->", article, 1)


def _problems(row: dict) -> list[str]:
    result = []
    if row["status"] not in {"unchanged", "moved"}:
        result.append(row["status"])
    if not row["reviews"]:
        result.append("not reviewed")
    for review in row["reviews"]:
        if review["state"] == "stale":
            result.append("evidence changed")
        elif review["verdict"] not in {"supported", "interpretation"}:
            result.append(review["verdict"])
        if review.get("retracted"):
            result.append("retraction or concern")
    return result


def _audit(args: argparse.Namespace, data: dict, paper: Paper, sources: dict) -> None:
    rows, removed = compare(data["claims"], paper.items, sources)
    if args.citations:
        add_citations(Work(args.citations), args.paper, rows)
    for row in rows:
        row["issues"] = _problems(row)
    summary = dict(
        passages=len(rows),
        sources=len(sources),
        removed=len(removed),
        changed=sum(bool(r["changes"]) for r in rows),
        unresolved=sum(bool(r["issues"]) for r in rows) + len(removed),
    )
    report = dict(
        summary=summary, rows=rows, removed=removed, sources=sources, headings=paper.headings
    )
    if args.report:
        jsave(args.report, report)
    if args.html:
        args.html.write_text(_page(paper, report), "utf-8")
    print(json.dumps(summary))
    if summary["unresolved"]:
        raise SystemExit("Review unresolved items in the report.")


def _output(path: Path, suffix: str, inputs: list) -> None:
    if path.suffix != suffix or path.is_symlink() or path.resolve() in inputs:
        raise ValueError(f"Choose a separate {suffix} output")
    if path.exists() and path.stat().st_nlink > 1:
        raise ValueError("Refusing to write a linked file")
    inputs.append(path.resolve())


def _run(args: argparse.Namespace) -> None:
    inputs = [args.paper.resolve()]
    if args.action == "inventory":
        _output(args.review, ".json", inputs)
        if args.review.exists():
            raise ValueError("Choose a new review file to preserve earlier judgments")
        paper = read_paper(args.paper, args.group_rows, args.end_before)
        jsave(
            args.review,
            dict(
                format=1,
                claims=paper.items,
                sources={},
                group_rows=args.group_rows,
                end_before=args.end_before,
            ),
        )
        print(json.dumps(dict(passages=len(paper.items))))
        return
    _output(args.review, ".json", inputs)
    data = json.loads(args.review.read_text("utf-8"), object_pairs_hook=_unique)
    validate_review(data)
    paper = read_paper(args.paper, data["group_rows"], data["end_before"])
    sources = _sources(args, data)
    if args.action == "record":
        if [
            dict((k, v) for k, v in item.items() if k != "reviews") for item in data["claims"]
        ] != paper.items:
            raise ValueError("Manuscript changed. Inventory and review the changed passages.")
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
    except (ValueError, TypeError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Cannot {args.action} this review: {exc}") from exc


def commands(sub) -> None:
    for name in ("inventory", "record", "review"):
        parser = sub.add_parser(name)
        parser.set_defaults(fn=run, action=name, target=[])
        parser.add_argument("paper", type=Path)
        parser.add_argument("--review", required=True, type=Path)
        if name == "inventory":
            parser.add_argument("--group-rows", action="store_true")
            parser.add_argument("--end-before", default="")
        else:
            parser.add_argument("--repo", action="append", default=[], metavar="NAME=PATH")
        if name == "review":
            parser.add_argument("--target", action="append", metavar="NAME=REVISION")
            parser.add_argument("--citations", type=Path)
            parser.add_argument("--report", required=True, type=Path)
            parser.add_argument("--html", type=Path)
