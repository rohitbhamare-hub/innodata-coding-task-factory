"""Feature-specific pytest test staging and tests.patch generation for Phase 2."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from src.phase2.patch_manager import export_patch
from src.phase2.worktree_manager import DEFAULT_BASELINE_COMMIT, isolated_worktree


def render_feature_test_skeleton(spec: dict[str, Any]) -> str:
    """Render a zero-warning pytest skeleton tagged with [REQ-...] docstrings."""
    lines: list[str] = [
        f'"""Feature tests for {spec["task_id"]}: {spec["title"]}."""',
        "",
        "from __future__ import annotations",
        "",
        "import click",
        "",
    ]
    for req in spec["requirements"]:
        fn_suffix = req["id"].lower().replace("-", "_")
        lines.extend(
            [
                f"def test_{fn_suffix}(runner) -> None:",
                f'    """[{req["id"]}] {req["summary"]}"""',
                f'    raise NotImplementedError("Implement feature test for {req["id"]}")',
                "",
            ]
        )
    return "\n".join(lines)


def stage_feature_tests_in_worktree(
    worktree_path: Path,
    feature_test_file: Path,
    worktree_test_relpath: str,
) -> Path:
    """Copy a task's feature test file into an isolated worktree under tests/."""
    if not feature_test_file.is_file():
        raise FileNotFoundError(f"Feature test file not found: {feature_test_file}")

    dest = (worktree_path / worktree_test_relpath).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(feature_test_file, dest)
    return dest


def export_tests_patch(
    repo_root: Path,
    worktree_path: Path,
    feature_test_file: Path,
    worktree_test_relpath: str,
    output_patch: Path,
    commit: str = DEFAULT_BASELINE_COMMIT,
) -> Path:
    """Create a clean tests.patch containing only the feature-specific test file."""
    with isolated_worktree(
        repo_root=repo_root,
        worktree_path=worktree_path,
        commit=commit,
    ) as wt:
        stage_feature_tests_in_worktree(
            worktree_path=wt,
            feature_test_file=feature_test_file,
            worktree_test_relpath=worktree_test_relpath,
        )
        return export_patch(
            worktree_path=wt,
            output_path=output_patch,
            pathspecs=[worktree_test_relpath],
            include_untracked=True,
        )
