#!/usr/bin/env python3
"""Verify git branch discipline and mandatory CHANGELOG.md update before push."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def run_git(args: list[str], cwd: Path) -> str:
    res = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if res.returncode != 0:
        return ""
    return res.stdout.strip()


def find_root() -> Path:
    cur = Path.cwd().resolve()
    for p in [cur, *cur.parents]:
        if (p / ".git").exists():
            return p
    return cur


def main() -> int:
    root = find_root()
    if not (root / ".git").exists():
        print("[FAIL] Not a git repository.")
        return 1

    branch = run_git(["branch", "--show-current"], root)
    errors: list[str] = []
    warnings: list[str] = []

    if branch in {"main", "master"}:
        warnings.append(
            f"Current branch is '{branch}'. Remember: every new feature must be developed in a separate branch (feat/..., fix/...)."
        )

    changelog = root / "CHANGELOG.md"
    if not changelog.exists():
        errors.append("CHANGELOG.md is missing.")
    else:
        status = run_git(["status", "--porcelain", "CHANGELOG.md"], root)
        diff_vs_main = run_git(["diff", "--name-only", "main...HEAD", "--", "CHANGELOG.md"], root)
        if not status and not diff_vs_main and branch not in {"main", "master"}:
            errors.append(
                "CHANGELOG.md has not been updated in this branch! Update CHANGELOG.md before pushing."
            )

    graph_md = root / ".agents" / "cache" / "PROJECT_GRAPH.md"
    if not graph_md.exists():
        warnings.append("PROJECT_GRAPH.md not found. Run build_graph.py --summary.")

    for w in warnings:
        print(f"[WARN] {w}")
    for e in errors:
        print(f"[FAIL] {e}")

    if errors:
        return 1

    print(f"[OK] Release check passed on branch '{branch}'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
