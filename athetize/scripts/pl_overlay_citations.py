"""Revalidate existing citation findings before placing them in a scientific reader."""

from __future__ import annotations

from pathlib import Path

import pl_text
import pl_validate
from pl_verify import verify_verdict
from pl_workspace import Work


def _citation(work: Work, claim: dict, ref: dict, entry: dict, prior: dict) -> dict:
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
        sources=[],
        state="current",
        reference=ref["raw"],
        retracted=entry.get("retracted", False),
    )
    if not prior:
        return dict(result, verdict="unverifiable", reason="This reference has not been checked.")
    if prior["claim_hash"] != pl_text.short_hash(claim["text"]) or prior[
        "evidence_hash"
    ] != entry.get("evidence_hash", "none"):
        raise ValueError(f"Stale citation for {claim['id']}. Recheck citations.")
    checked = verify_verdict(work, prior, prior, dict(entry, ref_id=ref["id"]), entry)
    return dict(
        result,
        verdict=checked["verdict"],
        reason=checked["analysis"] or "No explanation was recorded.",
        basis=checked["evidence_level"],
        quotes=[dict(text=e["text"], page=e.get("page")) for e in checked["evidences"]],
    )


def add_citations(work: Work, path: Path, rows: list[dict]) -> None:
    if work.paper()["sha256"] != pl_text.sha256_file(path):
        raise ValueError("The citation workspace belongs to a different manuscript revision")
    errors, _ = pl_validate.validate(work)
    if errors:
        raise ValueError(errors)
    refs = {r["id"]: r for r in work.refs()}
    entries = work.manifest()["refs"]
    lookup = {(v["claim_id"], v["ref_id"]): v for v in work.verdicts()["items"]}
    for claim in work.claims():
        matches = [row for row in rows if claim["text"] in row["text"]]
        if len(matches) != 1:
            raise ValueError(f"Cannot locate citation {claim['id']} uniquely in the reader")
        reviews = matches[0]["reviews"]
        if not claim.get("cites"):
            reviews.append(
                dict(
                    type="citations",
                    verdict="uncited",
                    state="current",
                    reason="No reference accompanies this claim.",
                    sources=[],
                )
            )
        for rid in claim.get("cites", []):
            review = _citation(
                work, claim, refs[rid], entries.get(rid, {}), lookup.get((claim["id"], rid), {})
            )
            review["statement"] = claim["text"]
            review["suggestions"] = [
                s["suggested"]
                for s in work.suggestions()
                if s.get("claim_id") == claim["id"] and s.get("suggested")
            ]
            reviews.append(review)
