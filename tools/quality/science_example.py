"""Prepare the controlled positive case for exercising the public action."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def example(folder: Path) -> None:
    paper = folder / "paper.md"
    review = folder / "review.json"
    helper = [sys.executable, "athetize/scripts/pl.py"]
    args = [str(paper), "--review", str(review)]
    folder.mkdir(parents=True, exist_ok=True)
    if paper.exists() or review.exists():
        raise FileExistsError("Choose an empty directory for the example")
    paper.write_text("# Filter\n\nThe filter gain is 2.5.\n", encoding="utf-8")
    subprocess.run([*helper, "inventory", *args], check=True)
    data = json.loads(review.read_text("utf-8"))
    pin = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    path = "examples/acoustics/filter.mjs"
    lines = subprocess.check_output(["git", "show", f"{pin}:{path}"], text=True).splitlines()
    if lines[2].strip() != "const gain = 2.5;":
        raise ValueError("Review the example's gain before recording it")
    data["sources"]["gain"] = dict(
        repo="lab",
        path=path,
        title="processSamples",
        commit=pin,
        role="implementation",
        start=2,
        end=8,
    )
    data["claims"][0]["reviews"] = [
        dict(
            type="code",
            scope="static",
            verdict="supported",
            sources=["gain"],
            reason="The function sets gain to 2.5 and uses it on both branches.",
            conditions="Both smoothing settings.",
            limitations="No observation of a specific run.",
            reviewer="Example author",
            date="2026-12-19",
        )
    ]
    review.write_text(json.dumps(data), encoding="utf-8")
    subprocess.run([*helper, "record", *args, "--repo", "lab=."], check=True)


if __name__ == "__main__":
    example(Path(sys.argv[1]))
