"""Keep the formula introduced by a citation attached to its evidence check."""

from __future__ import annotations

import re

from pl_workspace import Work

_DISPLAY = re.compile(r"\$\$.+?\$\$|\\\[.+?\\\]", re.S)
_TAG = re.compile(r"\\tag\{([A-Za-z0-9.-]+)\}")
_LABELS = {
    "exact": "Exact match",
    "equivalent": "Algebraically equivalent",
    "partial": "Only part matches",
    "different": "Different formula",
    "unverifiable": "Formula could not be verified",
    "context": "The citation supplies context only",
}


def _display(p: dict) -> bool:
    return bool(_DISPLAY.fullmatch(p["text"].strip()) or p.get("visual") == "equation")


def _following(paragraphs: list[dict]) -> dict[str, list[str]]:
    """Collect consecutive displays, stopping at intervening text or a heading."""
    following: dict[str, list[str]] = {}
    lead = None
    for p in paragraphs:
        text = p["text"].strip()
        if _display(p):
            if lead:
                following.setdefault(lead, []).append(text)
        else:
            lead = p["id"] if p.get("kind") == "body" else None
    return following


def cited_equations(work: Work) -> dict[str, list[str]]:
    """Use the final cited passage before a display, or explicit formula paragraph ids."""
    paragraphs = work.paper()["paragraphs"]
    following = _following(paragraphs)
    paras = {p["id"]: p["text"] for p in paragraphs}
    displays = {p["id"]: p["text"] for p in paragraphs if _display(p)}
    last: dict[str, tuple[int, str]] = {}
    result = {}
    for c in work.claims():
        if not c.get("cites") or not c.get("checkworthy", True):
            continue
        pid = c["para"]
        if pid in following:
            pos = paras[pid].rfind(c["text"])
            if pos >= 0 and (pid not in last or pos > last[pid][0]):
                last[pid] = (pos, c["id"])
        if c.get("equation_paras"):
            ids = c["equation_paras"]
            if not isinstance(ids, list) or any(p not in displays for p in ids):
                raise ValueError(f"{c['id']}: equation_paras must identify displayed equations")
            result[c["id"]] = [displays[p] for p in ids]
    for pid, (_, cid) in last.items():
        extra = [f for f in result.get(cid, []) if f not in following[pid]]
        result[cid] = following[pid] + extra
    return result


def _problem(check: dict, verdict: str) -> str:
    match = check.get("match")
    if not isinstance(match, str) or match not in _LABELS:
        return "give the equation match status"
    for name in ("location", "comparison"):
        if not isinstance(check.get(name), str) or not check[name].strip():
            return f"give the equation {name}"
    if len(check["comparison"].split()) < 5:
        return "explain the term-by-term comparison"
    if match in {"different", "partial", "unverifiable"} and verdict == "supported":
        return "the equation does not establish full support"
    if match == "unverifiable" and verdict != "unverifiable":
        return "an unreadable formula requires an unverifiable verdict"
    return ""


def equation_problem(item: dict, expected: list[str]) -> str:
    if item.get("equations", []) != expected:
        return "the cited equation changed or has not been checked"
    if not expected or item.get("evidence_level") != "full_text":
        return ""
    checks = item.get("equation_checks")
    if not isinstance(checks, list) or len(checks) != len(expected):
        return "supply one entry in equation_checks per display"
    for check in checks:
        if not isinstance(check, dict):
            return "each equation check must be an object"
        problem = _problem(check, item["verdict"])
        if problem:
            return problem
    return ""


def require_equations(work: Work, items: list[dict]) -> None:
    expected = cited_equations(work)
    for item in items:
        issue = equation_problem(item, expected.get(item["claim_id"], []))
        if issue:
            raise ValueError(
                f"{item['claim_id']}, reference {item['ref_id']}: {issue}. "
                "Run prepare, check the displayed equations and run verify."
            )


def analysis_with_equations(item: dict) -> str:
    parts = [item["analysis"]]
    if item.get("evidence_level") == "full_text":
        for formula, check in zip(item.get("equations", []), item.get("equation_checks", [])):
            tag = _TAG.search(formula)
            name = f"Equation ({tag[1]})" if tag else "Displayed equation"
            parts.append(
                f"{name} — {_LABELS[check['match']]}. {check['location']}. {check['comparison']}"
            )
    return " ".join(parts)
