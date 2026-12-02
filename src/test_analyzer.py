"""Test suite analyzer for Click's pytest suite (Phase 8).

Distinguishes between:
- Direct references: explicit `click` imports and `click.<attr>` AST usages.
- Approximate references: filename-to-module heuristics (e.g. `test_parser.py` -> `click.parser`).
"""

from __future__ import annotations

import argparse
import ast
import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def _is_parametrize_decorator(dec: ast.expr) -> tuple[bool, str | None]:
    """Check if a decorator is pytest.mark.parametrize and extract its argnames."""
    target = dec.func if isinstance(dec, ast.Call) else dec
    unparsed = ast.unparse(target)
    if "parametrize" in unparsed.split("."):
        if isinstance(dec, ast.Call) and dec.args:
            try:
                argnames = ast.literal_eval(dec.args[0])
                if isinstance(argnames, (list, tuple)):
                    return True, ", ".join(str(a) for a in argnames)
                return True, str(argnames)
            except Exception:
                return True, ast.unparse(dec.args[0])
        return True, None
    return False, None


def _extract_click_imports(tree: ast.Module) -> dict[str, Any]:
    """Extract direct Click module/symbol imports from a test file AST."""
    modules_imported: set[str] = set()
    symbols_imported: set[str] = set()
    click_aliases: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "click" or alias.name.startswith("click."):
                    modules_imported.add(alias.name)
                    click_aliases.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if mod == "click" or mod.startswith("click."):
                modules_imported.add(mod)
                for alias in node.names:
                    symbols_imported.add(alias.name)

    return {
        "modules": sorted(modules_imported),
        "symbols": sorted(symbols_imported),
        "aliases": sorted(click_aliases),
    }


def _extract_direct_symbol_calls(
    node: ast.AST,
    click_aliases: set[str],
    imported_symbols: set[str],
) -> list[str]:
    """Extract direct references to Click attributes or imported Click symbols in a test node."""
    refs: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Attribute) and isinstance(child.value, ast.Name):
            if child.value.id in click_aliases:
                refs.add(f"{child.value.id}.{child.attr}")
        elif isinstance(child, ast.Name) and child.id in imported_symbols:
            refs.add(child.id)
    return sorted(refs)


def _extract_test_func(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    click_aliases: set[str],
    imported_symbols: set[str],
) -> dict[str, Any]:
    """Extract metadata for a single test_* function."""
    is_parametrized = False
    parametrize_args: list[str] = []
    decorators: list[str] = []

    for dec in node.decorator_list:
        decorators.append(ast.unparse(dec))
        is_param, argnames = _is_parametrize_decorator(dec)
        if is_param:
            is_parametrized = True
            if argnames:
                parametrize_args.append(argnames)

    return {
        "name": node.name,
        "lineno": node.lineno,
        "end_lineno": getattr(node, "end_lineno", node.lineno),
        "is_parametrized": is_parametrized,
        "parametrize_args": parametrize_args,
        "decorators": decorators,
        "direct_symbol_references": _extract_direct_symbol_calls(
            node, click_aliases, imported_symbols
        ),
    }


def analyze_test_file(
    file_path: Path,
    repo_root: Path,
    known_modules: set[str],
) -> dict[str, Any]:
    """Analyze a single pytest file."""
    rel_path = file_path.relative_to(repo_root).as_posix()
    try:
        source = file_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=rel_path)
    except (OSError, UnicodeDecodeError, SyntaxError) as exc:
        logger.warning("Failed to parse test file %s: %s", rel_path, exc)
        return {
            "file_path": rel_path,
            "parse_status": "error",
            "error": str(exc),
            "direct_references": {"modules": [], "symbols": []},
            "approximate_references": {"modules": []},
            "test_classes": [],
            "test_functions": [],
        }

    click_imports = _extract_click_imports(tree)
    click_aliases = set(click_imports["aliases"])
    imported_symbols = set(click_imports["symbols"])

    test_classes: list[dict[str, Any]] = []
    test_functions: list[dict[str, Any]] = []

    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            methods = [
                _extract_test_func(item, click_aliases, imported_symbols)
                for item in node.body
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                and item.name.startswith("test_")
            ]
            test_classes.append(
                {
                    "name": node.name,
                    "lineno": node.lineno,
                    "test_methods": methods,
                }
            )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith(
            "test_"
        ):
            test_functions.append(
                _extract_test_func(node, click_aliases, imported_symbols)
            )

    # Approximate module mapping based on test filename (e.g., test_parser.py -> click.parser)
    stem = file_path.stem
    approx_modules: list[str] = []
    if stem.startswith("test_"):
        candidate = f"click.{stem[len('test_'):]}"
        if candidate in known_modules:
            approx_modules.append(candidate)

    return {
        "file_path": rel_path,
        "parse_status": "ok",
        "error": None,
        "direct_references": {
            "modules": click_imports["modules"],
            "symbols": click_imports["symbols"],
        },
        "approximate_references": {
            "modules": approx_modules,
            "basis": "filename_to_module_heuristic",
        },
        "test_classes": test_classes,
        "test_functions": test_functions,
    }


