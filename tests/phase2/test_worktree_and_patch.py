"""Tests for src/phase2/worktree_manager.py and src/phase2/patch_manager.py."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.phase2.patch_manager import apply_patch, export_patch, inspect_patch
from src.phase2.worktree_manager import (
    DEFAULT_BASELINE_COMMIT,
    assert_clean_baseline,
    isolated_worktree,
)


def test_real_click_baseline_is_clean() -> None:
    status = assert_clean_baseline(
        repo_root=Path("repository/click"),
        expected_commit=DEFAULT_BASELINE_COMMIT,
        require_no_extra_worktrees=True,
    )
    assert status["clean"] is True
    assert status["head_commit"] == DEFAULT_BASELINE_COMMIT
    assert status["worktree_count"] == 1


def test_isolated_worktree_and_patch_roundtrip(tmp_path: Path) -> None:
    repo = Path("repository/click")
    wt_dir = tmp_path / "wt_click"
    patch_file = tmp_path / "sample.patch"

    with isolated_worktree(repo_root=repo, worktree_path=wt_dir) as wt:
        assert wt.is_dir()
        # Add an untracked test file inside the ephemeral worktree only
        new_test = wt / "tests" / "test_ephemeral_probe.py"
        new_test.write_text("def test_probe():\n    assert True\n", encoding="utf-8")

        exported = export_patch(
            worktree_path=wt,
            output_path=patch_file,
            pathspecs=["tests/test_ephemeral_probe.py"],
            include_untracked=True,
        )
        assert exported.is_file()
        info = inspect_patch(exported)
        assert info["added_files"] == ["tests/test_ephemeral_probe.py"]
        assert info["insertions"] == 2

    # Worktree must be removed and baseline untouched
    assert not wt_dir.exists()
    assert_clean_baseline(
        repo_root=repo,
        expected_commit=DEFAULT_BASELINE_COMMIT,
        require_no_extra_worktrees=True,
    )

    # Apply the exported patch onto another fresh worktree
    wt_dir_2 = tmp_path / "wt_click_2"
    with isolated_worktree(repo_root=repo, worktree_path=wt_dir_2) as wt2:
        apply_patch(wt2, patch_file, check_only=True)
        apply_patch(wt2, patch_file, check_only=False)
        assert (wt2 / "tests" / "test_ephemeral_probe.py").is_file()

    assert_clean_baseline(
        repo_root=repo,
        expected_commit=DEFAULT_BASELINE_COMMIT,
        require_no_extra_worktrees=True,
    )


def test_apply_patch_rejects_empty_patch(tmp_path: Path) -> None:
    empty = tmp_path / "empty.patch"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="empty"):
        apply_patch(tmp_path, empty)
