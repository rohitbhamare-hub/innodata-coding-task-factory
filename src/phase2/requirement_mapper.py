"""Static AST-based requirement-to-test mapping and validation for Phase 2."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any

REQ_TAG_RE = re.compile(r"\b(REQ-\d{3}-\d+)\b")


def _extract_req_ids_from_decorator(dec: ast.expr) -> list[str]:
    """Extract REQ-* identifiers from @pytest.mark.req(...) if present."""
    if not isinstance(dec, ast.Call):
        return []
    func_text = ast.unparse(dec.func)
    if not (func_text == "req" or func_text.endswith(".req")):
        return []
    found: list[str] = []
    for arg in dec.args:
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            found.extend(REQ_TAG_RE.findall(arg.value))
    return found


def extract_feature_test_requirements(test_file: Path) -> dict[str, Any]:
    """AST-parse a feature test file and extract test names and their mapped REQ-* IDs."""
    if not test_file.is_file():
        raise FileNotFoundError(f"Feature test file not found: {test_file}")

    source = test_file.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=test_file.as_posix())

    req_to_tests: dict[str, list[str]] = {}
    all_test_names: list[str] = []
    test_to_reqs: dict[str, list[str]] = {}

    def _record(qualified_name: str, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        all_test_names.append(qualified_name)
        req_ids: list[str] = []
        doc = ast.get_docstring(node) or ""
        req_ids.extend(REQ_TAG_RE.findall(doc))
        for dec in node.decorator_list:
            req_ids.extend(_extract_req_ids_from_decorator(dec))

        deduped = list(dict.fromkeys(req_ids))
        test_to_reqs[qualified_name] = deduped
        for req_id in deduped:
            req_to_tests.setdefault(req_id, []).append(qualified_name)

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith(
            "test_"
        ):
            _record(f"{test_file.name}::{node.name}", node)
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            for item in node.body:
                if isinstance(
                    item, (ast.FunctionDef, ast.AsyncFunctionDef)
                ) and item.name.startswith("test_"):
                    _record(f"{test_file.name}::{node.name}.{item.name}", item)

    return {
        "test_file": test_file.as_posix(),
        "test_names": all_test_names,
        "req_to_tests": req_to_tests,
        "test_to_reqs": test_to_reqs,
    }


def build_requirement_test_map(
    spec: dict[str, Any],
    decision_entry: dict[str, Any],
    feature_test_file: Path,
    regression_manifest: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Construct and validate requirement_test_map.json for a single feature."""
    task_id = spec["task_id"]
    extracted = extract_feature_test_requirements(feature_test_file)
    req_to_tests: dict[str, list[str]] = extracted["req_to_tests"]

    spec_req_ids = [req["id"] for req in spec["requirements"]]
    unknown_req_ids = sorted(set(req_to_tests.keys()) - set(spec_req_ids))
    if unknown_req_ids:
        raise ValueError(
            f"{task_id}: Feature tests reference unknown requirement IDs: {unknown_req_ids}"
        )

    untagged_tests = [
        tname for tname, reqs in extracted["test_to_reqs"].items() if not reqs
    ]
    if untagged_tests:
        raise ValueError(
            f"{task_id}: Feature tests missing [REQ-...] docstring tags: {untagged_tests}"
        )

    reg_by_req: dict[str, list[str]] = {}
    if regression_manifest and "requirements_regression_map" in regression_manifest:
        reg_by_req = regression_manifest["requirements_regression_map"]
    else:
        for req in decision_entry.get("requirements", []):
            reg_by_req[req["id"]] = list(req.get("regression_tests", []))

    mappings: list[dict[str, Any]] = []
    uncovered: list[str] = []
    unique_feature_tests: set[str] = set()
    unique_regression_tests: set[str] = set()

    for req_id in spec_req_ids:
        f_tests = list(dict.fromkeys(req_to_tests.get(req_id, [])))
        r_tests = list(dict.fromkeys(reg_by_req.get(req_id, [])))
        unique_feature_tests.update(f_tests)
        unique_regression_tests.update(r_tests)
        is_covered = len(f_tests) > 0
        if not is_covered:
            uncovered.append(req_id)
        mappings.append(
            {
                "requirement_id": req_id,
                "feature_tests": f_tests,
                "regression_tests": r_tests,
                "covered": is_covered,
            }
        )

    regression_files = sorted(
        {ref.partition("::")[0] for ref in unique_regression_tests if "::" in ref}
    )

    return {
        "schema_version": "1.0",
        "task_id": task_id,
        "spec_file": f"tasks/{task_id}/task_spec.json",
        "feature_test_file": feature_test_file.as_posix(),
        "regression_test_files": regression_files,
        "mappings": mappings,
        "coverage_summary": {
            "total_requirements": len(spec_req_ids),
            "covered_requirements": len(spec_req_ids) - len(uncovered),
            "uncovered_requirements": uncovered,
            "unique_feature_test_count": len(unique_feature_tests),
            "unique_upstream_regression_test_count": len(unique_regression_tests),
        },
    }


def write_requirement_test_map(mapping: dict[str, Any], output_path: Path) -> Path:
    """Persist requirement_test_map.json to disk."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(mapping, indent=2) + "\n", encoding="utf-8")
    return output_path
