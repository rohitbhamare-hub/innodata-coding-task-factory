
"""Tests for src/phase2/spec_generator.py and src/phase2/regression_test_generator.py."""

from __future__ import annotations

import json
from pathlib import Path

from src.phase2.pipeline import run_specs_stage
from src.phase2.worktree_manager import DEFAULT_BASELINE_COMMIT


def test_generated_specs_and_prompts_present_and_consistent(tmp_path: Path) -> None:
    tasks_out = tmp_path / "tasks"
    res = run_specs_stage(
        repo_root=Path("repository/click"),
        data_dir=Path("data"),
        tasks_root=tasks_out,
    )

    assert set(res["generated_specs"].keys()) == {
        "FEAT-001",
        "FEAT-002",
        "FEAT-003",
        "FEAT-004",
        "FEAT-005",
    }

    assert not (tasks_out / "FEAT-006").exists()
    assert not (tasks_out / "FEAT-007").exists()

    for feat_id in (
        "FEAT-001",
        "FEAT-002",
        "FEAT-003",
        "FEAT-004",
        "FEAT-005",
    ):
        spec = json.loads(
            (tasks_out / feat_id / "task_spec.json").read_text(encoding="utf-8")
        )
        manifest = json.loads(
            (tasks_out / feat_id / "regression_manifest.json").read_text(
                encoding="utf-8"
            )
        )
        prompt = (tasks_out / feat_id / "PROMPT.md").read_text(encoding="utf-8")

        assert spec["task_id"] == feat_id
        assert spec["baseline"]["commit"] == DEFAULT_BASELINE_COMMIT
        assert len(spec["requirements"]) >= 3
        assert manifest["upstream_regression_tests"] == spec["scope"]["upstream_regression_tests"]
        assert feat_id in prompt

        for req in spec["requirements"]:
            assert req["id"] in prompt


def test_committed_tasks_directory_matches_spec_stage() -> None:
    for feat_id in (
        "FEAT-001",
        "FEAT-002",
        "FEAT-003",
        "FEAT-004",
        "FEAT-005",
    ):
        task_dir = Path("tasks") / feat_id
        assert (task_dir / "task_spec.json").is_file()
        assert (task_dir / "PROMPT.md").is_file()
        assert (task_dir / "regression_manifest.json").is_file()
