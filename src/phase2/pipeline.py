"""Phase 2 pipeline controller for specs, regression manifests, and validation."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from src.phase2.regression_test_generator import (
    resolve_regression_manifest,
    write_regression_manifest,
)
from src.phase2.spec_generator import generate_all_specs, load_phase2_inputs
from src.phase2.validator import validate_feature_task
from src.phase2.worktree_manager import DEFAULT_BASELINE_COMMIT, assert_clean_baseline


def run_specs_stage(
    repo_root: Path = Path("repository/click"),
    data_dir: Path = Path("data"),
    tasks_root: Path = Path("tasks"),
) -> dict[str, Any]:
    """Generate task_spec.json, PROMPT.md, and regression_manifest.json for all selected tasks."""
    baseline_status = assert_clean_baseline(
        repo_root=repo_root,
        expected_commit=DEFAULT_BASELINE_COMMIT,
        require_no_extra_worktrees=True,
    )

    approved_path = data_dir / "approved_features.json"
    decisions_path = data_dir / "phase2_decisions.json"
    ast_path = data_dir / "repository_analysis.json"
    test_path = data_dir / "test_analysis.json"
    dep_path = data_dir / "dependency_graph.json"

    inputs = load_phase2_inputs(
        approved_path=approved_path,
        decisions_path=decisions_path,
        ast_path=ast_path,
        test_path=test_path,
    )
    dep_data = json.loads(dep_path.read_text(encoding="utf-8"))

    generated = generate_all_specs(
        approved_path=approved_path,
        decisions_path=decisions_path,
        ast_path=ast_path,
        test_path=test_path,
        tasks_root=tasks_root,
    )

    manifests: dict[str, str] = {}
    for feat_id, paths in generated.items():
        spec = json.loads(paths["task_spec"].read_text(encoding="utf-8"))
        decision_entry = inputs["decisions"]["features"][feat_id]
        manifest = resolve_regression_manifest(
            spec=spec,
            decision_entry=decision_entry,
            test_data=inputs["test_data"],
            dep_data=dep_data,
            repo_root=repo_root,
        )
        manifest_path = write_regression_manifest(
            manifest, tasks_root / feat_id / "regression_manifest.json"
        )
        manifests[feat_id] = manifest_path.as_posix()

    return {
        "baseline": baseline_status,
        "generated_specs": {
            k: {sk: sv.as_posix() for sk, sv in v.items()} for k, v in generated.items()
        },
        "regression_manifests": manifests,
    }


def run_validation_stage(
    task_ids: list[str] | None = None,
    repo_root: Path = Path("repository/click"),
    data_dir: Path = Path("data"),
    tasks_root: Path = Path("tasks"),
    worktrees_root: Path = Path(".worktrees"),
    run_full_baseline_check: bool = True,
) -> dict[str, Any]:
    """Validate specified (or all selected) tasks and write tasks/phase2_summary.json."""
    decisions = json.loads((data_dir / "phase2_decisions.json").read_text(encoding="utf-8"))
    selected = task_ids or decisions["implementation_order"]

    reports: dict[str, Any] = {}
    for idx, feat_id in enumerate(selected):
        if feat_id not in decisions["features"]:
            raise KeyError(f"Unknown task_id: {feat_id}")
        reports[feat_id] = validate_feature_task(
            task_id=feat_id,
            decision_entry=decisions["features"][feat_id],
            repo_root=repo_root,
            tasks_root=tasks_root,
            worktrees_root=worktrees_root,
            commit=decisions["baseline"]["commit"],
            run_full_baseline_check=(run_full_baseline_check and idx == 0),
        )

    summary = {
        "schema_version": "1.0",
        "baseline_commit": decisions["baseline"]["commit"],
        "validated_tasks": list(reports.keys()),
        "all_passed": all(r["overall_status"] == "PASSED" for r in reports.values()),
        "reports": reports,
    }
    summary_path = tasks_root / "phase2_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Phase 2 Task Factory Pipeline")
    parser.add_argument("--mode", choices=["specs", "validate"], default="specs")
    parser.add_argument("--repo", type=Path, default=Path("repository/click"))
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--tasks-dir", type=Path, default=Path("tasks"))
    parser.add_argument("--worktrees-dir", type=Path, default=Path(".worktrees"))
    parser.add_argument("--tasks", nargs="*", default=None)
    parser.add_argument("--skip-baseline-suite", action="store_true")
    args = parser.parse_args()

    try:
        if args.mode == "specs":
            res = run_specs_stage(
                repo_root=args.repo,
                data_dir=args.data_dir,
                tasks_root=args.tasks_dir,
            )
            print(
                f"Generated specs & regression manifests for {len(res['generated_specs'])} tasks "
                f"(baseline={res['baseline']['head_commit'][:10]})."
            )
        else:
            res = run_validation_stage(
                task_ids=args.tasks,
                repo_root=args.repo,
                data_dir=args.data_dir,
                tasks_root=args.tasks_dir,
                worktrees_root=args.worktrees_dir,
                run_full_baseline_check=not args.skip_baseline_suite,
            )
            print(
                f"Validated {len(res['validated_tasks'])} tasks; all_passed={res['all_passed']}."
            )
    except Exception as exc:
        print(f"ERROR: Phase 2 pipeline failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
