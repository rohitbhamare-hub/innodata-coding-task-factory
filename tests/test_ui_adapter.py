"""Focused tests for the Streamlit testing dashboard adapter and app."""

from __future__ import annotations

import json
import py_compile
import sys
from pathlib import Path

from main import DEFAULT_BASELINE_COMMIT
from ui.adapter import (
    check_repository_status,
    load_harbor_results,
    run_project_tests,
)


def test_ui_python_syntax() -> None:
    py_compile.compile("ui/adapter.py", doraise=True)
    py_compile.compile("app.py", doraise=True)


def test_repository_path_validation_passes_on_baseline() -> None:
    status = check_repository_status(
        Path("repository/click"),
        expected_commit=DEFAULT_BASELINE_COMMIT,
    )
    assert status["exists"] is True
    assert status["is_git"] is True
    assert status["has_src"] is True
    assert status["has_tests"] is True
    assert status["commit_match"] is True
    assert status["verified"] is True
    assert status["error"] is None


def test_repository_incorrect_baseline_handling() -> None:
    status = check_repository_status(
        Path("repository/click"),
        expected_commit="0000000000000000000000000000000000000000",
    )
    assert status["exists"] is True
    assert status["commit_match"] is False
    assert status["verified"] is False
    assert status["error"] is not None
    assert "mismatch" in status["error"].lower()


def test_repository_missing_handling(tmp_path: Path) -> None:
    missing = tmp_path / "missing-click-repo"
    status = check_repository_status(missing, expected_commit=DEFAULT_BASELINE_COMMIT)
    assert status["exists"] is False
    assert status["verified"] is False
    assert status["error"] is not None


def test_load_harbor_results_distinguishes_verification_and_not_run(tmp_path: Path) -> None:
    # 1. Job with reward + full feature/regression stdout
    job1 = tmp_path / "feat-001-nop" / "2026-12-06__16-00-00"
    trial1 = job1 / "feat-001__abc" / "verifier"
    trial1.mkdir(parents=True)
    (job1 / "result.json").write_text(
        json.dumps(
            {
                "n_total_trials": 1,
                "n_errors": 0,
                "stats": {
                    "evals": {
                        "nop__adhoc": {
                            "n_trials": 1,
                            "n_errors": 0,
                            "metrics": [{"mean": 0.0}],
                            "exception_stats": {},
                        }
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    (trial1 / "test-stdout.txt").write_text(
        "=== FEATURE TESTS ===\n"
        "=== 7 failed in 0.05s ===\n"
        "=== REGRESSION TESTS ===\n"
        "=== 26 passed in 0.09s ===\n"
        "FEATURE_STATUS=1\n"
        "REGRESSION_STATUS=0\n",
        encoding="utf-8",
    )

    # 2. Job with reward only, no verifier log -> Not Run for regression
    job2 = tmp_path / "feat-002-oracle" / "2026-12-06__16-01-00"
    job2.mkdir(parents=True)
    (job2 / "result.json").write_text(
        json.dumps(
            {
                "n_total_trials": 1,
                "n_errors": 0,
                "stats": {
                    "evals": {
                        "oracle__adhoc": {
                            "n_trials": 1,
                            "n_errors": 0,
                            "metrics": [{"mean": 1.0}],
                            "exception_stats": {},
                        }
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    rows = load_harbor_results(tmp_path)
    assert len(rows) == 2

    r1 = next(r for r in rows if r["task_id"] == "FEAT-001")
    assert r1["agent"] == "NOP"
    assert r1["reward"] == 0.0
    assert r1["reward_verified"] is True
    assert r1["feature_verified"] is True
    assert r1["regression_verified"] is True
    assert r1["environment_error"] is False
    assert "7 failed" in r1["feature_result"]
    assert "26 passed" in r1["regression_result"]

    r2 = next(r for r in rows if r["task_id"] == "FEAT-002")
    assert r2["agent"] == "ORACLE"
    assert r2["reward"] == 1.0
    assert r2["reward_verified"] is True
    assert r2["feature_verified"] is False
    assert r2["regression_verified"] is False
    assert r2["regression_result"] == "Not Run"


def test_failed_subprocess_command_is_reported(tmp_path: Path) -> None:
    fake_py = tmp_path / "fake_python.sh"
    fake_py.write_text("#!/bin/sh\necho 'simulated failure' >&2\nexit 2\n", encoding="utf-8")
    fake_py.chmod(0o755)

    res = run_project_tests(python_executable=str(fake_py))
    assert res["passed"] is False
    assert res["returncode"] == 2
    assert "simulated failure" in res["output"]
    assert "-m pytest -q" in res["command"]
    assert sys.executable  # sanity
