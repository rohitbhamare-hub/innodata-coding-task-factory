"""AST-based source code analyzer for Python repositories (Phase 6)."""

from __future__ import annotations

import argparse
import ast
import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_IGNORED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".tox",
        "build",
        "dist",
        "node_modules",
        "htmlcov",
    }
)


def _unparse_node(node: ast.AST | None) -> str | None:
    """Safely convert an AST node back to source text."""
    if node is None:
        return None
    try:
        return ast.unparse(node)
    except Exception:
        return None


def _extract_parameters(args: ast.arguments) -> list[dict[str, Any]]:
    """Extract structured parameter metadata from a function's ast.arguments."""
    params: list[dict[str, Any]] = []

    pos_params = list(args.posonlyargs) + list(args.args)
    pos_defaults: list[ast.expr | None] = [None] * (
        len(pos_params) - len(args.defaults)
    ) + list(args.defaults)

    for idx, (arg, default) in enumerate(zip(pos_params, pos_defaults)):
        kind = "positional_only" if idx < len(args.posonlyargs) else "positional_or_keyword"
        params.append(
            {
                "name": arg.arg,
                "kind": kind,
                "annotation": _unparse_node(arg.annotation),
                "default": _unparse_node(default),
            }
        )

    if args.vararg is not None:
        params.append(
            {
                "name": args.vararg.arg,
                "kind": "var_positional",
                "annotation": _unparse_node(args.vararg.annotation),
                "default": None,
            }
        )

    for arg, default in zip(args.kwonlyargs, args.kw_defaults):
        params.append(
            {
                "name": arg.arg,
                "kind": "keyword_only",
                "annotation": _unparse_node(arg.annotation),
                "default": _unparse_node(default),
            }
        )

    if args.kwarg is not None:
        params.append(
            {
                "name": args.kwarg.arg,
                "kind": "var_keyword",
                "annotation": _unparse_node(args.kwarg.annotation),
                "default": None,
            }
        )

    return params


def _extract_function_info(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    file_path: str,
) -> dict[str, Any]:
    """Extract metadata for a single function or method definition."""
    return {
        "name": node.name,
        "file_path": file_path,
        "lineno": node.lineno,
        "end_lineno": getattr(node, "end_lineno", node.lineno),
        "is_async": isinstance(node, ast.AsyncFunctionDef),
        "decorators": [
            dec for d in node.decorator_list if (dec := _unparse_node(d)) is not None
        ],
        "parameters": _extract_parameters(node.args),
        "returns": _unparse_node(node.returns),
        "docstring": ast.get_docstring(node),
    }


def _extract_class_info(node: ast.ClassDef, file_path: str) -> dict[str, Any]:
    """Extract metadata for a class and its direct methods (excluding nested functions)."""
    methods: list[dict[str, Any]] = []
    for item in node.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            methods.append(_extract_function_info(item, file_path))

    return {
        "name": node.name,
        "file_path": file_path,
        "lineno": node.lineno,
        "end_lineno": getattr(node, "end_lineno", node.lineno),
        "bases": [b for base in node.bases if (b := _unparse_node(base)) is not None],
        "decorators": [
            dec for d in node.decorator_list if (dec := _unparse_node(d)) is not None
        ],
        "docstring": ast.get_docstring(node),
        "methods": methods,
    }


def _extract_imports(tree: ast.Module) -> list[dict[str, Any]]:
    """Extract all import and from-import statements in the module."""
    imports: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.append(
                {
                    "type": "import",
                    "module": None,
                    "level": 0,
                    "names": [
                        {"name": alias.name, "asname": alias.asname}
                        for alias in node.names
                    ],
                    "lineno": node.lineno,
                }
            )
        elif isinstance(node, ast.ImportFrom):
            imports.append(
                {
                    "type": "from",
                    "module": node.module,
                    "level": node.level,
                    "names": [
                        {"name": alias.name, "asname": alias.asname}
                        for alias in node.names
                    ],
                    "lineno": node.lineno,
                }
            )
    imports.sort(key=lambda item: item["lineno"])
    return imports


def _should_ignore(path: Path, root: Path, ignored_dirs: frozenset[str]) -> bool:
    """Return True if any directory component relative to root should be ignored."""
    try:
        rel_parts = path.relative_to(root).parts[:-1]
    except ValueError:
        return True
    for part in rel_parts:
        if part in ignored_dirs or part.endswith(".egg-info"):
            return True
    return False


def _derive_module_name(file_path: Path, root: Path) -> str:
    """Derive a dotted Python module name from a file path relative to root."""
    rel = file_path.relative_to(root)
    parts = list(rel.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts) if parts else rel.stem


