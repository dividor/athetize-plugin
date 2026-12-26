"""Offline CLI and local Git helpers for scientific review tests."""

from __future__ import annotations

import subprocess

import pl_cli


def command(*args):
    parsed = pl_cli.build_parser("tests").parse_args([str(a) for a in args])
    parsed.fn(parsed)


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, text=True).strip()


def save(root):
    git(root, "add", ".")
    git(
        root,
        "-c",
        "user.name=Reviewer",
        "-c",
        "user.email=review@example.org",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "-qm",
        "test: record a lab revision",
    )
    return git(root, "rev-parse", "HEAD")
