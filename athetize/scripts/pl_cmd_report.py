"""Athetize commands that check claims and write things for the person to read.

These are the download request, the report, the suggestions and the Word export.
"""

from __future__ import annotations

from pathlib import Path

import pl_core
import pl_docx
import pl_text
from pl_cmd_setup import out
from pl_cmd_sources import _needs_rows
from pl_core import Work, jsave
from pl_identify import _ref_title, _ref_year
from pl_report import refresh_word_download, saved_manuscript
from pl_suggest import citation_notes, report_notes
from pl_verify import require_reasons
from pl_word_code import selected_checks


def _request_links(ref: dict, e: dict, proxy: str) -> list[tuple[str, str]]:
    """Labelled links for getting hold of one reference, most direct first."""
    doi = (e.get("doi") if e.get("exists") == "verified" else None) or ref.get("doi")
    links = []
    if doi:
        links.append(("DOI", f"https://doi.org/{doi}"))
        if proxy:
            links.append(("Library", proxy.rstrip("/") + "/" + doi))
    if ref.get("url") and not (doi and doi.lower() in ref["url"].lower()):
        links.append(("Link", ref["url"]))
    for u in (e.get("oa_urls") or [])[:2] if e.get("exists") == "verified" else []:
        links.append(("Open access", u))
    su = pl_core._search_urls(ref, e)
    links += [("Google Scholar", su["scholar"]), ("WorldCat", su["worldcat"])]
    return links


def _request_item(n: int, row: dict, ref: dict, e: dict, proxy: str) -> dict:
    """One entry of the download request: what to get and where to look for it."""
    links = _request_links(ref, e, proxy)
    return {
        "n": n,
        "id": row["id"],
        "status": row["status"],
        "claims_affected": row["claims_affected"],
        "citation": pl_core._clean_raw(ref.get("raw") or row["citation"]),
        "short": row["citation"],
        "title": _ref_title(ref),
        "year": _ref_year(ref),
        "links": [{"label": a, "url": b} for a, b in dict.fromkeys(links)],
    }


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _request_overview(summary: dict) -> str:
    """One paragraph saying how much of the check depends on the listed references."""
    if not summary["need_source"]:
        return "Every reference that qualifies already has its full text."
    kinds = []
    if summary["abstract_only"]:
        kinds.append(_plural(summary["abstract_only"], "has", "have") + " only an abstract")
    if summary["no_text"]:
        kinds.append(_plural(summary["no_text"], "has", "have") + " no text at all")
    relying = _plural(summary["claims_relying"], "claim relies", "claims rely")
    text = (
        f"This list covers {summary['need_source']} of the paper's {summary['references']} "
        "references: "
        + " and ".join(kinds)
        + f". {relying} on at least one of them and cannot be fully checked until it is added. "
        "The list is ordered by how many claims depend on each work, so the first few matter most."
    )
    if summary["abstract_only"]:
        text += " Athetize marks those citations as Abstract only until the full text is available."
    return text


# Links that go straight to the work, as opposed to a search for it.
_DIRECT_LINKS = ("DOI", "Library", "Link", "Open access")


def _request_row(it: dict) -> str:
    """One table row of the download request: the work, what depends on it and where to get it."""
    direct = [link for link in it["links"] if link["label"] in _DIRECT_LINKS]
    links = " · ".join(f"[{link['label']}]({link['url']})" for link in direct or it["links"])
    has = "abstract" if it["status"] == "abstract_only" else "nothing"
    short = it["short"]
    if len(short) >= 140:  # cut by the status listing: end on a whole word
        short = short.rsplit(" ", 1)[0] + "\u2026"
    work = f"[{it['id']}] {short}".replace("|", "\\|")
    return f"| {work} | {it['claims_affected']} | {has} | {links} |"


