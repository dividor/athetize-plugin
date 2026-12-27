"""Batches for the claim-verifier subagents, and checking the verdicts they send back."""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import pl_text
import pl_validate
from pl_cited_equations import cited_equations, equation_problem, require_equations
from pl_reasons import citation_problem, limit_gap, refuse_unexplained
from pl_review_schema import VERDICTS
from pl_workspace import Work, jload, jsave

NEEDS_QUOTE = {"supported", "partially_supported", "overstated", "contradicted"}


def _evidence_text(work: Work, entry: dict) -> str:
    """Text of the evidence file named by a manifest entry, or "" when there is none."""
    f = entry.get("evidence_file")
    if not f:
        return ""
    path = work.p(f).resolve()
    if not path.is_relative_to(work.root):
        raise ValueError("Evidence must stay inside the citation workspace")
    return path.read_text("utf-8") if path.is_file() else ""


def _identified_abstracts(refs: dict, items) -> None:
    """A file supplied as a paper may contain just its abstract. Bind that check to the file."""
    for item in items:
        entry = refs.get(item["ref_id"], {})
        if (
            item.get("original_verdict") == "abstract_only"
            and item.get("evidence_hash") not in {None, "none"}
            and item["evidence_hash"] == entry.get("evidence_hash")
            and entry.get("evidence_level") == "full_text"
        ):
            entry.update(status="abstract_only", evidence_level="abstract")


def citation_entries(work: Work) -> dict:
    """Check the saved text once per source, including before reusing cached findings."""
    refs = work.manifest().get("refs", {})
    for entry in refs.values():
        level = entry.get("evidence_level")
        if entry.get("status") == "unreadable":
            entry.update(unreadable=True, evidence_level="none")
        if entry.get("status") == "missing" or entry.get("evidence_level") == "none":
            entry.update(
                evidence_level="none", status="missing", evidence_file=None, evidence_hash="none"
            )
            continue
        if not level and not entry.get("evidence_file") and entry.get("status") != "abstract_only":
            continue
        if entry.get("status") == "abstract_only" or level == "abstract":
            entry.update(evidence_level="abstract", status="abstract_only")
        try:
            text = _evidence_text(work, entry)
        except (OSError, UnicodeError):
            text = ""
        if not any(c.isalnum() for c in text):
            entry.update(
                status="missing",
                evidence_level="none",
                evidence_file=None,
                evidence_hash="none",
                evidence_chars=0,
                unreadable=True,
            )
            entry["errors"] = ["No readable text"] + (entry.get("errors") or [])
    _identified_abstracts(refs, work.verdicts().get("items", []))
    return refs


# --------------------------------------------------------------------------
# Checking verdicts from the subagents
# --------------------------------------------------------------------------
def _batch_index(batch: dict) -> dict:
    """(claim id, reference id) -> (claim, reference) for everything a batch asked about."""
    index = {}
    for c in batch["claims"]:
        for r in c["refs"]:
            index[(c["claim_id"], r["ref_id"])] = (c, r)
    return index


