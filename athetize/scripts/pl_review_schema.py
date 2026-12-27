"""Validate evidence maps before trusting their relationships or displaying verdicts."""

from __future__ import annotations

import re
from datetime import date

from pl_evidence import REVISION, check_path
from pl_manuscript import passage_hash

ROLES = {
    "implementation",
    "configuration",
    "input",
    "run",
    "dependency",
    "dataset",
    "test",
    "result",
}
CHECK_CATEGORIES = ("implementation", "configuration", "processing")
LAYERS = {"code", "math", "tests", "results"}

VERDICTS = (
    "supported",
    "partially_supported",
    "overstated",
    "unsupported",
    "contradicted",
    "unverifiable",
)


def required(row: dict, *names: str) -> None:
    if not isinstance(row, dict):
        raise ValueError("Expected a review object")
    for name in names:
        if not isinstance(row.get(name), str) or not row[name].strip():
            raise ValueError(f"Missing text for {name}")


def _source(row: dict) -> None:
    required(row, "repo", "path", "commit", "role", "title")
    check_path(row["path"])
    if row["role"] not in ROLES or not re.fullmatch(REVISION, row["commit"]):
        raise ValueError("Invalid evidence role or commit")
    if row["role"] in {"dependency", "dataset"}:
        if "start" in row or "end" in row:
            raise ValueError("Dependencies and datasets must cover the whole file")
    elif "start" not in row or "end" not in row:
        raise ValueError("Evidence needs inclusive start and end lines")


def _support(review: dict, linked: list[dict]) -> None:
    roles = {item["role"] for item in linked}
    needed = {
        "code": {"implementation"},
        "math": {"implementation"},
        "tests": {"test"},
        "results": {"dataset", "result"},
    }[review["type"]]
    if not needed <= roles:
        raise ValueError("Support lacks the required evidence type")
    if review["type"] == "math" and not review.get("symbols"):
        raise ValueError("Explain the correspondence of equation symbols")
    if review["scope"] == "experiment":
        if not {"run", "configuration"} <= roles or review.get("enabled") is not True:
            raise ValueError("Experiment support requires enabled configuration and run evidence")
        if not isinstance(review.get("run_commits", {}), dict):
            raise ValueError("Expected named run revisions")
        for evidence in linked:
            if evidence["commit"] != review.get("run_commits", {}).get(evidence["repo"]):
                raise ValueError("Experiment and reviewed revisions must match for support")


def _equation_fields(review: dict) -> None:
    symbols = review.get("symbols", {})
    if not isinstance(symbols, dict) or any(
        value is not None and (not isinstance(value, str) or not value.strip())
        for value in symbols.values()
    ):
        raise ValueError("Expected each equation symbol to map to text, or null when absent")
    steps = review.get("calculation", [])
    if not isinstance(steps, list) or (steps and not symbols):
        raise ValueError("Expected a list of calculation steps with a symbol map")
    for step in steps:
        required(step, "source", "code")
        if step["source"] not in review["sources"]:
            raise ValueError("A calculation must come from a source of the same finding")


def _assessment(review: dict, sources: dict) -> None:
    required(
        review,
        "type",
        "verdict",
        "reason",
        "scope",
        "conditions",
        "limitations",
        "reviewer",
        "date",
    )
    date.fromisoformat(review["date"])
    if review["type"] not in LAYERS or review["scope"] not in {"static", "experiment"}:
        raise ValueError("Unknown review type or scope")
    if review["verdict"] not in (*VERDICTS, "interpretation", "requires_runtime"):
        raise ValueError("Unknown scientific verdict")
    keys = review["sources"]
    if not isinstance(keys, list) or len(set(keys)) != len(keys) or set(keys) - sources.keys():
        raise ValueError("Unknown or duplicate evidence keys")
    if not keys and review["verdict"] not in {
        "unverifiable",
        "interpretation",
        "requires_runtime",
    }:
        raise ValueError("A scientific judgment requires evidence")
    if "gap" in review and not isinstance(review["gap"], str):
        raise ValueError("Expected text for gap")
    _equation_fields(review)
    if review["verdict"] == "supported":
        _support(review, [sources[key] for key in keys])


def _check_exclusion(item: dict) -> None:
    if "code_check" in item and (
        item["code_check"] not in CHECK_CATEGORIES or "code_exclusion" in item
    ):
        raise ValueError("Expected one code_check category without a code exclusion")
    if "needs_results" in item and (
        item["needs_results"] is not True or "code_exclusion" not in item
    ):
        raise ValueError("Only a code exclusion may specify needs_results as true")
    if "code_exclusion" not in item:
        return
    required(item, "code_exclusion")
    layers = set(item.get("pending", [])) | {r["type"] for r in item.get("reviews", [])}
    if layers & {"code", "math"}:
        raise ValueError("A code finding or pending check cannot also have a code exclusion")


def validate_review(data: dict) -> None:
    if not isinstance(data, dict) or not isinstance(data["sources"], dict):
        raise ValueError("Expected a review with named sources")
    if data["format"] != 1 or not isinstance(data["claims"], list) or not data["claims"]:
        raise ValueError("Expected a nonempty version 1 review")
    sources = data["sources"]
    for name, entry in sources.items():
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+", name):
            raise ValueError("Invalid evidence key")
        _source(entry)
    ids: set[str] = set()
    used: set[str] = set()
    for item in data["claims"]:
        required(item, "id", "kind", "text", "hash")
        if item["id"] in ids or item["hash"] != passage_hash(
            item["kind"], item["text"], item.get("image_hash", "")
        ):
            raise ValueError("Duplicate ID or invalid passage fingerprint")
        ids.add(item["id"])
        pending = item.get("pending", [])
        if not isinstance(pending, list) or set(pending) - LAYERS:
            raise ValueError("Invalid pending layers")
        for review in item.get("reviews", []):
            _assessment(review, sources)
            used.update(review["sources"])
        _check_exclusion(item)
    if set(sources) - used:
        raise ValueError(f"Unused evidence: {sorted(set(sources) - used)}")
