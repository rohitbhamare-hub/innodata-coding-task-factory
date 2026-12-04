"""Git patch export, application, and inspection utilities for Phase 2."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any


def _run_git(worktree_path: Path, args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    """Execute a git command inside `worktree_path`."""
    return subprocess.run(
        ["git", "-C", str(worktree_path), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=check,
    )


def export_patch(
    worktree_path: Path,
    output_path: Path,
    pathspecs: list[str] | None = None,
    include_untracked: bool = False,
) -> Path:
    """Export a unified diff against HEAD from an isolated worktree to `output_path`."""
    worktree_path = worktree_path.resolve()
    if not worktree_path.is_dir():
        raise FileNotFoundError(f"Worktree directory not found: {worktree_path}")

    if include_untracked:
        untracked_args = ["ls-files", "--others", "--exclude-standard"]
        if pathspecs:
            untracked_args.extend(["--", *pathspecs])
        untracked_proc = _run_git(worktree_path, untracked_args)
        untracked_files = [
            line.strip() for line in untracked_proc.stdout.splitlines() if line.strip()
        ]
        if untracked_files:
            _run_git(worktree_path, ["add", "-N", "--", *untracked_files])

    diff_args = ["diff", "--no-color", "HEAD"]
    if pathspecs:
        diff_args.extend(["--", *pathspecs])

    proc = _run_git(worktree_path, diff_args)
    patch_text = proc.stdout
    if not patch_text.strip():
        raise RuntimeError(
            f"No changes found in {worktree_path} for pathspecs={pathspecs!r}."
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(patch_text, encoding="utf-8", newline="\n")
    return output_path


def apply_patch(
    worktree_path: Path,
    patch_path: Path,
    check_only: bool = False,
) -> None:
    """Check or apply a unified diff patch file inside `worktree_path`."""
    worktree_path = worktree_path.resolve()
    patch_path = patch_path.resolve()
    if not patch_path.is_file():
        raise FileNotFoundError(f"Patch file not found: {patch_path}")
    if not patch_path.read_text(encoding="utf-8").strip():
        raise ValueError(f"Patch file is empty: {patch_path}")

    check_proc = _run_git(worktree_path, ["apply", "--check", str(patch_path)], check=False)
    if check_proc.returncode != 0:
        raise RuntimeError(
            f"Patch check failed for {patch_path} in {worktree_path}:\n{check_proc.stderr}"
        )

    if check_only:
        return

    apply_proc = _run_git(worktree_path, ["apply", str(patch_path)], check=False)
    if apply_proc.returncode != 0:
        raise RuntimeError(
            f"Patch apply failed for {patch_path} in {worktree_path}:\n{apply_proc.stderr}"
        )


def inspect_patch(patch_path: Path) -> dict[str, Any]:
    """Inspect a unified diff file and summarize changed files and line counts."""
    if not patch_path.is_file():
        raise FileNotFoundError(f"Patch file not found: {patch_path}")

    text = patch_path.read_text(encoding="utf-8")
    changed_files: list[str] = []
    added_files: list[str] = []
    hunks = 0
    insertions = 0
    deletions = 0
    current_is_new = False

    for line in text.splitlines():
        if line.startswith("diff --git "):
            current_is_new = False
        elif line.startswith("--- /dev/null"):
            current_is_new = True
        elif line.startswith("+++ b/"):
            rel_file = line[len("+++ b/") :]
            if rel_file not in changed_files:
                changed_files.append(rel_file)
            if current_is_new and rel_file not in added_files:
                added_files.append(rel_file)
        elif line.startswith("@@ "):
            hunks += 1
        elif line.startswith("+") and not line.startswith("+++ "):
            insertions += 1
        elif line.startswith("-") and not line.startswith("--- "):
            deletions += 1

    return {
        "patch_path": patch_path.as_posix(),
        "changed_files": changed_files,
        "added_files": added_files,
        "hunks": hunks,
        "insertions": insertions,
        "deletions": deletions,
        "byte_size": len(text.encode("utf-8")),
    }
