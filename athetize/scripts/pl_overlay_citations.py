"""Revalidate existing citation findings before placing them in a scientific reader."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

import pl_text
import pl_validate
from pl_cited_equations import analysis_with_equations
from pl_verify import citation_entries, current_result, require_reasons, verify_verdict
from pl_workspace import Work


def _citation(
    work: Work, claim: dict, ref: dict, entry: dict, prior: dict
) -> tuple[dict, dict | None]:
    required = entry.get("evidence_file")
    if required:
        source = work.p(required).resolve()
        if not source.is_relative_to(work.root):
            raise ValueError("Evidence must stay inside the citation workspace")
        if pl_text.short_hash(source.read_text("utf-8")) != entry.get("evidence_hash"):
            raise ValueError(f"Source changed for {ref['id']}. Recheck citations.")
    elif entry.get("evidence_level", "none") != "none":
        raise ValueError("Missing citation evidence")
    result = dict(
        type="citations",
        claim_id=claim["id"],
        sources=[],
        state="current",
        reference=ref["raw"],
        ref_id=ref["id"],
        match=entry.get("exists"),
        link="https://doi.org/" + quote(ref["doi"]) if ref.get("doi") else "",
        retracted=entry.get("retracted", False),
    )
    if not prior:
        return (
            dict(result, verdict="unverifiable", reason="This reference has not been checked."),
            None,
        )
    if entry.get("evidence_level") == "none":
        prior = current_result(prior, entry)
    if prior["claim_hash"] != pl_text.short_hash(claim["text"]) or prior[
        "evidence_hash"
    ] != entry.get("evidence_hash", "none"):
        raise ValueError(f"Stale citation for {claim['id']}. Recheck citations.")
    checked = verify_verdict(work, prior, prior, dict(entry, ref_id=ref["id"]), entry)
    return (
        dict(
            result,
            verdict=checked["verdict"],
            reason=analysis_with_equations(checked),
            gap=checked["gap"],
            basis=checked["evidence_level"],
            quotes=[dict(text=e["text"], page=e.get("page")) for e in checked["evidences"]],
        ),
        checked,
    )


def _locate(rows: list[dict], claim: dict) -> dict:
    text = pl_text.clean_extracted(claim["text"])
    matches = [
        row
        for row in rows
        if ("para" not in row or row["para"] == claim["para"])
        and text in pl_text.clean_extracted(row["text"])
    ]
    if len(matches) != 1:
        raise ValueError(f"Cannot locate citation {claim['id']} uniquely in the reader")
    return matches[0]


def add_citations(work: Work, path: Path, rows: list[dict]) -> tuple[int, list[dict]]:
    """Return the reference count and the same verified verdicts for the citation cards."""
    verified: list[dict] = []
    if work.paper()["sha256"] != pl_text.sha256_file(path):
        raise ValueError("The citation workspace belongs to a different manuscript revision")
    errors, _ = pl_validate.validate(work)
    if errors:
        raise ValueError(errors)
    require_reasons(work)
    refs = {r["id"]: r for r in work.refs()}
    entries = citation_entries(work)
    lookup = {(v["claim_id"], v["ref_id"]): v for v in work.verdicts()["items"]}
    for claim in work.claims():
        if not claim.get("checkworthy", True):
            continue
        row = _locate(rows, claim)
        reviews = row["reviews"]
        if not claim.get("cites"):
            reviews.append(
                dict(
                    type="citations",
                    claim_id=claim["id"],
                    verdict="uncited",
                    state="current",
                    reason="No reference accompanies this claim.",
                    sources=[],
                )
            )
        for rid in claim.get("cites", []):
            review, checked = _citation(
                work, claim, refs[rid], entries.get(rid, {}), lookup.get((claim["id"], rid), {})
            )
            if checked is not None:
                verified.append(checked)
            if pl_text.clean_extracted(row["text"]) != pl_text.clean_extracted(claim["text"]):
                review["statement"] = claim["text"]
            review["suggestions"] = [
                s["suggested"]
                for s in work.suggestions()
                if s.get("claim_id") == claim["id"] and s.get("suggested")
            ]
            reviews.append(review)
    return len(refs), verified