def _merge_raw(work: Work, explained: bool = False) -> int:
    """Merge subagent verdict files into verdicts.json (with quote verification).

    With ``explained``, refuse the files when any verdict in them does not say why.
    """
    vdir = work.p("verdicts")
    bdir = work.p("batches")
    store = work.verdicts()
    items = {(i["claim_id"], i["ref_id"]): i for i in store.get("items", [])}
    manifest = citation_entries(work)
    merged = 0
    added = []
    for vf in sorted(vdir.glob("batch-*.json")):
        bf = bdir / vf.name
        batch = jload(bf)
        if not batch:
            continue
        index = _batch_index(batch)
        raw = jload(vf, [])
        if isinstance(raw, dict):
            raw = raw.get("verdicts", [])
        for v in raw:
            key = (v.get("claim_id"), v.get("ref_id"))
            if key not in index:
                continue
            claim, ref = index[key]
            entry = manifest.get(ref["ref_id"], {})
            items[key] = verify_verdict(work, v, claim, ref, entry)
            added.append(items[key])
            merged += 1
    if explained:
        require_equations(work, added)
        refuse_unexplained(
            added,
            "Correct them in the verdict files and run verify again. For checks from an earlier "
            "version, run prepare to check them again.",
        )
    _identified_abstracts(manifest, items.values())
    store["items"] = [current_result(v, manifest.get(v["ref_id"], {})) for v in items.values()]
    store["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    jsave(work.p("verdicts.json"), store)
    return merged


def _confidence(v: dict) -> float:
    """The verifier's confidence as a number from 0 to 1; 0.5 when it is missing or unusable."""
    try:
        return max(0.0, min(1.0, float(v.get("confidence", 0.5))))
    except (TypeError, ValueError):
        return 0.5


def _limit_by_evidence_level(v: dict, verdict: str, level: str, flags: list[str]) -> str:
    """A partial match requires readable evidence for the disputed detail."""
    pl_validate.validate_readability(v)
    if level == "none":
        flags.append("no_source")
        return "unverifiable"
    if v.get("readable") is False or "unreadable" in v.get("flags", []):
        flags.append("unreadable")
        return "unverifiable"
    if level == "abstract" or verdict == "abstract_only":
        flags.append("abstract_only")
        return "abstract_only"
    if "readability_pending" in v.get("flags", []) or (
        verdict == "partially_supported" and "readable" not in v
    ):
        flags.append("readability_pending")
        return "unverifiable"
    if verdict not in VERDICTS or level != "full_text":
        flags.append("invalid_verdict")
        return "unverifiable"
    return verdict


def current_result(v: dict, entry: dict) -> dict:
    """Apply evidence limits to stored checks, including checks from earlier versions."""
    level = entry.get("evidence_level", v.get("evidence_level"))
    if level == "none":
        result = _no_source_verdict(
            v["claim_id"], v["ref_id"], "none", v.get("claim_hash", ""), entry
        )
        if v.get("equations"):
            result["equations"] = v["equations"]
        return result
    if not level or (v["verdict"] == "pending" and level == "full_text"):
        return v
    flags: list[str] = []
    verdict = _limit_by_evidence_level(v, v["verdict"], level, flags)
    if (
        verdict == v["verdict"]
        and level == v.get("evidence_level")
        and set(flags).issubset(v.get("flags", []))
    ):
        return v
    result = dict(
        v,
        verdict=verdict,
        flags=flags,
        evidence_level=level,
        gap=limit_gap(flags, v.get("gap", "")),
    )
    if level != v.get("evidence_level") and not (
        verdict == v["verdict"] == "abstract_only" and level == "abstract"
    ):
        result.update(
            evidence=None,
            evidences=[],
            evidence_quote="",
            evidence_quotes=[],
            analysis="The available source text changed. Recheck this citation.",
            gap="",
        )
        if level == "full_text":
            result["verdict"] = "pending"
    return result


def _quote_list(v: dict, quote: str) -> list[str]:
    """Up to four distinct quotes offered as evidence, the main one first."""
    quotes: list[str] = []
    raw_quotes = v.get("evidence_quotes")
    if isinstance(raw_quotes, list):
        quotes = [str(q).strip() for q in raw_quotes if str(q).strip()]
    if quote and quote not in quotes:
        quotes.insert(0, quote)
    return quotes[:4]


def _find_quotes(text: str, quotes: list[str]) -> tuple[list[dict], int]:
    """Locate each quote in the source text; return (places found, number not found)."""
    evidences: list[dict] = []
    missing = 0
    for q in quotes:
        loc = pl_text.locate_quote(text, q) if text else None
        if loc is None:
            missing += 1
            continue
        evidences.append(
            {
                "start": loc["start"],
                "end": loc["end"],
                "match": loc["mode"],
                "score": loc["score"],
                "page": pl_text.page_at(text, loc["start"]),
                "text": text[loc["start"] : loc["end"]]
                .replace("\f", " ")
                .replace("\n", " ")
                .strip(),
            }
        )
    return evidences, missing


def verify_verdict(work: Work, v: dict, claim: dict, ref: dict, entry: dict) -> dict:
    """Check one verifier verdict against the source text and return the stored verdict record.

    A verdict that needs a quote is downgraded to "unverifiable" when none of its quotes can be
    found in the source.
    """
    verdict = str(v.get("verdict", "")).strip().lower().replace(" ", "_")
    flags: list[str] = []
    analysis = str(v.get("analysis") or "").strip()
    quote = str(v.get("evidence_quote", "")).strip()
    level = ref.get("evidence_level", "none")
    if entry.get("evidence_level") == "none" or entry.get("status") in {"missing", "unreadable"}:
        level = "none"
    elif level != "none" and (
        entry.get("evidence_level") == "abstract" or entry.get("status") == "abstract_only"
    ):
        level = "abstract"
    conf = _confidence(v)
    original = verdict
    evidence = None

    verdict = _limit_by_evidence_level(v, verdict, level, flags)

    quotes = _quote_list(v, quote)
    evidences: list[dict] = []
    if verdict in NEEDS_QUOTE or (verdict == "abstract_only" and quotes):
        evidences, missing = _find_quotes(_evidence_text(work, entry), quotes)
        if not evidences and verdict in NEEDS_QUOTE:
            flags.append("quote_not_found")
            verdict = "unverifiable"
        elif missing:
            flags.append("some_quotes_not_found")
        evidences.sort(key=lambda e: e["start"])
        evidence = evidences[0] if evidences else None
    return {
        "claim_id": claim["claim_id"],
        "ref_id": ref["ref_id"],
        "verdict": verdict,
        "original_verdict": original,
        **({"readable": v["readable"]} if "readable" in v else {}),
        "confidence": conf,
        "analysis": analysis,
        "gap": limit_gap(flags, str(v.get("gap") or "").strip()),
        "evidence_quote": quote,
        "evidence_quotes": quotes,
        "evidence": evidence,
        "evidences": evidences,
        "evidence_level": level,
        "evidence_hash": ref.get("evidence_hash"),
        "claim_hash": claim.get("claim_hash"),
        **(
            {"equations": claim["equations"], "equation_checks": v.get("equation_checks", [])}
            if claim.get("equations")
            else {}
        ),
        "flags": flags,
    }


def verify(work: Work) -> dict:
    """Merge finished verdict files and count the stored verdicts by outcome."""
    merged = _merge_raw(work, explained=True)
    items = work.verdicts().get("items", [])
    counts: dict[str, int] = {}
    downgraded = 0
    for i in items:
        counts[i["verdict"]] = counts.get(i["verdict"], 0) + 1
        if i.get("original_verdict") != i["verdict"]:
            downgraded += 1
    return {"merged_now": merged, "by_verdict": counts, "downgraded_by_checks": downgraded}


def require_reasons(work: Work) -> None:
    """Refuse to report saved citation checks that do not say why they reached their verdict."""
    entries = citation_entries(work)
    pairs = {(c["id"], r) for c in work.claims() for r in c.get("cites", [])}
    items = [
        current_result(v, entries.get(v["ref_id"], {}))
        for v in work.verdicts().get("items", [])
        if (v["claim_id"], v["ref_id"]) in pairs
    ]
    require_equations(work, items)
    refuse_unexplained(
        items,
        "Run prepare, check the batches it writes, then run verify.",
    )


# --------------------------------------------------------------------------
# Batches for the claim-verifier subagents
# --------------------------------------------------------------------------
@dataclass
class _Prep:
    """What ``prepare`` knows while it decides which claim and reference pairs still need work."""

    work: Work
    manifest: dict
    refs: dict
    done: dict
    k_passages: int
    texts: dict[str, str] = field(default_factory=dict)
    auto: int = 0


def _no_source_verdict(claim_id: str, rid: str, ehash: str, chash: str, entry: dict) -> dict:
    """The verdict stored without asking a verifier when a reference has no source text."""
    return {
        "claim_id": claim_id,
        "ref_id": rid,
        "verdict": "unverifiable",
        "original_verdict": "unverifiable",
        "confidence": 1.0,
        "analysis": (
            "The source text could not be read. Add a readable copy and recheck this citation."
            if entry.get("unreadable")
            else "No source text is available for this reference, so the claim could not be "
            "checked."
        ),
        "gap": "",
        "evidence_quote": "",
        "evidence": None,
        "evidence_level": "none",
        "evidence_hash": ehash,
        "claim_hash": chash,
        "flags": ["no_source"],
    }


def _ref_task(prep: _Prep, c: dict, chash: str, rid: str) -> dict | None:
    """What a verifier needs to check a claim against one reference; None if nothing to do."""
    entry = prep.manifest.get(rid)
    if entry is None:
        return None  # not resolved yet; resolve first
    ehash = entry.get("evidence_hash", "none")
    prev = prep.done.get((c["id"], rid), {})
    equations = c.get("equations", [])
    if equation_problem(prev, equations):
        prep.done.pop((c["id"], rid), None)
        prev = {}
    same = prev.get("evidence_hash") == ehash and prev.get("claim_hash") == chash
    recheck = same and "readability_pending" in prev.get("flags", [])
    unexplained = same and not recheck and bool(citation_problem(prev))
    if same and prev["verdict"] != "pending" and not recheck and not unexplained:
        return None
    level = entry.get("evidence_level", "none")
    if level == "none":
        prep.done[(c["id"], rid)] = _no_source_verdict(c["id"], rid, ehash, chash, entry)
        if equations:
            prep.done[(c["id"], rid)]["equations"] = equations
        prep.auto += 1
        return None
    if rid not in prep.texts:
        prep.texts[rid] = _evidence_text(prep.work, entry)
    query = " ".join([c["text"], *equations])
    passages = pl_text.bm25_rank(prep.texts[rid], query, k=prep.k_passages)
    task = {
        "ref_id": rid,
        "citation": entry.get("citation") or prep.refs.get(rid, {}).get("raw", rid),
        "evidence_level": level,
        "evidence_hash": ehash,
        "source_chars": entry.get("evidence_chars"),
        "passages": [{"rank": p["rank"], "page": p["page"], "text": p["text"]} for p in passages],
    }
    if recheck:
        task["previous_partial"] = {
            k: prev.get(k) for k in ("analysis", "evidence_quote", "evidence_quotes", "confidence")
        }
    if unexplained:
        task["previous_check"] = {
            k: prev.get(k)
            for k in ("verdict", "analysis", "evidence_quote", "evidence_quotes", "confidence")
        }
    return task


def _pending_claims(prep: _Prep, claims: list[dict], paras: dict) -> list[dict]:
    """Batch entries for the claims that still have at least one reference to check."""
    pending_claims = []
    for c in claims:
        if not c.get("checkworthy", True) or not c.get("cites"):
            continue
        chash = pl_text.short_hash(c["text"])
        todo_refs = []
        for rid in c["cites"]:
            task = _ref_task(prep, c, chash, rid)
            if task is not None:
                todo_refs.append(task)
        if todo_refs:
            pending_claims.append(
                {
                    "claim_id": c["id"],
                    "claim_text": c["text"],
                    "claim_hash": chash,
                    "type": c.get("type", "empirical"),
                    "paragraph_context": paras[c["para"]]["text"],
                    "refs": todo_refs,
                    **({"equations": c["equations"]} if c.get("equations") else {}),
                }
            )
    return pending_claims


def _write_batches(work: Work, pending_claims: list[dict], batch_size: int) -> int:
    """Replace the old batch and verdict files with fresh batch files; return how many."""
    bdir, vdir = work.p("batches"), work.p("verdicts")
    for d in (bdir, vdir):
        d.mkdir(exist_ok=True)
        for f in d.glob("batch-*.json"):
            f.unlink()
    n_batches = 0
    for i in range(0, len(pending_claims), batch_size):
        n_batches += 1
        name = f"batch-{n_batches:03d}.json"
        jsave(
            bdir / name,
            {"claims": pending_claims[i : i + batch_size], "output_file": f"verdicts/{name}"},
        )
    return n_batches


def prepare(work: Work, batch_size: int = 6, k_passages: int = 5):
    """Write batch files for claims that still need an LLM verdict."""
    _merge_raw(work)  # keep any finished work
    claims = work.claims()
    paper = work.paper()
    paras = {p["id"]: p for p in paper["paragraphs"]}
    manifest = citation_entries(work)
    refs = {r["id"]: r for r in work.refs()}
    store = work.verdicts()
    done = {(i["claim_id"], i["ref_id"]): i for i in store.get("items", [])}
    prep = _Prep(work=work, manifest=manifest, refs=refs, done=done, k_passages=k_passages)

    equations = cited_equations(work)
    for c in claims:
        c["equations"] = equations.get(c["id"], [])
    pending_claims = _pending_claims(prep, claims, paras)

    store["items"] = list(done.values())
    jsave(work.p("verdicts.json"), store)

    n_batches = _write_batches(work, pending_claims, batch_size)
    return {
        "pending_claims": len(pending_claims),
        "batches": n_batches,
        "auto_unverifiable": prep.auto,
    }