def _request_markdown(items: list[dict], proxy: str, summary: dict) -> str:
    """The download request as a short Markdown page: one table row for each work."""
    lines = [
        "# Sources needed: " + _plural(len(items), "reference", "references"),
        "",
        _request_overview(summary),
        "",
        "Save the original PDFs in a folder and tell Athetize where to find it. "
        "Keep whatever file names you get. Athetize reads each file and matches it to a "
        "reference. If a PDF is unavailable, you can supply a saved web page, Word document "
        "or text file. For a book, the cited pages are enough. You can skip any sources you "
        "cannot get. The report shows which claims still need evidence."
        + (" The Library links go through your library sign-in." if proxy else ""),
        "",
    ]
    if items:
        lines += ["| Reference | Claims | Text so far | Get it |", "|---|---|---|---|"]
        lines += [_request_row(it) for it in items]
        lines.append("")
    return "\n".join(lines)


def cmd_request_sources(args):
    """Write a download request.

    It lists every reference still lacking full text, with links and where to save it.
    """
    work = Work(args.work)
    cfg = pl_core.load_config()
    folder = args.folder or cfg.get("download_folder") or "~/Downloads"
    proxy = args.proxy if args.proxy is not None else (cfg.get("library_doi_proxy") or "")
    manifest = work.manifest().get("refs", {})
    refs = {r["id"]: r for r in work.refs()}
    rows = [
        r
        for r in _needs_rows(work, not args.missing_only)
        if r["claims_affected"] >= args.min_claims
    ]
    items = [
        _request_item(n, r, refs[r["id"]], manifest.get(r["id"], {}), proxy)
        for n, r in enumerate(rows, 1)
    ]
    summary = pl_core.sources_needed(len(refs), {r["id"]: r["status"] for r in rows}, work.claims())
    md = _request_markdown(items, proxy, summary)
    work.p(pl_core.REQUEST_FILE).write_text(md, encoding="utf-8")
    jsave(work.p("source_request.json"), {"folder": folder, "summary": summary, "items": items})
    out(
        {
            "request_file": str(work.p(pl_core.REQUEST_FILE)),
            "folder": folder,
            "count": len(items),
            "summary": summary,
            "items": [
                {k: it[k] for k in ("n", "id", "claims_affected", "status", "short", "citation")}
                for it in items
            ],
        }
    )


def cmd_prepare(args):
    res = pl_core.prepare(Work(args.work), batch_size=args.batch_size, k_passages=args.passages)
    out(res)


def cmd_verify(args):
    try:
        out(pl_core.verify(Work(args.work)))
    except ValueError as exc:
        raise SystemExit(f"Cannot save these checks. {exc}") from exc


def _require_reasons(work: Work) -> None:
    """Stop when a saved citation check does not say why it reached its verdict."""
    try:
        require_reasons(work)
    except ValueError as exc:
        raise SystemExit(f"Cannot report these checks. {exc}") from exc


def cmd_build(args):
    work = Work(args.work)
    _require_reasons(work)
    path = pl_core.build_report(work, Path(args.out) if args.out else None)
    data = pl_core.build_data(work)
    print(f"Wrote {path} ({path.stat().st_size // 1024} KB)")
    provisional = sum(1 for c in data["claims"] if c["provisional"])
    if provisional:
        print(f"Abstract only: {_plural(provisional, 'claim needs', 'claims need')} full text.")
    else:
        print("Abstract only: none.")
    for p in data["problems"]:
        print("warning:", p)


def cmd_carry_over(args):
    out(pl_core.carry_over(Work(args.work), Work(args.from_)))


def cmd_link_cites(args):
    out(pl_core.link_cites(Work(args.work), write=not args.dry_run))


def cmd_coverage(args):
    res = pl_core.coverage(Work(args.work))
    if args.para:
        res["items"] = [i for i in res["items"] if i["para"] in set(args.para.split(","))]
    out(res)


def cmd_suggest_prepare(args):
    out(pl_core.suggest_prepare(Work(args.work), batch_size=args.batch_size))


