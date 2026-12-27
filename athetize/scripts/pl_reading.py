"""Keep the text a PDF review was made from, so a PDF software update cannot change its passages.

PyMuPDF versions can split the same page into different paragraphs. Findings and claims are tied to
passages, so an unchanged PDF is always shown from the text that was saved with its review.
"""

from __future__ import annotations

import importlib.metadata
from pathlib import Path

import pl_ingest
from pl_text import sha256_file
from pl_workspace import jload


def _saved(data: dict, folders: list[Path], sha: str) -> list[dict] | None:
    """Paragraphs saved for this exact file, in the review itself or in a check workspace."""
    kept = data.get("reading", {})
    if kept.get("sha256") == sha:
        return kept["paragraphs"]
    for folder in folders:
        paper = jload(folder / "paper.json", {})
        if paper.get("sha256") == sha:
            return paper["paragraphs"]
    return None


def reading(path: Path, data: dict, folders: list[Path]) -> dict | None:
    """The PDF's paragraphs with its fingerprint, as saved earlier if this exact file was read.

    Other formats read the same way every time, so they have no saved reading.
    """
    if path.suffix.lower() != ".pdf":
        return None
    sha = sha256_file(path)
    paragraphs = _saved(data, folders, sha)
    if paragraphs is None:
        paragraphs = pl_ingest.ingest(path)["paragraphs"]
    return dict(sha256=sha, paragraphs=paragraphs)


def check_reading(data: dict, same_text: bool) -> None:
    """Stop when an unchanged PDF now splits into other passages than the review was made from."""
    if same_text or "reading" not in data or data.get("paper_hash") != data["reading"]["sha256"]:
        return
    raise ValueError(
        "The PDF has not changed, but its text now splits into different passages. This usually "
        f"means PyMuPDF was updated. Version {importlib.metadata.version('pymupdf')} is installed. "
        "Run refresh to carry over the findings whose passages still match, then review the rest."
    )
