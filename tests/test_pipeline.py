"""Integration tests for Phase 14 Main Pipeline Controller (main.py)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from main import DEFAULT_BASELINE_COMMIT, run_pipeline, verify_baseline


def test_verify_baseline_passes() -> None:
    info = verify_baseline(
        repo_root=Path("repository/click"),
        expected_commit=DEFAULT_BASELINE_COMMIT,
    )
    assert info["commit"] == DEFAULT_BASELINE_COMMIT
    assert info["describe"] == "8.5.1"


def test_run_pipeline_with_cached_coverage(tmp_path: Path) -> None:
    cov_src = Path("data/coverage_analysis.json")
    if cov_src.is_file():
        shutil.copy(cov_src, tmp_path / "coverage_analysis.json")

    result = run_pipeline(
        repo_root=Path("repository/click"),
        data_dir=tmp_path,
        expected_commit=DEFAULT_BASELINE_COMMIT,
        skip_coverage=cov_src.is_file(),
    )
    assert len(result["final_approved_features"]) >= 5

    expected_files = [
        "repository_analysis.json",
        "dependency_graph.json",
        "test_analysis.json",
        "coverage_analysis.json",
        "git_history.json",
        "feature_candidates.json",
        "approved_features.json",
        "duplicate_analysis.json",
    ]
    for fname in expected_files:
        fpath = tmp_path / fname
        assert fpath.is_file(), f"Missing {fname}"
        json.loads(fpath.read_text(encoding="utf-8"))
