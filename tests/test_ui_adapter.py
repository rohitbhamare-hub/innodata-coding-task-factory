"""Focused tests for the Streamlit testing dashboard adapter and app."""

from __future__ import annotations

import json
import py_compile
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from main import DEFAULT_BASELINE_COMMIT
from ui.adapter import (
    check_docker_status,
    check_harbor_installation,
    check_repository_status,
    ensure_click_repository,
    install_harbor,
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


# ---------------------------------------------------------------------------
# Repository Setup Tests (Temporary Git Repositories)
# ---------------------------------------------------------------------------


def _create_temp_upstream_repo(tmp_path: Path) -> tuple[Path, str, str]:
    """Create a minimal upstream Git repo with two commits and src/ + tests/."""
    upstream = tmp_path / "upstream_click"
    upstream.mkdir()
    subprocess.run(["git", "init", str(upstream)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(upstream), "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", str(upstream), "config", "user.name", "Test User"], check=True)

    (upstream / "src").mkdir()
    (upstream / "tests").mkdir()
    (upstream / "src" / "__init__.py").write_text("# v1\n", encoding="utf-8")
    (upstream / "tests" / "test_basic.py").write_text("def test_ok(): pass\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(upstream), "add", "."], check=True)
    subprocess.run(["git", "-C", str(upstream), "commit", "-m", "commit 1"], check=True, capture_output=True)
    c1 = subprocess.check_output(["git", "-C", str(upstream), "rev-parse", "HEAD"], text=True).strip()

    (upstream / "src" / "__init__.py").write_text("# v2\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(upstream), "add", "."], check=True)
    subprocess.run(["git", "-C", str(upstream), "commit", "-m", "commit 2"], check=True, capture_output=True)
    c2 = subprocess.check_output(["git", "-C", str(upstream), "rev-parse", "HEAD"], text=True).strip()
    return upstream, c1, c2


def test_ensure_click_repository_clones_missing_and_reuses(tmp_path: Path) -> None:
    upstream, c1, _c2 = _create_temp_upstream_repo(tmp_path)
    dest = tmp_path / "workspace" / "click"

    # Missing -> cloned and checked out to c1
    res_clone = ensure_click_repository(
        repo_root=dest,
        expected_commit=c1,
        repo_url=str(upstream),
    )
    assert res_clone["ok"] is True
    assert res_clone["status"] == "cloned"
    assert res_clone["actual_commit"] == c1

    # Existing valid clone -> reused
    res_reuse = ensure_click_repository(
        repo_root=dest,
        expected_commit=c1,
        repo_url=str(upstream),
    )
    assert res_reuse["ok"] is True
    assert res_reuse["status"] == "reused"
    assert res_reuse["actual_commit"] == c1


def test_ensure_click_repository_non_git_not_deleted(tmp_path: Path) -> None:
    non_git = tmp_path / "non_git_dir"
    non_git.mkdir()
    marker = non_git / "keep_me.txt"
    marker.write_text("important", encoding="utf-8")

    res = ensure_click_repository(repo_root=non_git, expected_commit=DEFAULT_BASELINE_COMMIT)
    assert res["ok"] is False
    assert res["status"] == "not_git"
    assert marker.read_text(encoding="utf-8") == "important"


def test_ensure_click_repository_wrong_remote_detected(tmp_path: Path) -> None:
    upstream, c1, _c2 = _create_temp_upstream_repo(tmp_path)
    dest = tmp_path / "wrong_remote_repo"
    subprocess.run(["git", "clone", str(upstream), str(dest)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(dest), "checkout", c1], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(dest), "remote", "set-url", "origin", "https://github.com/other/repo.git"],
        check=True,
    )

    res = ensure_click_repository(
        repo_root=dest,
        expected_commit=c1,
        repo_url="https://github.com/pallets/click.git",
    )
    assert res["ok"] is False
    assert res["status"] == "wrong_remote"


def test_ensure_click_repository_incorrect_commit_clean_and_dirty(tmp_path: Path) -> None:
    upstream, c1, c2 = _create_temp_upstream_repo(tmp_path)
    dest = tmp_path / "mismatch_repo"
    subprocess.run(["git", "clone", str(upstream), str(dest)], check=True, capture_output=True)
    # HEAD is at c2, expected is c1
    dirty_file = dest / "src" / "__init__.py"
    dirty_file.write_text("# dirty local change\n", encoding="utf-8")

    # Dirty mismatch -> never modified
    res_dirty = ensure_click_repository(
        repo_root=dest,
        expected_commit=c1,
        repo_url=str(upstream),
        checkout_if_clean=True,
    )
    assert res_dirty["ok"] is False
    assert res_dirty["status"] == "dirty_mismatch"
    assert res_dirty["can_checkout"] is False
    assert res_dirty["changed_files"]
    assert dirty_file.read_text(encoding="utf-8") == "# dirty local change\n"

    # Clean mismatch -> detected, then checked out when requested
    subprocess.run(["git", "-C", str(dest), "checkout", "--", "src/__init__.py"], check=True)
    res_mismatch = ensure_click_repository(
        repo_root=dest,
        expected_commit=c1,
        repo_url=str(upstream),
        checkout_if_clean=False,
    )
    assert res_mismatch["ok"] is False
    assert res_mismatch["status"] == "commit_mismatch"
    assert res_mismatch["can_checkout"] is True

    res_fixed = ensure_click_repository(
        repo_root=dest,
        expected_commit=c1,
        repo_url=str(upstream),
        checkout_if_clean=True,
    )
    assert res_fixed["ok"] is True
    assert res_fixed["status"] == "checked_out"
    assert res_fixed["actual_commit"] == c1


# ---------------------------------------------------------------------------
# Harbor Setup & Docker Tests
# ---------------------------------------------------------------------------


def _make_fake_env(tmp_path: Path, version: str | None, create_cli: bool = True) -> Path:
    """Create a fake Python + harbor CLI directory to test interpreter-scoped checks."""
    env_bin = tmp_path / "fake_venv" / "bin"
    env_bin.mkdir(parents=True)
    fake_py = env_bin / "python"
    if version is None:
        fake_py.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    else:
        fake_py.write_text(f"#!/bin/sh\necho '{version}'\n", encoding="utf-8")
    fake_py.chmod(0o755)

    if create_cli:
        fake_harbor = env_bin / "harbor"
        fake_harbor.write_text(f"#!/bin/sh\necho '{version or ''}'\n", encoding="utf-8")
        fake_harbor.chmod(0o755)
    return fake_py


def test_harbor_detection_ready_missing_and_incompatible(tmp_path: Path) -> None:
    py_ready = _make_fake_env(tmp_path / "ready", version="0.25.0", create_cli=True)
    res_ready = check_harbor_installation(python_executable=str(py_ready))
    assert res_ready["status"] == "ready"
    assert res_ready["compatible"] is True
    assert res_ready["version"] == "0.25.0"

    py_missing = _make_fake_env(tmp_path / "missing", version=None, create_cli=False)
    res_missing = check_harbor_installation(python_executable=str(py_missing))
    assert res_missing["status"] == "missing"
    assert res_missing["compatible"] is False

    py_wrong = _make_fake_env(tmp_path / "wrong", version="0.24.1", create_cli=True)
    res_wrong = check_harbor_installation(python_executable=str(py_wrong))
    assert res_wrong["status"] == "incompatible"
    assert res_wrong["compatible"] is False
    assert res_wrong["version"] == "0.24.1"


def test_install_harbor_uses_active_interpreter_and_verifies(tmp_path: Path) -> None:
    fake_py = _make_fake_env(tmp_path / "inst", version="0.25.0", create_cli=True)
    with patch("ui.adapter.subprocess.run") as mock_run:
        mock_run.side_effect = [
            subprocess.CompletedProcess(args=[], returncode=0, stdout="Successfully installed harbor-0.25.0\n", stderr=""),
            subprocess.CompletedProcess(args=[], returncode=0, stdout="0.25.0\n", stderr=""),
        ]
        res = install_harbor(python_executable=str(fake_py))

    assert res["success"] is True
    assert res["verification"]["compatible"] is True
    assert str(fake_py) in res["command"]
    assert "-m pip install harbor==0.25.*" in res["command"]


def test_docker_status_reporting() -> None:
    with patch("ui.adapter.shutil.which", return_value=None):
        res_unavail = check_docker_status()
    assert res_unavail["available"] is False
    assert res_unavail["status"] == "unavailable"

    with patch("ui.adapter.shutil.which", return_value="/usr/local/bin/docker"), patch(
        "ui.adapter.subprocess.run",
        return_value=subprocess.CompletedProcess(args=[], returncode=1, stdout="", stderr="Cannot connect to the Docker daemon"),
    ):
        res_stopped = check_docker_status()
    assert res_stopped["available"] is False
    assert res_stopped["status"] == "daemon_not_running"

    with patch("ui.adapter.shutil.which", return_value="/usr/local/bin/docker"), patch(
        "ui.adapter.subprocess.run",
        return_value=subprocess.CompletedProcess(args=[], returncode=0, stdout="Server Version: 27.0\n", stderr=""),
    ):
        res_ok = check_docker_status()
    assert res_ok["available"] is True
    assert res_ok["status"] == "available"


def test_streamlit_app_structure_and_render() -> None:
    app_src = Path("app.py").read_text(encoding="utf-8")
    assert '["Setup", "Pipeline", "Harbor Validation", "Results"]' in app_src
    assert "SET UP / VERIFY CLICK REPOSITORY" in app_src
    assert "CHECK / INSTALL HARBOR" in app_src
    assert "Run Validation" in app_src
    assert "shell=True" not in app_src

    import pytest
    st_testing = pytest.importorskip("streamlit.testing.v1")
    at = st_testing.AppTest.from_file("app.py", default_timeout=15)
    at.run()
    assert not at.exception
    tab_labels = [t.label for t in at.tabs]
    assert tab_labels == ["Setup", "Pipeline", "Harbor Validation", "Results"]