def analyze_tests(
    repo_root: Path = Path("repository/click"),
    analysis_path: Path = Path("data/repository_analysis.json"),
) -> dict[str, Any]:
    """Analyze the test suite of the target repository."""
    repo_root = repo_root.resolve()
    tests_dir = repo_root / "tests"
    if not tests_dir.is_dir():
        raise FileNotFoundError(f"Tests directory not found: {tests_dir}")

    known_modules: set[str] = set()
    if analysis_path.is_file():
        ast_data = json.loads(analysis_path.read_text(encoding="utf-8"))
        known_modules = {m["module_name"] for m in ast_data.get("modules", [])}

    test_files = sorted(
        p for p in tests_dir.rglob("*.py") if p.is_file() and "__pycache__" not in p.parts
    )

    analyzed_files = [
        analyze_test_file(tf, repo_root=repo_root, known_modules=known_modules)
        for tf in test_files
    ]

    module_reference_map: dict[str, dict[str, list[str]]] = {
        mod: {"direct_test_files": [], "approximate_test_files": []}
        for mod in sorted(known_modules)
    }

    total_test_functions = 0
    total_test_classes = 0
    total_parametrized = 0

    for tf in analyzed_files:
        fp = tf["file_path"]
        total_test_classes += len(tf["test_classes"])
        file_funcs = list(tf["test_functions"])
        for cls in tf["test_classes"]:
            file_funcs.extend(cls["test_methods"])
        total_test_functions += len(file_funcs)
        total_parametrized += sum(1 for f in file_funcs if f["is_parametrized"])

        for mod in tf["direct_references"]["modules"]:
            if mod in module_reference_map and fp not in module_reference_map[mod]["direct_test_files"]:
                module_reference_map[mod]["direct_test_files"].append(fp)

        for mod in tf["approximate_references"]["modules"]:
            if mod in module_reference_map and fp not in module_reference_map[mod]["approximate_test_files"]:
                module_reference_map[mod]["approximate_test_files"].append(fp)

    modules_without_obvious_references = [
        mod
        for mod, refs in module_reference_map.items()
        if not refs["direct_test_files"] and not refs["approximate_test_files"]
    ]

    return {
        "repository_root": repo_root.name,
        "tests_root": "tests",
        "methodology_note": (
            "Direct references reflect explicit imports and AST attribute accesses; "
            "approximate references reflect filename heuristics and do not guarantee "
            "runtime coverage."
        ),
        "summary": {
            "total_test_files": len(analyzed_files),
            "total_test_classes": total_test_classes,
            "total_test_functions": total_test_functions,
            "total_parametrized_tests": total_parametrized,
            "modules_with_no_direct_or_approx_refs": len(
                modules_without_obvious_references
            ),
        },
        "module_test_mapping": module_reference_map,
        "modules_with_limited_references": modules_without_obvious_references,
        "test_files": analyzed_files,
    }


def run_test_analysis(
    repo_root: Path = Path("repository/click"),
    analysis_path: Path = Path("data/repository_analysis.json"),
    output_path: Path = Path("data/test_analysis.json"),
) -> dict[str, Any]:
    """Run test suite analysis and write JSON report."""
    result = analyze_tests(repo_root=repo_root, analysis_path=analysis_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    logger.info("Test analysis written to %s", output_path)
    return result


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(description="Analyze pytest test suite.")
    parser.add_argument("--repo", type=Path, default=Path("repository/click"))
    parser.add_argument(
        "--ast-input", type=Path, default=Path("data/repository_analysis.json")
    )
    parser.add_argument(
        "--output", type=Path, default=Path("data/test_analysis.json")
    )
    args = parser.parse_args()
    result = run_test_analysis(
        repo_root=args.repo,
        analysis_path=args.ast_input,
        output_path=args.output,
    )
    s = result["summary"]
    print(
        f"Test analysis complete: {s['total_test_files']} files, "
        f"{s['total_test_classes']} classes, {s['total_test_functions']} tests "
        f"({s['total_parametrized_tests']} parametrized) -> {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
