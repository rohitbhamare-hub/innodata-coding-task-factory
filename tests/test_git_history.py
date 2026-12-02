"""Unit tests for Phase 10 Git History Analyzer (src/git_history.py)."""

from __future__ import annotations

import json
from pathlib import Path

from src.git_history import _file_to_module, run_git_history_analysis


def test_file_to_module() -> None:
    assert _file_to_module("src/click/core.py") == "click.core"
    assert _file_to_module("src/click/__init__.py") == "click"
    assert _file_to_module("tests/test_basic.py") is None


def test_real_click_git_history(tmp_path: Path) -> None:
    out = tmp_path / "git_history.json"
    result = run_git_history_analysis(
        repo_root=Path("repository/click"),
        output_path=out,
        max_commits=50,
    )
    assert out.is_file()
    loaded = json.loads(out.read_text(encoding="utf-8"))
    assert (
        loaded["analyzed_commit"]["hash"]
        == "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
    )
    assert result["summary"]["commits_inspected"] == 50
    assert len(result["frequently_changed_modules"]) > 0
