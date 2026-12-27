"""Turn the selected code checks in a manuscript audit into anchored Word notes."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from pl_evidence import REVISION, check_path, source_link
from pl_manuscript import passage_hash
from pl_reasons import reason_parts
from pl_workspace import Work, jload

_LABELS = {
    "supported": "Supported",
    "partially_supported": "Partly supported",
    "overstated": "Overstated",
    "unsupported": "Unsupported",
    "contradicted": "Contradicted",
    "unverifiable": "Cannot verify",
    "interpretation": "Interpretation",
    "requires_runtime": "Needs a run or its outputs",
}


@dataclass
class PassageNote:
    para: str
    offset: int
    text: str
    paragraphs: list
    findings: int
    layer: str = "code"


def _location(source: dict) -> dict:
    """Rebuild the pinned GitHub link from validated fields, never an arbitrary audit URL."""
    path = source["path"]
    check_path(path)
    commit = source["commit"]
    if not re.fullmatch(REVISION, commit):
        raise ValueError("Invalid reviewed code revision")
    label = path
    if "start" in source:
        lo, hi = source["start"], source["end"]
        if type(lo) is not int or type(hi) is not int or not 1 <= lo <= hi:
            raise ValueError("Invalid reviewed code lines")
        label += f":{lo}" if lo == hi else f":{lo}–{hi}"
    return {"t": f"{source['repo']}/{label} ({commit[:10]})", "href": source_link(source)}


def _finding(review: dict, sources: dict) -> list:
    linked = [sources[key] for key in review["sources"]]
    stale = review["state"] != "current" or any(
        s["state"] not in {"unchanged", "moved"} for s in linked
    )
    label = "Needs rechecking" if stale else _LABELS[review["verdict"]]
    lines: list = [[{"t": "Code Check — " + label, "b": True}]]
    if stale:
        lines.append("The evidence changed. These links show the previously reviewed revision.")
    else:
        parts = reason_parts(review["verdict"], review.get("gap", ""), review["reason"], "code")
        for title, text in parts:
            lines.append([{"t": title + ": ", "b": True}, {"t": text}])
        for field in ("conditions", "limitations"):
            if review.get(field) and review[field] not in [*lines, review["reason"]]:
                lines.append(review[field])
    steps = [] if stale else review.get("calculation", [])
    for step in steps:
        place = dict(sources[step["source"]], start=step["start"], end=step["end"])
        lines.append(["Calculation: ", {"t": step["code"]}, " in ", _location(place)])
    if linked:
        links: list = []
        for source in linked:
            if links:
                links.append(", ")
            links.append(_location(source))
        lines.append(links)
    return lines


def _passage(row: dict, reviews: list, sources: dict, paragraphs: dict) -> PassageNote:
    para = row.get("para")
    start = row.get("offset", 0)
    text = row["text"]
    if (
        not isinstance(para, str)
        or para not in paragraphs
        or type(start) is not int
        or start < 0
        or not text
        or not paragraphs[para].startswith(text, start)
        or passage_hash(row["kind"], text, row.get("image_hash", "")) != row["hash"]
    ):
        raise ValueError("Cannot locate a code finding in this manuscript. Run review again.")
    lines: list = []
    for review in reviews:
        if lines:
            lines.append([])
        lines.extend(_finding(review, sources))
    return PassageNote(para, start, text, lines, len(reviews))


def selected_checks(
    work: Work, paper: dict, selection: str | None
) -> tuple[bool, list[PassageNote]]:
    """Use the completed audit by default. A deliberate single-layer export is also possible."""
    if selection == "citations":
        return True, []
    audit = jload(work.p("audit.json"), {})
    coverage = audit.get("summary", {}).get("coverage", {})
    if "code" not in coverage:
        if selection in {"both", "code"}:
            raise ValueError("Run the code review and save audit.json before exporting code.")
        return True, []
    if not audit.get("paper_hash") or audit["paper_hash"] != paper["sha256"]:
        raise ValueError("Run review again to bind audit.json to this manuscript revision.")
    if Path(paper["source_file"]).suffix.lower() not in {".docx", ".pdf"}:
        raise ValueError("Word code comments require a Word manuscript or a matched PDF review.")
    if selection == "both" and "citations" not in coverage:
        raise ValueError("Run the combined review before exporting both checks.")
    return selection != "code" and "citations" in coverage, report_code_notes(paper, audit)


def report_code_notes(paper: dict, audit: dict) -> list[PassageNote]:
    """Anchor the code findings displayed in the report."""
    paragraphs = {p["id"]: p["text"] for p in paper["paragraphs"]}
    notes = []
    for row in audit["rows"]:
        reviews = [v for v in row["reviews"] if v["type"] in {"code", "math"}]
        if reviews:
            notes.append(_passage(row, reviews, audit["sources"], paragraphs))
    return notes
