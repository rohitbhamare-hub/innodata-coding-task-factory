"""Detached Git worktree and baseline protection manager for Phase 2."""

from __future__ import annotations

import contextlib
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

DEFAULT_BASELINE_COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"


def _run_git(repo_root: Path, args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    """Execute a git command rooted at repo_root."""
    return subprocess.run(
        ["git", "-C", str(repo_root), *args],
        capture_output=True,
        text=True,
        check=check,
    )


def list_worktrees(repo_root: Path) -> list[dict[str, str]]:
    """Return parsed records from `git worktree list --porcelain`."""
    repo_root = repo_root.resolve()
    proc = _run_git(repo_root, ["worktree", "list", "--porcelain"])
    entries: list[dict[str, str]] = []
    current: dict[str, str] = {}
    for line in proc.stdout.splitlines():
        if not line.strip():
            if current:
                entries.append(current)
                current = {}
            continue
        key, _, val = line.partition(" ")
        current[key] = val.strip()
    if current:
        entries.append(current)
    return entries


def assert_clean_baseline(
    repo_root: Path = Path("repository/click"),
    expected_commit: str = DEFAULT_BASELINE_COMMIT,
    require_no_extra_worktrees: bool = False,
) -> dict[str, Any]:
    """Verify the baseline repository is at the exact commit and completely clean."""
    repo_root = repo_root.resolve()
    if not repo_root.is_dir() or not (repo_root / ".git").exists():
        raise FileNotFoundError(f"Baseline Git repository not found: {repo_root}")

    head = _run_git(repo_root, ["rev-parse", "HEAD"]).stdout.strip()
    if head != expected_commit:
        raise RuntimeError(
            f"Baseline commit mismatch in {repo_root}: expected {expected_commit}, got {head}"
        )

    status = _run_git(repo_root, ["status", "--porcelain"]).stdout.strip()
    if status:
        raise RuntimeError(f"Baseline repository has uncommitted changes:\n{status}")

    diff_head = _run_git(repo_root, ["diff", "HEAD"]).stdout.strip()
    if diff_head:
        raise RuntimeError("Baseline repository has unstaged diff against HEAD.")

    diff_cached = _run_git(repo_root, ["diff", "--cached"]).stdout.strip()
    if diff_cached:
        raise RuntimeError("Baseline repository has staged changes.")

    worktrees = list_worktrees(repo_root)
    if require_no_extra_worktrees and len(worktrees) != 1:
        raise RuntimeError(
            f"Expected only the baseline checkout worktree, found {len(worktrees)}: {worktrees}"
        )

    return {
        "repo_root": str(repo_root),
        "head_commit": head,
        "clean": True,
        "worktree_count": len(worktrees),
        "worktrees": worktrees,
    }


def create_worktree(
    repo_root: Path,
    worktree_path: Path,
    commit: str = DEFAULT_BASELINE_COMMIT,
    force_recreate: bool = True,
) -> Path:
    """Create a detached Git worktree at `commit` without touching `repo_root`."""
    repo_root = repo_root.resolve()
    worktree_path = worktree_path.resolve()

    assert_clean_baseline(repo_root=repo_root, expected_commit=commit)

    if worktree_path.exists():
        if not force_recreate:
            raise FileExistsError(f"Worktree path already exists: {worktree_path}")
        remove_worktree(repo_root=repo_root, worktree_path=worktree_path)

    worktree_path.parent.mkdir(parents=True, exist_ok=True)
    proc = _run_git(
        repo_root,
        ["worktree", "add", "--detach", str(worktree_path), commit],
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Failed to create detached worktree at {worktree_path}: {proc.stderr.strip()}"
        )

    wt_head = _run_git(worktree_path, ["rev-parse", "HEAD"]).stdout.strip()
    if wt_head != commit:
        raise RuntimeError(
            f"Worktree HEAD mismatch: expected {commit}, got {wt_head}"
        )

    return worktree_path


def remove_worktree(repo_root: Path, worktree_path: Path) -> None:
    """Remove a detached Git worktree and prune stale worktree metadata."""
    repo_root = repo_root.resolve()
    worktree_path = worktree_path.resolve()

    _run_git(
        repo_root,
        ["worktree", "remove", "--force", str(worktree_path)],
        check=False,
    )
    _run_git(repo_root, ["worktree", "prune"], check=False)

    if worktree_path.exists():
        shutil.rmtree(worktree_path, ignore_errors=True)


@contextlib.contextmanager
def isolated_worktree(
    repo_root: Path,
    worktree_path: Path,
    commit: str = DEFAULT_BASELINE_COMMIT,
) -> Iterator[Path]:
    """Context manager creating a clean detached worktree and removing it on exit."""
    created = create_worktree(
        repo_root=repo_root,
        worktree_path=worktree_path,
        commit=commit,
        force_recreate=True,
    )
    try:
        yield created
    finally:
        remove_worktree(repo_root=repo_root, worktree_path=created)
