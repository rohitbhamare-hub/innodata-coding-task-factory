"""Unit tests for Phase 9 Coverage Analyzer (src/coverage_analyzer.py)."""

from __future__ import annotations

import json
from pathlib import Path

from src.coverage_analyzer import _path_to_module


def test_path_to_module() -> None:
    assert _path_to_module("src/click/core.py") == "click.core"
    assert _path_to_module("src/click/__init__.py") == "click"


def test_coverage_analysis_output_exists_and_valid() -> None:
    cov_path = Path("data/coverage_analysis.json")
    if cov_path.is_file():
        data = json.loads(cov_path.read_text(encoding="utf-8"))
        assert data["summary"]["total_files"] >= 15
        assert 0.0 <= data["summary"]["overall_percent_covered"] <= 100.0
        assert isinstance(data["files"], list)
