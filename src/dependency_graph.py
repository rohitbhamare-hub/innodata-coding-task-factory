"""Module-level import dependency graph builder (Phase 7).

Builds a directed import graph from AST analysis output using NetworkX.
Note: Edges represent static module-level import relationships, not a complete
runtime function-call graph.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

import networkx as nx

logger = logging.getLogger(__name__)


def _resolve_relative_import(
    source_module: str,
    is_package_init: bool,
    target_module: str | None,
    level: int,
) -> str:
    """Resolve a relative import against the importing module's package path."""
    parts = source_module.split(".") if source_module else []
    package_parts = parts if is_package_init else parts[:-1]

    if level > 1:
        steps_up = level - 1
        package_parts = package_parts[: max(0, len(package_parts) - steps_up)]

    if target_module:
        return ".".join([*package_parts, *target_module.split(".")])
    return ".".join(package_parts)


def _classify_external(module_name: str) -> str:
    """Classify a non-internal module as 'stdlib' or 'third_party'."""
    top_level = module_name.split(".")[0]
    if top_level in sys.stdlib_module_names:
        return "stdlib"
    return "third_party"


def build_dependency_graph(analysis_data: dict[str, Any]) -> dict[str, Any]:
    """Construct a directed module-level import graph from repository AST data."""
    modules = analysis_data.get("modules", [])
    internal_modules: set[str] = {
        m["module_name"] for m in modules if m.get("module_name")
    }

    graph = nx.DiGraph()
    for mod in modules:
        mod_name = mod["module_name"]
        graph.add_node(
            mod_name,
            node_type="internal",
            file_path=mod.get("file_path"),
        )

    internal_edges: dict[tuple[str, str], dict[str, Any]] = {}
    external_dependencies: dict[str, dict[str, Any]] = {}

    for mod in modules:
        src = mod["module_name"]
        file_path = mod.get("file_path", "")
        is_init = file_path.endswith("__init__.py")

        for imp in mod.get("imports", []):
            imp_type = imp.get("type")
            level = imp.get("level", 0)
            lineno = imp.get("lineno")
            names = imp.get("names", [])

            candidate_targets: list[tuple[str, list[str]]] = []

            if imp_type == "import":
                for alias in names:
                    candidate_targets.append((alias["name"], []))
            elif imp_type == "from":
                raw_mod = imp.get("module")
                if level > 0:
                    resolved = _resolve_relative_import(src, is_init, raw_mod, level)
                    if resolved:
                        imported_symbols = [a["name"] for a in names]
                        # Handle `from . import submodule`
                        if raw_mod is None:
                            for sym in imported_symbols:
                                sub = f"{resolved}.{sym}" if resolved else sym
                                if sub in internal_modules:
                                    candidate_targets.append((sub, [sym]))
                                else:
                                    candidate_targets.append((resolved, [sym]))
                        else:
                            candidate_targets.append((resolved, imported_symbols))
                elif raw_mod:
                    candidate_targets.append((raw_mod, [a["name"] for a in names]))

            for target, symbols in candidate_targets:
                if not target:
                    continue
                if target in internal_modules:
                    if target == src:
                        continue
                    edge_key = (src, target)
                    if edge_key not in internal_edges:
                        internal_edges[edge_key] = {
                            "source": src,
                            "target": target,
                            "relationship": "module_import",
                            "imported_names": [],
                            "line_numbers": [],
                        }
                    for sym in symbols:
                        if sym not in internal_edges[edge_key]["imported_names"]:
                            internal_edges[edge_key]["imported_names"].append(sym)
                    if lineno is not None:
                        internal_edges[edge_key]["line_numbers"].append(lineno)
                    graph.add_edge(src, target)
                else:
                    ext_key = target.split(".")[0]
                    if ext_key not in external_dependencies:
                        external_dependencies[ext_key] = {
                            "module": ext_key,
                            "category": _classify_external(ext_key),
                            "imported_by": [],
                            "full_targets": [],
                        }
                    if src not in external_dependencies[ext_key]["imported_by"]:
                        external_dependencies[ext_key]["imported_by"].append(src)
                    if target not in external_dependencies[ext_key]["full_targets"]:
                        external_dependencies[ext_key]["full_targets"].append(target)

    nodes_data: list[dict[str, Any]] = []
    for node in sorted(graph.nodes()):
        in_deg = graph.in_degree(node)
        out_deg = graph.out_degree(node)
        nodes_data.append(
            {
                "id": node,
                "file_path": graph.nodes[node].get("file_path"),
                "in_degree": in_deg,
                "out_degree": out_deg,
                "total_degree": in_deg + out_deg,
                "imported_by": sorted(graph.predecessors(node)),
                "imports_internal": sorted(graph.successors(node)),
            }
        )

    high_incoming = sorted(
        (
            {"module": n["id"], "in_degree": n["in_degree"]}
            for n in nodes_data
            if n["in_degree"] > 0
        ),
        key=lambda x: (-x["in_degree"], x["module"]),
    )
    high_outgoing = sorted(
        (
            {"module": n["id"], "out_degree": n["out_degree"]}
            for n in nodes_data
            if n["out_degree"] > 0
        ),
        key=lambda x: (-x["out_degree"], x["module"]),
    )

    edges_list = sorted(
        internal_edges.values(), key=lambda e: (e["source"], e["target"])
    )
    external_list = sorted(
        external_dependencies.values(),
        key=lambda e: (-len(e["imported_by"]), e["module"]),
    )

    cycles = [sorted(c) for c in nx.simple_cycles(graph)]

    return {
        "graph_type": "module_import_directed_graph",
        "scope_note": (
            "Represents static module-level import relationships only; "
            "not a complete function-level call graph."
        ),
        "summary": {
            "internal_module_count": len(nodes_data),
            "internal_edge_count": len(edges_list),
            "external_dependency_count": len(external_list),
            "cycle_count": len(cycles),
        },
        "hubs": {
            "most_imported_modules": high_incoming[:10],
            "most_importing_modules": high_outgoing[:10],
        },
        "cycles": cycles,
        "nodes": nodes_data,
        "edges": edges_list,
        "external_dependencies": external_list,
    }


def run_dependency_graph(
    analysis_path: Path = Path("data/repository_analysis.json"),
    output_path: Path = Path("data/dependency_graph.json"),
) -> dict[str, Any]:
    """Load AST analysis JSON, build the dependency graph, and save it."""
    if not analysis_path.is_file():
        raise FileNotFoundError(
            f"AST analysis file not found: {analysis_path}. Run Phase 6 first."
        )
    analysis_data = json.loads(analysis_path.read_text(encoding="utf-8"))
    graph_data = build_dependency_graph(analysis_data)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(graph_data, indent=2), encoding="utf-8")
    logger.info("Dependency graph written to %s", output_path)
    return graph_data


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(
        description="Build module-level dependency graph from AST analysis."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/repository_analysis.json"),
        help="Input AST analysis JSON path.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/dependency_graph.json"),
        help="Output dependency graph JSON path.",
    )
    args = parser.parse_args()
    result = run_dependency_graph(analysis_path=args.input, output_path=args.output)
    s = result["summary"]
    print(
        f"Dependency graph complete: {s['internal_module_count']} internal modules, "
        f"{s['internal_edge_count']} internal edges, "
        f"{s['external_dependency_count']} external deps, "
        f"{s['cycle_count']} cycles -> {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
