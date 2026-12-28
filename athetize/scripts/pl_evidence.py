"""Read pinned evidence from user-selected Git repositories without checking anything out."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

from pl_manuscript import digest

REVISION = r"(?:[0-9a-f]{40}|[0-9a-f]{64})"


def check_commits(sources: dict) -> None:
    """Each repository in a new review describes a single snapshot."""
    selected: dict[str, str] = {}
    for source in sources.values():
        name, commit = source["repo"], source["commit"]
        if selected.setdefault(name, commit) != commit:
            raise ValueError(
                f"Use one commit for {name}. Recheck the cited lines at the selected commit. "
                "Describe earlier runs separately."
            )


def check_path(name: str) -> None:
    if not isinstance(name, str) or any(
        part in ("", ".", "..", ".git") for part in name.split("/")
    ):
        raise ValueError(f"Use a relative repository path: {name}")
    if "\\" in name or ":" in name or not name.isprintable():
        raise ValueError(f"Invalid repository path: {name}")


@dataclass
class Repository:
    root: Path
    files: dict[tuple[str, str], bytes | None] = field(default_factory=dict)

    def git(self, *args: str) -> bytes:
        return subprocess.check_output(
            ["git", "--no-replace-objects", "--literal-pathspecs", *args],
            cwd=self.root,
            env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
        )

    def revision(self, ref: str) -> str:
        return (
            self.git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}")
            .decode()
            .strip()
        )

    def content(self, revision: str, path: str) -> bytes | None:
        check_path(path)
        key = (revision, path)
        if key not in self.files:
            self.files[key] = self._read(revision, path)
        return self.files[key]

    def _read(self, revision: str, path: str) -> bytes | None:
        if revision == "WORKTREE":
            file = self.root / path
            if not file.resolve().is_relative_to(self.root.resolve()) or file.is_symlink():
                raise ValueError(f"Unsafe working file: {path}")
            return file.read_bytes() if file.is_file() else None
        if not re.fullmatch(REVISION, revision):
            raise ValueError("Evidence needs a full Git commit ID")
        record = self.git("ls-tree", "-z", revision, "--", path)
        if not record:
            return None
        if not record.startswith((b"100644 blob ", b"100755 blob ")):
            raise ValueError(f"Expected a regular file: {path}")
        return self.git("cat-file", "blob", record.split(b"\t")[0].split()[2].decode())


def _range(entry: dict, source: bytes) -> str:
    lines = source.decode().splitlines()
    lo, hi = entry["start"], entry["end"]
    if type(lo) is not int or type(hi) is not int or not 1 <= lo <= hi <= len(lines):
        raise ValueError(f"Invalid range in {entry['path']}")
    text = "\n".join(lines[lo - 1 : hi])
    if not text.strip():
        raise ValueError("Empty source excerpt")
    return text


def _position(text: str, current: bytes, start: int) -> tuple[str, int | None]:
    lines = current.decode().splitlines()
    block = text.split("\n")
    hits = [
        i + 1
        for i, line in enumerate(lines)
        if line == block[0] and lines[i : i + len(block)] == block
    ]
    if not hits:
        return "changed", None
    if len(hits) > 1:
        return "ambiguous", None
    return ("unchanged" if hits[0] == start else "moved"), hits[0]


def source_link(entry: dict) -> str:
    project = entry.get("github", "")
    if not project:
        return ""
    if not re.fullmatch(r"[\w-]+/[\w.-]+", project) or project.split("/")[1] in {".", ".."}:
        raise ValueError("Expected a GitHub owner/repository")
    href = f"https://github.com/{project}/blob/{entry['commit']}/{quote(entry['path'])}"
    if "start" in entry:
        href += f"#L{entry['start']}"
        if entry["start"] != entry["end"]:
            href += f"-L{entry['end']}"
    return href


def inspect_source(repo: Repository, entry: dict, target: str, record: bool = False) -> dict:
    path = entry["path"]
    if not re.fullmatch(REVISION, entry["commit"]):
        raise ValueError("Evidence needs a full Git commit ID")
    original = repo.content(entry["commit"], path)
    if original is None:
        raise ValueError(f"Missing reviewed source: {path}")
    whole = entry["role"] in {"dataset", "dependency"}
    excerpt = "" if whole else _range(entry, original)
    fingerprint = hashlib.sha256(original).hexdigest() if whole else digest(excerpt)
    if record:
        entry.setdefault("sha256", fingerprint)
    if entry.get("sha256") != fingerprint:
        raise ValueError(f"Fingerprint mismatch in {path}")
    current = repo.content(target, path)
    position = entry.get("start")
    if current is None:
        state, position = "missing", None
    elif original == current:
        state = "unchanged"
    elif whole:
        state = "changed"
    else:
        state, position = _position(excerpt, current, entry["start"])
    return dict(
        **entry,
        excerpt=excerpt,
        url=source_link(entry),
        state=state,
        target=target,
        position=position,
    )