def analyze_file(
    file_path: Path,
    source_root: Path,
    display_root: Path | None = None,
) -> dict[str, Any]:
    """Parse a single Python file and extract its AST structure."""
    rel_base = display_root if display_root is not None else source_root
    try:
        rel_path = file_path.relative_to(rel_base).as_posix()
    except ValueError:
        rel_path = file_path.name

    module_name = _derive_module_name(file_path, source_root)

    try:
        source = file_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        logger.warning("Failed to read %s: %s", rel_path, exc)
        return {
            "module_name": module_name,
            "file_path": rel_path,
            "parse_status": "read_error",
            "error": str(exc),
            "line_count": 0,
            "docstring": None,
            "imports": [],
            "classes": [],
            "functions": [],
        }

    try:
        tree = ast.parse(source, filename=rel_path)
    except SyntaxError as exc:
        logger.warning("SyntaxError in %s (line %s): %s", rel_path, exc.lineno, exc.msg)
        return {
            "module_name": module_name,
            "file_path": rel_path,
            "parse_status": "syntax_error",
            "error": f"{exc.msg} (line {exc.lineno})",
            "line_count": len(source.splitlines()),
            "docstring": None,
            "imports": [],
            "classes": [],
            "functions": [],
        }

    classes: list[dict[str, Any]] = []
    functions: list[dict[str, Any]] = []

    # Inspect only tree.body so methods and nested functions are never misclassified.
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            classes.append(_extract_class_info(node, rel_path))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append(_extract_function_info(node, rel_path))

    return {
        "module_name": module_name,
        "file_path": rel_path,
        "parse_status": "ok",
        "error": None,
        "line_count": len(source.splitlines()),
        "docstring": ast.get_docstring(tree),
        "imports": _extract_imports(tree),
        "classes": classes,
        "functions": functions,
    }


def analyze_repository(
    repo_root: Path,
    source_subdir: str | None = "src",
    ignored_dirs: frozenset[str] = DEFAULT_IGNORED_DIRS,
) -> dict[str, Any]:
    """Analyze all Python files in a repository and return structured AST data."""
    repo_root = repo_root.resolve()
    if not repo_root.exists():
        raise FileNotFoundError(f"Repository path does not exist: {repo_root}")

    if source_subdir:
        candidate = repo_root / source_subdir
        scan_root = candidate if candidate.is_dir() else repo_root
    else:
        scan_root = repo_root

    py_files = sorted(
        p
        for p in scan_root.rglob("*.py")
        if p.is_file() and not _should_ignore(p, scan_root, ignored_dirs)
    )

    modules = [
        analyze_file(py_file, source_root=scan_root, display_root=repo_root)
        for py_file in py_files
    ]

    parsed_ok = sum(1 for m in modules if m["parse_status"] == "ok")
    syntax_errors = sum(1 for m in modules if m["parse_status"] == "syntax_error")
    read_errors = sum(1 for m in modules if m["parse_status"] == "read_error")
    total_classes = sum(len(m["classes"]) for m in modules)
    total_methods = sum(
        len(cls["methods"]) for m in modules for cls in m["classes"]
    )
    total_functions = sum(len(m["functions"]) for m in modules)
    total_imports = sum(len(m["imports"]) for m in modules)

    return {
        "repository_root": repo_root.name,
        "scan_root": scan_root.relative_to(repo_root).as_posix()
        if scan_root != repo_root
        else ".",
        "summary": {
            "total_files": len(modules),
            "parsed_ok": parsed_ok,
            "syntax_errors": syntax_errors,
            "read_errors": read_errors,
            "total_classes": total_classes,
            "total_methods": total_methods,
            "total_top_level_functions": total_functions,
            "total_imports": total_imports,
        },
        "modules": modules,
    }


def run_ast_analysis(
    repo_root: Path = Path("repository/click"),
    output_path: Path = Path("data/repository_analysis.json"),
    source_subdir: str | None = "src",
) -> dict[str, Any]:
    """Run AST analysis and write the JSON report to output_path."""
    result = analyze_repository(repo_root=repo_root, source_subdir=source_subdir)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    logger.info("AST analysis written to %s", output_path)
    return result


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s: %(message)s",
    )
    parser = argparse.ArgumentParser(description="Analyze Python repository using AST.")
    parser.add_argument(
        "--repo",
        type=Path,
        default=Path("repository/click"),
        help="Path to the target repository root (default: repository/click).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/repository_analysis.json"),
        help="Output JSON path (default: data/repository_analysis.json).",
    )
    parser.add_argument(
        "--source-subdir",
        type=str,
        default="src",
        help="Subdirectory containing package source (default: src). Use '' for repo root.",
    )
    args = parser.parse_args()
    subdir = args.source_subdir if args.source_subdir else None

    result = run_ast_analysis(
        repo_root=args.repo,
        output_path=args.output,
        source_subdir=subdir,
    )
    summary = result["summary"]
    print(
        f"AST analysis complete: {summary['parsed_ok']}/{summary['total_files']} files parsed, "
        f"{summary['total_classes']} classes, {summary['total_methods']} methods, "
        f"{summary['total_top_level_functions']} top-level functions, "
        f"{summary['total_imports']} imports -> {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
