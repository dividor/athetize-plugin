"""A small laboratory repository and a reviewed manuscript."""

from __future__ import annotations

import pytest

from pl_workspace import jload, jsave
from science_helpers import command, git, save


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "experiment"
    root.mkdir()
    git(root, "init", "-q", "-b", "experiment")
    (root / "ratio.py").write_text("def ratio(a,b):\n    return a/b\n")
    (root / "values.bin").write_bytes(bytes(range(256)))
    pin = save(root)
    paper = tmp_path / "study.md"
    paper.write_text("# Analysis\n\nThe function divides a by b.\n")
    review = tmp_path / "map.json"
    command("inventory", paper, "--review", review)
    data = jload(review)
    data["sources"]["ratio"] = dict(
        repo="lab",
        path="ratio.py",
        commit=pin,
        role="implementation",
        title="ratio",
        start=1,
        end=2,
        github="example/lab",
    )
    data["claims"][0]["reviews"] = [
        dict(
            type="code",
            scope="static",
            sources=["ratio"],
            verdict="supported",
            reason="The return expression divides a by b.",
            conditions="b != 0",
            limitations="No run record.",
            date="2026-12-19",
            reviewer="Example",
        )
    ]
    jsave(review, data)
    return root, paper, review
