"""Unit tests for Phase 8 Test Analyzer (src/test_analyzer.py)."""

from __future__ import annotations

import json
from pathlib import Path

from src.test_analyzer import analyze_tests, run_test_analysis


def test_analyze_tests_synthetic(tmp_path: Path) -> None:
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_parser.py").write_text(
        '''import pytest
import click
from click.parser import OptionParser

@pytest.mark.parametrize("val", ["a", "b"])
def test_option_parsing(val):
    p = OptionParser()
    click.echo(val)
    assert p is not None

class TestGroup:
    def test_method(self):
        assert True
''',
        encoding="utf-8",
    )

    ast_file = tmp_path / "repository_analysis.json"
    ast_file.write_text(
        json.dumps(
            {
                "modules": [
                    {"module_name": "click.parser"},
                    {"module_name": "click.untested"},
                ]
            }
        ),
        encoding="utf-8",
    )

    result = analyze_tests(repo_root=tmp_path, analysis_path=ast_file)
    assert result["summary"]["total_test_files"] == 1
    assert result["summary"]["total_test_classes"] == 1
    assert result["summary"]["total_test_functions"] == 2
    assert result["summary"]["total_parametrized_tests"] == 1
    assert "click.untested" in result["modules_with_limited_references"]


def test_real_click_test_analysis(tmp_path: Path) -> None:
    out = tmp_path / "test_analysis.json"
    result = run_test_analysis(
        repo_root=Path("repository/click"),
        analysis_path=Path("data/repository_analysis.json"),
        output_path=out,
    )
    assert out.is_file()
    assert result["summary"]["total_test_files"] > 10
    assert result["summary"]["total_test_functions"] > 100
    assert result["summary"]["total_parametrized_tests"] > 0
