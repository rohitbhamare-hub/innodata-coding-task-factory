"""Fail-to-Pass / Pass-to-Pass reference solution validator for Phase 2."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from src.phase2.patch_manager import apply_patch, inspect_patch
from src.phase2.requirement_mapper import build_requirement_test_map, write_requirement_test_map
from src.phase2.worktree_manager import DEFAULT_BASELINE_COMMIT, assert_clean_baseline, isolated_worktree

SUMMARY_COUNT_RE = re.compile(r"(\d+)\s+(passed|failed|skipped|deselected|xfailed|xpassed|errors?)")


def parse_pytest_summary(output: str) -> dict[str, int]:
    """Extract numeric pytest outcome counts from pytest stdout."""
    counts: dict[str, int] = {}
    for line in reversed(output.splitlines()):
        matches = SUMMARY_COUNT_RE.findall(line)
        if matches and ("passed" in line or "failed" in line or "error" in line):
            for num_str, label in matches:
                key = "errors" if label.startswith("error") else label
                counts[key] = int(num_str)
            break
    return counts


def run_pytest_in_worktree(
    worktree_path: Path,
    test_targets: list[str] | None = None,
    python_executable: Path | None = None,
) -> dict[str, Any]:
    """Execute pytest inside `worktree_path` with PYTHONPATH=src and external cache_dir."""
    worktree_path = worktree_path.resolve()
    py_exe = str(python_executable) if python_executable else sys.executable
    src_dir = worktree_path / "src"

    env = os.environ.copy()
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{src_dir}{os.pathsep}{existing_pp}" if existing_pp else str(src_dir)
    )

    with tempfile.TemporaryDirectory() as tmp_dir:
        cache_dir = Path(tmp_dir) / ".pytest_cache"
        cmd = [
            py_exe,
            "-m",
            "pytest",
            "-q",
            "-o",
            f"cache_dir={cache_dir}",
        ]
        if test_targets:
            cmd.extend(test_targets)

        proc = subprocess.run(
            cmd,
            cwd=str(worktree_path),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    combined = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
    return {
        "exit_code": proc.returncode,
        "passed": proc.returncode == 0,
        "targets": test_targets or ["<full-suite>"],
        "counts": parse_pytest_summary(combined),
        "output_tail": "\n".join(combined.splitlines()[-25:]),
    }


def validate_feature_task(
    task_id: str,
    decision_entry: dict[str, Any],
    repo_root: Path = Path("repository/click"),
    tasks_root: Path = Path("tasks"),
    worktrees_root: Path = Path(".worktrees"),
    commit: str = DEFAULT_BASELINE_COMMIT,
    run_full_baseline_check: bool = True,
    python_executable: Path | None = None,
) -> dict[str, Any]:
    """Validate a feature task via Clean Baseline -> Red (tests only) -> Green (patch + tests)."""
    repo_root = repo_root.resolve()
    task_dir = (tasks_root / task_id).resolve()
    spec_path = task_dir / "task_spec.json"
    ref_patch = task_dir / "reference_solution.patch"
    tests_patch = task_dir / "tests.patch"
    reg_manifest_path = task_dir / "regression_manifest.json"
    feature_test_file = Path(decision_entry["feature_test_file"]).resolve()
    worktree_test_rel = decision_entry["worktree_test_relpath"]
    upstream_targets = list(decision_entry["upstream_regression_tests"])

    for req_file in (spec_path, ref_patch, tests_patch, feature_test_file):
        if not req_file.is_file():
            raise FileNotFoundError(f"Required validation artifact missing: {req_file}")

    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    reg_manifest = (
        json.loads(reg_manifest_path.read_text(encoding="utf-8"))
        if reg_manifest_path.is_file()
        else None
    )

    assert_clean_baseline(repo_root=repo_root, expected_commit=commit)

    # 1. Verify requirement-to-test mapping
    req_map = build_requirement_test_map(
        spec=spec,
        decision_entry=decision_entry,
        feature_test_file=feature_test_file,
        regression_manifest=reg_manifest,
    )
    if req_map["coverage_summary"]["uncovered_requirements"]:
        raise RuntimeError(
            f"{task_id}: Uncovered requirements: {req_map['coverage_summary']['uncovered_requirements']}"
        )
    req_map_path = write_requirement_test_map(req_map, task_dir / "requirement_test_map.json")

    ref_info = inspect_patch(ref_patch)
    tests_info = inspect_patch(tests_patch)

    # 2. Optional clean baseline check
    baseline_res: dict[str, Any] | None = None
    if run_full_baseline_check:
        with isolated_worktree(repo_root, worktrees_root / f"{task_id}_baseline", commit) as wt:
            baseline_res = run_pytest_in_worktree(wt, python_executable=python_executable)
            if not baseline_res["passed"]:
                raise RuntimeError(f"{task_id}: Clean baseline suite failed!")

    # 3. Red phase: tests.patch only on clean baseline -> feature tests MUST fail, regression MUST pass
    with isolated_worktree(repo_root, worktrees_root / f"{task_id}_red", commit) as wt:
        apply_patch(wt, tests_patch)
        red_feature = run_pytest_in_worktree(
            wt, test_targets=[worktree_test_rel], python_executable=python_executable
        )
        if red_feature["passed"]:
            raise RuntimeError(
                f"{task_id}: Feature tests unexpectedly passed on unmodified baseline!"
            )
        red_regression = run_pytest_in_worktree(
            wt, test_targets=upstream_targets, python_executable=python_executable
        )
        if not red_regression["passed"]:
            raise RuntimeError(
                f"{task_id}: Upstream regression tests failed on baseline with tests.patch!"
            )

    # 4. Green phase: reference_solution.patch + tests.patch -> feature, regression, and full suite MUST pass
    with isolated_worktree(repo_root, worktrees_root / f"{task_id}_green", commit) as wt:
        apply_patch(wt, ref_patch)
        apply_patch(wt, tests_patch)
        green_feature = run_pytest_in_worktree(
            wt, test_targets=[worktree_test_rel], python_executable=python_executable
        )
        if not green_feature["passed"]:
            raise RuntimeError(
                f"{task_id}: Feature tests failed with reference solution:\n{green_feature['output_tail']}"
            )
        green_regression = run_pytest_in_worktree(
            wt, test_targets=upstream_targets, python_executable=python_executable
        )
        if not green_regression["passed"]:
            raise RuntimeError(
                f"{task_id}: Upstream regression tests failed with reference solution:\n{green_regression['output_tail']}"
            )
        green_full = run_pytest_in_worktree(wt, python_executable=python_executable)
        if not green_full["passed"]:
            raise RuntimeError(
                f"{task_id}: Full Click suite failed with reference solution:\n{green_full['output_tail']}"
            )

    baseline_final = assert_clean_baseline(
        repo_root=repo_root, expected_commit=commit, require_no_extra_worktrees=True
    )

    report = {
        "schema_version": "1.0",
        "task_id": task_id,
        "baseline_commit": commit,
        "baseline_clean_verified": baseline_final["clean"],
        "reference_patch": ref_info,
        "tests_patch": tests_info,
        "requirement_map_file": req_map_path.as_posix(),
        "requirement_coverage": req_map["coverage_summary"],
        "checks": {
            "baseline_suite": baseline_res,
            "red_feature_tests_failed": not red_feature["passed"],
            "red_feature_counts": red_feature["counts"],
            "red_upstream_regression_passed": red_regression["passed"],
            "green_feature_tests_passed": green_feature["passed"],
            "green_feature_counts": green_feature["counts"],
            "green_upstream_regression_passed": green_regression["passed"],
            "green_full_suite_passed": green_full["passed"],
            "green_full_counts": green_full["counts"],
        },
        "overall_status": "PASSED",
    }
    report_path = task_dir / "validation_report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report
