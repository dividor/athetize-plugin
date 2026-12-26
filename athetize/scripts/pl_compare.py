"""Compare manuscripts and attach earlier assessments only to unambiguous matches."""

from __future__ import annotations

from collections import Counter, defaultdict
from difflib import SequenceMatcher


def matches(old: list[dict], new: list[dict]) -> dict[int, int]:
    if [r["hash"] for r in old] == [r["hash"] for r in new] and [r["section"] for r in old] == [
        r["section"] for r in new
    ]:
        return {i: i for i in range(len(new))}
    pairs: dict[int, int] = {}
    for fields in (("section", "hash"), ("hash",)):
        first: dict[tuple, list[int]] = defaultdict(list)
        last: dict[tuple, list[int]] = defaultdict(list)
        for collection, index in [(old, first), (new, last)]:
            for i, item in enumerate(collection):
                index[tuple(item[k] for k in fields)].append(i)
        for key, indices in last.items():
            if len(indices) == len(first[key]) == 1:
                pairs[indices[0]] = first[key][0]
    return pairs


def _edited(old: list[dict], new: list[dict], pairs: dict[int, int]) -> dict[int, int]:
    """Only pair replacements bounded by matching passages. Never reuse their verdicts."""
    analysis = SequenceMatcher(
        None, [x["hash"] for x in old], [x["hash"] for x in new], autojunk=False
    )
    edited = {}
    retained = set(pairs.values())
    for op, a, b, c, d in analysis.get_opcodes():
        prior = [i for i in range(a, b) if i not in retained]
        current = [i for i in range(c, d) if i not in pairs]
        if op == "replace" and len(prior) == len(current) == 1:
            x, y = prior[0], current[0]
            if old[x]["kind"] == new[y]["kind"]:
                edited[y] = x
    return edited


def _attach(row: dict, original: dict, sources: dict) -> None:
    row["id"] = original["id"]
    if row["section"] == original["section"]:
        for key in ("code_exclusion", "needs_results", "code_check"):
            if key in original:
                row[key] = original[key]
    if original.get("pending"):
        row["pending"] = original["pending"]
        row["changes"].append("Review again: " + ", ".join(row["pending"]))
    for review in original.get("reviews", []):
        problems = []
        for key in review["sources"]:
            evidence = sources[key]
            state = evidence["state"]
            if state != "unchanged":
                row["changes"].append(f"{key} ({evidence['path']}): {state}")
            if state not in {"unchanged", "moved"}:
                problems.append(key)
        row["reviews"].append(dict(review, state="stale" if problems else "current"))


def _fresh_id(key: str, reserved: set[str]) -> str:
    candidate = key
    index = 1
    while candidate in reserved:
        index += 1
        candidate = f"{key}-{index}"
    reserved.add(candidate)
    return candidate


def compare(old: list[dict], new: list[dict], sources: dict) -> tuple[list[dict], list[dict]]:
    baseline = [{k: v for k, v in x.items() if k != "reviews"} for x in old]
    pairs = matches(baseline, new)
    edited = _edited(old, new, pairs)
    retained = set(pairs.values()) | set(edited.values())
    removed = [item for i, item in enumerate(old) if i not in retained]
    reserved = {item["id"] for item in old}
    hashes = Counter(x["hash"] for x in old)
    rows = []
    for i, item in enumerate(new):
        row = dict(item, changes=[], reviews=[], status="unchanged")
        if i in pairs:
            previous = old[pairs[i]]
            if previous["section"] != item["section"] or pairs[i] != i:
                row["status"] = "moved"
                row["changes"].append(f"Previously item {pairs[i]+1} in {previous['section']}")
            _attach(row, previous, sources)
        elif i in edited:
            previous = old[edited[i]]
            row.update(id=previous["id"], status="modified")
            row["changes"].append("Previously: " + previous["text"])
        else:
            row["id"] = _fresh_id(row["id"], reserved)
            row["status"] = "ambiguous" if hashes[item["hash"]] else "new"
            row["changes"].append("Passage is " + row["status"])
        rows.append(row)
    return rows, removed
