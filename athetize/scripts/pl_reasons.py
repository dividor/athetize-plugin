"""Every decision says why. The same rules cover citation checks and code findings.

`analysis` (citations) or `reason` (code) says what the source or the code shows. `gap` says what
is missing from it, or differs, and is required for every decision that falls short of support.
"""

from __future__ import annotations

from collections import defaultdict

# Shown above the reason in the report and in Word comments. The report template has a copy.
WHY = {
    "supported": "Why supported",
    "partially_supported": "Why only partly supported",
    "overstated": "Why overstated",
    "unsupported": "Why not supported",
    "contradicted": "Why contradicted",
    "unverifiable": "Why it can't be verified",
    "abstract_only": "Why only the abstract was checked",
    "requires_runtime": "Why run evidence is needed",
    "interpretation": "Why this is context only",
    "uncited": "Why it needs a citation",
    "pending": "Why it has not been checked",
}

# These judge the claim itself, so the gap has to be about that claim.
JUDGED = {"partially_supported", "overstated", "unsupported", "contradicted"}
NEEDS_GAP = JUDGED | {"unverifiable", "requires_runtime", "interpretation"}
MIN_WORDS = 4
MAX_PASSAGES = 2

# Outcomes that the helper decides, whatever the verifier wrote.
_LIMITS = {
    "abstract_only": "Only the abstract was available. The full paper is needed to check this "
    "claim.",
    "unreadable": "The part of the source needed to check this claim could not be read.",
    "readability_pending": "An earlier check did not record whether this passage could be read. "
    "Recheck this citation.",
    "invalid_verdict": "The check did not return a verdict that Athetize recognizes. Recheck this "
    "citation.",
    "quote_not_found": "The passage quoted as evidence could not be found in the source, so the "
    "original verdict was not accepted. Recheck this citation.",
}
_DECIDED = {*_LIMITS, "no_source"}


def _plain(text: object) -> str:
    return " ".join(str(text or "").lower().split()).rstrip(".")


def limit_gap(flags: list[str], gap: str = "") -> str:
    """Why the helper limited a verdict, or the verifier's own gap when it did not."""
    if "unreadable" in flags and gap:
        return gap
    return next((_LIMITS[flag] for flag in flags if flag in _LIMITS), gap)


def reason_parts(verdict: str, gap: str, finding: str, shown_by: str) -> list[tuple[str, str]]:
    """Titled text for a decision: why it fell short first, then what the evidence shows."""
    if not gap:
        return [(WHY[verdict], finding)]
    parts = [(WHY[verdict], gap)]
    if finding:
        parts.append((f"What the {shown_by} shows", finding))
    return parts


def gap_problem(verdict: str, gap: object, *others: object) -> str:
    """What is wrong with the gap given for a verdict, or "" when it is acceptable."""
    text = _plain(gap)
    if verdict == "supported" and text:
        return "a supported finding cannot have a `gap`"
    if verdict not in NEEDS_GAP:
        return ""
    if not text:
        return "say in `gap` what is missing or different"
    if len(text.split()) < MIN_WORDS:
        return "write `gap` as a full sentence"
    if text in {_plain(other) for other in others}:
        return "`gap` repeats another field instead of saying what is missing or different"
    return ""


def citation_problem(item: dict) -> str:
    """What a citation verdict leaves unexplained, or "" when it says why."""
    if not _plain(item.get("analysis")):
        return "say in `analysis` what the source shows"
    if item["verdict"] != "supported" and _DECIDED & set(item.get("flags", [])):
        return ""
    return gap_problem(item["verdict"], item.get("gap"), item["analysis"])


def _repeated(claims: list[dict]) -> set[str]:
    """Gaps given for more passages than one specific explanation could fit."""
    used: dict[str, set[str]] = defaultdict(set)
    for claim in claims:
        for review in claim.get("reviews", []):
            if review["verdict"] in JUDGED:
                used[_plain(review.get("gap"))].add(claim["id"])
    return {gap for gap, ids in used.items() if gap and len(ids) > MAX_PASSAGES}


def _review_problem(review: dict, repeated: set[str]) -> str:
    problem = gap_problem(
        review["verdict"], review.get("gap"), review["reason"], review["limitations"]
    )
    if not problem and review["verdict"] in JUDGED and _plain(review.get("gap")) in repeated:
        return f"the same `gap` is used for more than {MAX_PASSAGES} passages. Say what is " + (
            "missing or different in this one"
        )
    return problem


def check_reasons(claims: list[dict]) -> None:
    """Refuse code findings that do not say why the verdict falls short of support."""
    repeated = _repeated(claims)
    problems = []
    for claim in claims:
        for review in claim.get("reviews", []):
            problem = _review_problem(review, repeated)
            if problem:
                label = f"{claim['text'][:60]} ({claim['id']})"
                problems.append(f"- {label}, {review['verdict']}: {problem}")
    if problems:
        raise ValueError("These findings do not say why.\n" + "\n".join(problems))


def refuse_unexplained(items: list[dict], advice: str) -> None:
    """Refuse citation verdicts that do not say why, naming each claim and reference."""
    problems = [
        f"- {item['claim_id']}, reference {item['ref_id']}, {item['verdict']}: {problem}"
        for item in items
        for problem in [citation_problem(item)]
        if problem
    ]
    if problems:
        raise ValueError(f"These citation checks do not say why. {advice}\n" + "\n".join(problems))