def cmd_merge_suggestions(args):
    work = Work(args.work)
    n = pl_core.merge_suggestions(work, replace=args.replace)
    errors, warnings = pl_core.validate(work)
    errs = [e for e in errors if e.startswith(("suggestions.json", "s"))]
    if args.replace:
        print(f"Rebuilt suggestions.json from the part files ({n} suggestions).")
    else:
        print(f"Merged {n} new suggestions ({len(work.suggestions())} total).")
    for e in errs:
        print("ERROR", e)


def _find_manuscript(work: Work, paper: dict, given) -> Path:
    """Pick the Word file to edit: the one given, else the saved one, or a copy of the PDF."""
    if given is None:
        try:
            saved = saved_manuscript(work, paper)
        except (ValueError, OSError) as exc:
            raise SystemExit(f"Cannot export Word copy. {exc}") from exc
        if saved is None:
            raise SystemExit("The Word export needs a Word or PDF paper: pass --paper FILE.docx.")
        return saved
    src = Path(given).expanduser()
    if not src.exists() or src.suffix.lower() != ".docx":
        raise SystemExit(f"{src} is not a Word (.docx) file.")
    if pl_text.sha256_file(src) != paper.get("sha256"):
        print(
            "Warning: this .docx differs from the one that was checked; "
            "unmatched paragraphs will be skipped."
        )
    return src


def _chosen_suggestions(work: Work, only, exclude) -> list:
    """The saved suggestions, limited to the `only` ids and without the `exclude` ids."""
    sugs = work.suggestions()
    if only:
        keep = set(only.split(","))
        sugs = [x for x in sugs if x["id"] in keep]
    if exclude:
        drop = set(exclude.split(","))
        sugs = [x for x in sugs if x["id"] not in drop]
    return sugs


def cmd_export_docx(args):
    work = Work(args.work)
    paper = work.paper()
    src = _find_manuscript(work, paper, args.paper)
    try:
        citations, code_notes = selected_checks(work, paper, getattr(args, "checks", None))
    except (ValueError, KeyError, TypeError) as exc:
        raise SystemExit(f"Cannot export code comments. {exc}") from exc
    sugs = _chosen_suggestions(work, args.only, args.exclude) if citations else []
    outp = Path(args.out) if args.out else work.p(pl_core.word_export_name(paper, src.name))
    if citations and not args.no_notes:
        _require_reasons(work)
    library = pl_core.build_data(work) if citations and not args.no_notes else None
    notes = report_notes(library, separate_assessments=True) if library and sugs else {}
    assessments = citation_notes(library) if library else []
    if args.no_notes:
        code_notes = []
    try:
        res = pl_docx.apply(
            src,
            outp,
            paper,
            sugs,
            author=args.author,
            notes=notes,
            passage_notes=assessments + code_notes,
        )
    except ValueError as exc:
        raise SystemExit(f"Cannot export Word copy. {exc}") from exc
    _describe_word_export(outp, res, args.author, notes, assessments, code_notes)
    report = work.p("report.html")
    if report.exists() and outp.resolve() == work.p(pl_core.word_export_name(paper)):
        try:
            refresh_word_download(work, src, args.author)
        except ValueError as exc:
            raise SystemExit(
                f"Word copy saved, but report.html could not be updated. {exc}"
            ) from exc
        print("Updated report.html. Download Word now uses the checks selected in the report.")


def _describe_word_export(outp, res, author, notes, assessments, code_notes):
    """Report each type of comment separately from tracked edits."""
    ok = [r for r in res if r["applied"]]
    print(
        f"Wrote {outp}: {len(ok)} of {len(res)} suggestions applied as tracked changes"
        + (", each with a comment explaining why" if notes and ok else "")
        + f" (author: {author})."
    )
    if assessments:
        pairs = sum(note.findings for note in assessments)
        print(f"Added {len(assessments)} citation comments covering {pairs} source checks.")
    if code_notes:
        count = sum(note.findings for note in code_notes)
        print(f"Added {len(code_notes)} code comments covering {count} findings.")
    for r in res:
        if not r["applied"]:
            print(f"  skipped {r['id']}: {r['reason']}")
