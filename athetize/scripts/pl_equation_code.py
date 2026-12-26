"""Check that an equation finding links to the code it names, and find the exact lines."""

from __future__ import annotations

import re

from pl_evidence import source_link

# These verdicts say what the code calculates, so the reader must be able to see the calculation.
CONCLUSIVE = {"supported", "partially_supported", "overstated", "contradicted"}
NAMED_CODE = re.compile(r"`([^`]+)`")


def _words(text: str) -> str:
    return " ".join(text.split())


def locate(code: str, source: dict) -> tuple[int, int] | None:
    """First and last line numbers of code inside a source excerpt, ignoring line breaks."""
    joined = ""
    starts: list[tuple[int, int]] = []
    for number, line in enumerate(source["excerpt"].split("\n"), source.get("start", 1)):
        if line.strip():
            joined += " " if joined else ""
            starts.append((len(joined), number))
            joined += _words(line)
    wanted = _words(code)
    before = r"(?<!\w)" if re.match(r"\w", wanted) else ""
    after = r"(?!\w)" if re.search(r"\w$", wanted) else ""
    found = re.search(before + re.escape(wanted) + after, joined) if wanted else None
    if not found:
        return None
    first = [number for offset, number in starts if offset <= found.start()][-1]
    last = [number for offset, number in starts if offset < found.end()][-1]
    return first, last


def _symbol_problems(review: dict, linked: list[dict]) -> list[str]:
    problems = []
    conclusive = review["verdict"] in CONCLUSIVE
    for symbol, value in review["symbols"].items():
        names = NAMED_CODE.findall(value or "")
        if value is None and review["verdict"] == "supported":
            problems.append(f"{symbol} has no counterpart in the code, so support is not shown")
        elif value is not None and conclusive and not names:
            problems.append(f"put the code for {symbol} in backticks, copied from a linked source")
        problems += [
            f"{symbol} names `{name}`, which is not in the linked lines"
            for name in names
            if not any(locate(name, source) for source in linked)
        ]
    return problems


def _calculation_problems(review: dict, sources: dict) -> list[str]:
    steps = review.get("calculation", [])
    if review["verdict"] in CONCLUSIVE and not steps:
        return ["add `calculation` with the statement that evaluates the equation"]
    problems = [
        f"the calculation `{step['code']}` is not in source {step['source']}"
        for step in steps
        if not locate(step["code"], sources[step["source"]])
    ]
    code = {"excerpt": "\n".join(step["code"] for step in steps)}
    names = [NAMED_CODE.findall(value or "") for value in review["symbols"].values()]
    used = sum(any(locate(name, code) for name in found) for found in names)
    if steps and used < min(2, sum(map(bool, names))):
        problems.append("the calculation must use at least two of the named symbols")
    return problems


def _claim_problems(claim: dict, sources: dict) -> list[str]:
    reviews = [r for r in claim.get("reviews", []) if r["type"] in {"code", "math"}]
    mapped = [r for r in reviews if r.get("symbols")]
    if claim["kind"] == "equation" and not mapped:
        if any(r["verdict"] in CONCLUSIVE for r in reviews):
            return ["add `symbols` that map the equation to the code"]
    problems = []
    for review in mapped:
        problems += _symbol_problems(review, [sources[key] for key in review["sources"]])
        problems += _calculation_problems(review, sources)
    return problems


def check_equation_code(claims: list[dict], sources: dict) -> None:
    """Refuse equation findings whose linked lines do not show the code they describe."""
    problems = [
        f"- {claim['text'][:60]} ({claim['id']}): {problem}"
        for claim in claims
        for problem in _claim_problems(claim, sources)
    ]
    if problems:
        raise ValueError(
            "These equation findings do not show their code. Link the lines that do the "
            "calculation as well as the definitions.\n" + "\n".join(problems)
        )


def add_calculation_lines(rows: list[dict], sources: dict) -> None:
    """Give each calculation in the report its own lines and link."""
    for review in (review for row in rows for review in row["reviews"]):
        review.update(
            {"calculation": [_step(s, sources[s["source"]]) for s in review["calculation"]]}
            if review.get("calculation")
            else {}
        )


def _step(step: dict, source: dict) -> dict:
    lines = locate(step["code"], source)
    if lines is None:
        raise ValueError(f"Missing calculation in {source['path']}")
    first, last = lines
    offset = source["start"]
    excerpt = "\n".join(source["excerpt"].split("\n")[first - offset : last - offset + 1])
    place = dict(source, start=first, end=last)
    return dict(
        step, path=source["path"], start=first, end=last, excerpt=excerpt, url=source_link(place)
    )
