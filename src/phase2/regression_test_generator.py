"""Upstream regression test manifest builder for Phase 2."""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any


def _collect_test_functions_from_file(test_file: Path) -> set[str]:
    """AST-parse a Click test file and return all top-level and Test* method names."""
    tree = ast.parse(test_file.read_text(encoding="utf-8"), filename=test_file.as_posix())
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith(
            "test_"
        ):
            names.add(node.name)
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            for item in node.body:
                if isinstance(
                    item, (ast.FunctionDef, ast.AsyncFunctionDef)
                ) and item.name.startswith("test_"):
                    names.add(f"{node.name}.{item.name}")
    return names


def resolve_regression_manifest(
    spec: dict[str, Any],
    decision_entry: dict[str, Any],
    test_data: dict[str, Any],
    dep_data: dict[str, Any],
    repo_root: Path = Path("repository/click"),
) -> dict[str, Any]:
    """Verify upstream Click regression tests and build a separate regression manifest."""
    repo_root = repo_root.resolve()
    known_test_files = {tf["file_path"] for tf in test_data.get("test_files", [])}
    ast_cache: dict[str, set[str]] = {}

    upstream_tests = list(dict.fromkeys(spec["scope"]["upstream_regression_tests"]))
    req_regression_map: dict[str, list[str]] = {}

    for req in decision_entry.get("requirements", []):
        req_refs = list(dict.fromkeys(req.get("regression_tests", [])))
        req_regression_map[req["id"]] = req_refs
        for ref in req_refs:
            if ref not in upstream_tests:
                raise ValueError(
                    f"{spec['task_id']}: {req['id']} references {ref!r} not in scope.upstream_regression_tests."
                )

    for ref in upstream_tests:
        rel_file, _, func_name = ref.partition("::")
        if rel_file not in known_test_files:
            raise FileNotFoundError(f"Regression test file not in test_analysis.json: {rel_file}")
        full_path = repo_root / rel_file
        if not full_path.is_file():
            raise FileNotFoundError(f"Regression test file missing on disk: {full_path}")
        if func_name:
            if rel_file not in ast_cache:
                ast_cache[rel_file] = _collect_test_functions_from_file(full_path)
            if func_name not in ast_cache[rel_file]:
                raise ValueError(f"Regression test {ref!r} not found in {full_path}")

    dep_nodes = {n["id"]: n for n in dep_data.get("nodes", [])}
    affected_dependents: dict[str, list[str]] = {}
    for mod in spec["scope"]["affected_modules"]:
        node = dep_nodes.get(mod, {})
        affected_dependents[mod] = list(node.get("imported_by", []))

    return {
        "schema_version": "1.0",
        "task_id": spec["task_id"],
        "baseline_commit": spec["baseline"]["commit"],
        "upstream_regression_tests": upstream_tests,
        "unique_upstream_regression_test_count": len(upstream_tests),
        "regression_test_files": sorted(
            {ref.partition("::")[0] for ref in upstream_tests}
        ),
        "requirements_regression_map": req_regression_map,
        "dependency_importers": affected_dependents,
    }


def write_regression_manifest(manifest: dict[str, Any], output_path: Path) -> Path:
    """Persist regression_manifest.json to disk."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return output_path
