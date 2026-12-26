"""Apply a reviewer's passage decisions without inferring scope from keywords."""

from __future__ import annotations

import json
from collections import Counter

from pl_manuscript import digest
from pl_review_schema import CHECK_CATEGORIES, validate_review

CODE = {"code", "math"}


def inventory(data: dict) -> dict:
    passages = [
        dict(
            index=i,
            id=c["id"],
            section=c["section"],
            kind=c["kind"],
            text=c["text"],
            hash=c["hash"],
        )
        for i, c in enumerate(data["claims"])
    ]
    return dict(inventory=digest(json.dumps(passages)), passages=passages)


def _decision(group: dict) -> tuple[str, str]:
    if not isinstance(group, dict) or len(group) != 2 or "indices" not in group:
        raise ValueError("Supply indices and one scope decision")
    key = next(k for k in group if k != "indices")
    value = group[key]
    if (
        key not in ("check", "exclude", "results")
        or not isinstance(value, str)
        or not value.strip()
    ):
        raise ValueError("Expected a check category or a reason for exclude or results")
    if key == "check" and value not in CHECK_CATEGORIES:
        raise ValueError("Unknown code check category")
    return key, value.strip()


def _decisions(plan: dict, paper: dict) -> dict:
    if not isinstance(plan, dict) or plan.get("inventory") != paper["inventory"]:
        raise ValueError("Scope decisions do not match this inventory")
    if set(plan) != {"inventory", "groups"} or not isinstance(plan["groups"], list):
        raise ValueError("Supply the inventory fingerprint and decision groups")
    decisions = {}
    size = len(paper["passages"])
    for group in plan["groups"]:
        choice = _decision(group)
        if not isinstance(group["indices"], list) or not group["indices"]:
            raise ValueError("Each decision requires a nonempty list of indices")
        for i in group["indices"]:
            if type(i) is not int or not 0 <= i < size or i in decisions:
                raise ValueError(f"Invalid or repeated passage index: {i}")
            decisions[i] = choice
    if len(decisions) != size:
        raise ValueError(
            f"Missing scope decisions for {sorted(set(range(size)) - decisions.keys())}"
        )
    return decisions


def _exclude(row: dict, reason: str, results: bool) -> int:
    row["code_exclusion"] = reason
    if results:
        row["needs_results"] = True
    reviews = row.pop("reviews", [])
    kept = [r for r in reviews if r["type"] not in CODE]
    if kept:
        row["reviews"] = kept
    pending = [k for k in row.pop("pending", []) if k not in CODE]
    if pending:
        row["pending"] = pending
    return len(reviews) - len(kept)


def apply_scope(data: dict, plan: dict) -> dict:
    choices = _decisions(plan, inventory(data))
    counts: Counter = Counter()
    removed = 0
    for i, row in enumerate(data["claims"]):
        key, value = choices[i]
        counts[key] += 1
        row.pop("needs_results", None)
        if key == "check":
            row.pop("code_exclusion", None)
            row["code_check"] = value
        else:
            row.pop("code_check", None)
            removed += _exclude(row, value, key == "results")
    used = {k for c in data["claims"] for r in c.get("reviews", []) for k in r["sources"]}
    data["sources"] = {k: v for k, v in data["sources"].items() if k in used}
    validate_review(data)
    return dict(passages=len(choices), decisions=counts, removed_findings=removed)


def _code_status(row: dict) -> str:
    if CODE.intersection(row.get("pending", [])):
        return "missing"
    if row.get("code_exclusion"):
        return "excluded"
    checks = [r for r in row["reviews"] if r["type"] in CODE]
    if not checks or any(r["state"] != "current" for r in checks):
        return "missing"
    if any(r["verdict"] in {"unverifiable", "requires_runtime"} for r in checks):
        return "open"
    return "assessed"


def code_coverage(rows: list[dict]) -> dict:
    result: dict = {}
    for row in rows:
        row["code_status"] = _code_status(row)
    counts = Counter(r["code_status"] for r in rows)
    result["code"] = {key: counts[key] for key in ("assessed", "open", "excluded", "missing")}
    needs_results = sum(bool(r.get("needs_results")) for r in rows)
    if needs_results:
        result["needs_results"] = needs_results
    return result
