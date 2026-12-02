"""Unit tests for Phase 7 Dependency Graph (src/dependency_graph.py)."""

from __future__ import annotations

import json
from pathlib import Path

from src.dependency_graph import build_dependency_graph, run_dependency_graph


def test_build_dependency_graph_internal_and_external() -> None:
    sample_analysis = {
        "modules": [
            {
                "module_name": "pkg",
                "file_path": "src/pkg/__init__.py",
                "imports": [
                    {
                        "type": "from",
                        "module": "core",
                        "level": 1,
                        "names": [{"name": "Command", "asname": None}],
                        "lineno": 1,
                    },
                    {
                        "type": "import",
                        "module": None,
                        "level": 0,
                        "names": [{"name": "os", "asname": None}],
                        "lineno": 2,
                    },
                ],
            },
            {
                "module_name": "pkg.core",
                "file_path": "src/pkg/core.py",
                "imports": [
                    {
                        "type": "from",
                        "module": "utils",
                        "level": 1,
                        "names": [{"name": "helper", "asname": None}],
                        "lineno": 1,
                    }
                ],
            },
            {
                "module_name": "pkg.utils",
                "file_path": "src/pkg/utils.py",
                "imports": [],
            },
        ]
    }
    graph = build_dependency_graph(sample_analysis)
    assert graph["graph_type"] == "module_import_directed_graph"
    assert graph["summary"]["internal_module_count"] == 3
    assert graph["summary"]["internal_edge_count"] == 2
    assert graph["summary"]["external_dependency_count"] == 1
    assert graph["external_dependencies"][0]["module"] == "os"
    assert graph["external_dependencies"][0]["category"] == "stdlib"


def test_real_click_dependency_graph(tmp_path: Path) -> None:
    out = tmp_path / "dependency_graph.json"
    result = run_dependency_graph(
        analysis_path=Path("data/repository_analysis.json"),
        output_path=out,
    )
    assert out.is_file()
    loaded = json.loads(out.read_text(encoding="utf-8"))
    assert loaded["summary"]["internal_module_count"] == 17
    assert loaded["summary"]["internal_edge_count"] > 0
    most_imported = [h["module"] for h in result["hubs"]["most_imported_modules"]]
    assert len(most_imported) > 0
