"""Unit tests for Phase 6 AST Analyzer (src/ast_analyzer.py)."""

from __future__ import annotations

import json
from pathlib import Path

from src.ast_analyzer import analyze_file, analyze_repository, run_ast_analysis


def test_top_level_vs_methods_vs_nested_functions(tmp_path: Path) -> None:
    sample = tmp_path / "sample_pkg" / "mod.py"
    sample.parent.mkdir(parents=True)
    sample.write_text(
        '''"""Module docstring."""
import os
from pathlib import Path as P

def top_func(a: int, /, b: str = "x", *args: int, flag: bool = True, **kwargs: str) -> bool:
    """Top docstring."""
    def nested_helper() -> None:
        pass
    return flag

class MyClass(object):
    """Class docstring."""
    def method_one(self, x: int) -> int:
        """Method docstring."""
        def inner_in_method() -> int:
            return x
        return inner_in_method()

    async def async_method(self) -> None:
        pass
''',
        encoding="utf-8",
    )

    info = analyze_file(sample, source_root=tmp_path, display_root=tmp_path)
    assert info["parse_status"] == "ok"
    assert info["module_name"] == "sample_pkg.mod"
    assert info["docstring"] == "Module docstring."
    assert len(info["imports"]) == 2
    assert [f["name"] for f in info["functions"]] == ["top_func"]
    assert len(info["classes"]) == 1

    cls = info["classes"][0]
    assert cls["name"] == "MyClass"
    assert cls["docstring"] == "Class docstring."
    assert [m["name"] for m in cls["methods"]] == ["method_one", "async_method"]
    assert cls["methods"][1]["is_async"] is True

    params = info["functions"][0]["parameters"]
    assert [(p["name"], p["kind"], p["default"]) for p in params] == [
        ("a", "positional_only", None),
        ("b", "positional_or_keyword", "'x'"),
        ("args", "var_positional", None),
        ("flag", "keyword_only", "True"),
        ("kwargs", "var_keyword", None),
    ]


def test_syntax_error_and_ignored_dirs(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "good.py").write_text("def ok():\n    return 1\n", encoding="utf-8")
    (src / "broken.py").write_text("def bad(:\n    pass\n", encoding="utf-8")

    ignored = src / "__pycache__"
    ignored.mkdir()
    (ignored / "cached.py").write_text("def skip(): pass\n", encoding="utf-8")

    report = analyze_repository(tmp_path, source_subdir="src")
    assert report["summary"]["total_files"] == 2
    assert report["summary"]["parsed_ok"] == 1
    assert report["summary"]["syntax_errors"] == 1
    statuses = {m["file_path"]: m["parse_status"] for m in report["modules"]}
    assert statuses == {"src/broken.py": "syntax_error", "src/good.py": "ok"}


def test_real_click_repository_analysis(tmp_path: Path) -> None:
    output = tmp_path / "repository_analysis.json"
    result = run_ast_analysis(
        repo_root=Path("repository/click"),
        output_path=output,
        source_subdir="src",
    )
    assert output.is_file()
    loaded = json.loads(output.read_text(encoding="utf-8"))
    assert loaded["summary"]["syntax_errors"] == 0
    assert loaded["summary"]["parsed_ok"] >= 15

    modules_by_name = {m["module_name"]: m for m in result["modules"]}
    assert "click.core" in modules_by_name
    core_classes = {c["name"] for c in modules_by_name["click.core"]["classes"]}
    assert {"Command", "Group", "Option", "Argument", "Context"}.issubset(core_classes)
