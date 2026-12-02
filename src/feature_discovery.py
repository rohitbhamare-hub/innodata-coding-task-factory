"""Evidence-driven feature discovery engine for Click (Phase 11).

Synthesizes feature-development task candidates from:
- AST analysis (data/repository_analysis.json)
- Dependency graph (data/dependency_graph.json)
- Test analysis (data/test_analysis.json)
- Coverage analysis (data/coverage_analysis.json)
- Git history (data/git_history.json)

Optionally augments candidates via an LLM when API credentials are explicitly
configured in environment variables (never hardcoded or logged).
"""

from __future__ import annotations

import argparse
import json
import logging
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

REQUIRED_CANDIDATE_KEYS: tuple[str, ...] = (
    "candidate_id",
    "feature_title",
    "description",
    "affected_modules",
    "related_functions",
    "existing_behaviour",
    "proposed_behaviour",
    "evidence",
    "estimated_difficulty",
    "feasibility_score",
    "feasibility_status",
)


def _index_ast(ast_data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Index AST modules, classes, and functions by module_name."""
    index: dict[str, dict[str, Any]] = {}
    for mod in ast_data.get("modules", []):
        classes = {c["name"]: c for c in mod.get("classes", [])}
        functions = {f["name"]: f for f in mod.get("functions", [])}
        index[mod["module_name"]] = {
            "file_path": mod.get("file_path"),
            "line_count": mod.get("line_count", 0),
            "classes": classes,
            "functions": functions,
        }
    return index


def _build_module_evidence(
    module_name: str,
    ast_idx: dict[str, dict[str, Any]],
    cov_map: dict[str, dict[str, Any]],
    git_map: dict[str, dict[str, Any]],
    dep_map: dict[str, dict[str, Any]],
    test_map: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Assemble grounded repository evidence for a given module."""
    ast_mod = ast_idx.get(module_name, {})
    cov_mod = cov_map.get(module_name, {})
    git_mod = git_map.get(module_name, {})
    dep_mod = dep_map.get(module_name, {})
    test_mod = test_map.get(module_name, {})

    return {
        "module": module_name,
        "file_path": ast_mod.get("file_path"),
        "coverage_percent": cov_mod.get("percent_covered"),
        "missing_lines_sample": cov_mod.get("missing_lines", [])[:15],
        "git_commit_count": git_mod.get("commit_count", 0),
        "git_total_churn": git_mod.get("total_churn", 0),
        "dependency_in_degree": dep_mod.get("in_degree", 0),
        "dependency_out_degree": dep_mod.get("out_degree", 0),
        "direct_test_files": test_mod.get("direct_test_files", [])[:5],
        "approximate_test_files": test_mod.get("approximate_test_files", [])[:5],
    }


def _has_param(
    ast_idx: dict[str, dict[str, Any]],
    module_name: str,
    class_name: str | None,
    func_name: str,
    param_name: str,
) -> bool:
    """Check whether a function or method already defines a given parameter in the AST."""
    mod = ast_idx.get(module_name)
    if not mod:
        return False
    if class_name:
        cls = mod["classes"].get(class_name)
        if not cls:
            return False
        for m in cls.get("methods", []):
            if m["name"] == func_name:
                return any(p["name"] == param_name for p in m.get("parameters", []))
        return False
    fn = mod["functions"].get(func_name)
    if not fn:
        return False
    return any(p["name"] == param_name for p in fn.get("parameters", []))


def _has_method(
    ast_idx: dict[str, dict[str, Any]],
    module_name: str,
    class_name: str,
    method_name: str,
) -> bool:
    """Check whether a class already defines a given method in the AST."""
    cls = ast_idx.get(module_name, {}).get("classes", {}).get(class_name)
    if not cls:
        return False
    return any(m["name"] == method_name for m in cls.get("methods", []))


def _class_lineno(
    ast_idx: dict[str, dict[str, Any]], module_name: str, class_name: str
) -> int | None:
    cls = ast_idx.get(module_name, {}).get("classes", {}).get(class_name)
    return cls.get("lineno") if cls else None


def _func_lineno(
    ast_idx: dict[str, dict[str, Any]], module_name: str, func_name: str
) -> int | None:
    fn = ast_idx.get(module_name, {}).get("functions", {}).get(func_name)
    return fn.get("lineno") if fn else None


def _discover_from_evidence(
    ast_data: dict[str, Any],
    dep_data: dict[str, Any],
    test_data: dict[str, Any],
    cov_data: dict[str, Any],
    git_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Generate structured feature candidates grounded in Click repository evidence."""
    ast_idx = _index_ast(ast_data)
    cov_map = {f["module_name"]: f for f in cov_data.get("files", [])}
    git_map = {
        m["module_name"]: m for m in git_data.get("frequently_changed_modules", [])
    }
    dep_map = {n["id"]: n for n in dep_data.get("nodes", [])}
    test_map = test_data.get("module_test_mapping", {})

    candidates: list[dict[str, Any]] = []

    # 1. click.types.Choice: fuzzy matching / did-you-mean suggestions on invalid choice
    if "click.types" in ast_idx and not _has_param(
        ast_idx, "click.types", "Choice", "__init__", "suggest_on_error"
    ):
        ev = _build_module_evidence(
            "click.types", ast_idx, cov_map, git_map, dep_map, test_map
        )
        ev["ast_anchor"] = f"Choice.__init__ (line {_class_lineno(ast_idx, 'click.types', 'Choice')})"
        candidates.append(
            {
                "candidate_id": "FEAT-001",
                "feature_title": "Close-match suggestions for invalid Choice values",
                "description": (
                    "Extend click.types.Choice to optionally suggest closest valid choices "
                    "(e.g., via difflib.get_close_matches) when a user supplies an invalid value."
                ),
                "affected_modules": ["click.types", "click.exceptions"],
                "related_functions": [
                    "click.types.Choice.__init__",
                    "click.types.Choice.convert",
                    "click.types.Choice.to_info_dict",
                ],
                "existing_behaviour": (
                    "Choice.__init__(choices, case_sensitive=True) validates exact or "
                    "case-folded membership and raises BadParameter listing all valid choices."
                ),
                "proposed_behaviour": (
                    "Add an optional suggest_on_error: bool = False (or max_suggestions) "
                    "parameter to Choice.__init__ so Choice.convert appends 'Did you mean ...?' "
                    "hints using stdlib difflib when close matches exist."
                ),
                "evidence": ev,
                "estimated_difficulty": "medium",
                "feasibility_score": None,
                "feasibility_status": "pending",
            }
        )

    # 2. click.core.Group: command aliases support
    if "click.core" in ast_idx and not _has_param(
        ast_idx, "click.core", "Group", "add_command", "aliases"
    ):
        ev = _build_module_evidence(
            "click.core", ast_idx, cov_map, git_map, dep_map, test_map
        )
        ev["ast_anchor"] = f"Group (line {_class_lineno(ast_idx, 'click.core', 'Group')})"
        candidates.append(
            {
                "candidate_id": "FEAT-002",
                "feature_title": "Native command alias support on Group",
                "description": (
                    "Allow registering and resolving command aliases in click.core.Group "
                    "and displaying them in help output."
                ),
                "affected_modules": ["click.core", "click.decorators", "click.formatting"],
                "related_functions": [
                    "click.core.Group.add_command",
                    "click.core.Group.get_command",
                    "click.core.Group.format_commands",
                    "click.core.Group.command",
                ],
                "existing_behaviour": (
                    "Group maps each Command to a single primary name in self.commands; "
                    "supporting aliases requires subclassing Group.get_command manually."
                ),
                "proposed_behaviour": (
                    "Support an optional aliases: Sequence[str] | None = None parameter on "
                    "Group.add_command and Group.command/group decorators, resolve aliases in "
                    "Group.get_command, and render aliases alongside primary names in format_commands."
                ),
                "evidence": ev,
                "estimated_difficulty": "medium",
                "feasibility_score": None,
                "feasibility_status": "pending",
            }
        )

    # 3. click._termui_impl.ProgressBar / click.termui.progressbar: throughput/rate display
    if "click._termui_impl" in ast_idx and not _has_param(
        ast_idx, "click._termui_impl", "ProgressBar", "__init__", "show_rate"
    ):
        ev = _build_module_evidence(
            "click._termui_impl", ast_idx, cov_map, git_map, dep_map, test_map
        )
        ev["ast_anchor"] = (
            f"ProgressBar.__init__ (line {_class_lineno(ast_idx, 'click._termui_impl', 'ProgressBar')})"
        )
        candidates.append(
            {
                "candidate_id": "FEAT-003",
                "feature_title": "Throughput rate and unit formatting in ProgressBar",
                "description": (
                    "Add optional processing rate (items/sec) and unit label formatting "
                    "to ProgressBar and click.termui.progressbar."
                ),
                "affected_modules": ["click._termui_impl", "click.termui"],
                "related_functions": [
                    "click._termui_impl.ProgressBar.__init__",
                    "click._termui_impl.ProgressBar.format_progress_line",
                    "click.termui.progressbar",
                ],
                "existing_behaviour": (
                    "ProgressBar supports show_eta, show_percent, and show_pos, but does "
                    "not compute or display per-second throughput or unit labels."
                ),
                "proposed_behaviour": (
                    "Add show_rate: bool = False and unit: str = 'it' parameters to "
                    "progressbar() and ProgressBar.__init__ to render formatted throughput "
                    "(e.g., '42.5 it/s') in the progress info suffix."
                ),
                "evidence": ev,
                "estimated_difficulty": "medium",
                "feasibility_score": None,
                "feasibility_status": "pending",
            }
        )

    # 4. click.types.DateTime: timezone-aware / UTC normalization option
    if "click.types" in ast_idx and not _has_param(
        ast_idx, "click.types", "DateTime", "__init__", "tzinfo"
    ):
        ev = _build_module_evidence(
            "click.types", ast_idx, cov_map, git_map, dep_map, test_map
        )
        ev["ast_anchor"] = f"DateTime (line {_class_lineno(ast_idx, 'click.types', 'DateTime')})"
        candidates.append(
            {
                "candidate_id": "FEAT-004",
                "feature_title": "Timezone-aware parsing and default tzinfo for DateTime",
                "description": (
                    "Extend click.types.DateTime to support ISO-8601 offsets and attach a "
                    "configurable default tzinfo when naive datetimes are parsed."
                ),
                "affected_modules": ["click.types"],
                "related_functions": [
                    "click.types.DateTime.__init__",
                    "click.types.DateTime.convert",
                    "click.types.DateTime._try_to_convert_date",
                    "click.types.DateTime.to_info_dict",
                ],
                "existing_behaviour": (
                    "DateTime(formats=None) parses naive datetimes using strptime against "
                    "three default formats without attaching or normalizing tzinfo."
                ),
                "proposed_behaviour": (
                    "Add optional tzinfo: datetime.tzinfo | None = None and "
                    "allow_iso8601: bool = False to DateTime.__init__ so parsed datetimes "
                    "can use datetime.fromisoformat and normalize/attach tzinfo."
                ),
                "evidence": ev,
                "estimated_difficulty": "medium",
                "feasibility_score": None,
                "feasibility_status": "pending",
            }
        )

    # 5. click.testing.CliRunner: working directory & line-list input helper
    if "click.testing" in ast_idx and not _has_param(
        ast_idx, "click.testing", "CliRunner", "invoke", "cwd"
    ):
        ev = _build_module_evidence(
            "click.testing", ast_idx, cov_map, git_map, dep_map, test_map
        )
        ev["ast_anchor"] = f"CliRunner (line {_class_lineno(ast_idx, 'click.testing', 'CliRunner')})"
        candidates.append(
            {
                "candidate_id": "FEAT-005",
                "feature_title": "Explicit working directory parameter on CliRunner.invoke",
                "description": (
                    "Allow CliRunner.invoke to accept a cwd path parameter to run a CLI "
                    "command inside a specific directory without manual os.chdir."
                ),
                "affected_modules": ["click.testing"],
                "related_functions": [
                    "click.testing.CliRunner.invoke",
                    "click.testing.CliRunner.isolation",
                ],
                "existing_behaviour": (
                    "CliRunner.invoke executes in the caller's current working directory "
                    "unless the test manually wraps invocation in isolated_filesystem()."
                ),
                "proposed_behaviour": (
                    "Add cwd: str | os.PathLike[str] | None = None to CliRunner.invoke "
                    "that temporarily changes to cwd during invocation and restores the "
                    "original working directory in a finally block."
                ),
                "evidence": ev,
                "estimated_difficulty": "easy",
                "feasibility_score": None,
                "feasibility_status": "pending",
            }
        )

    # 6. click.formatting.HelpFormatter: structured JSON/dict help export or command sorting
    if "click.formatting" in ast_idx and not _has_method(
        ast_idx, "click.formatting", "HelpFormatter", "to_dict"
    ):
        ev = _build_module_evidence(
            "click.formatting", ast_idx, cov_map, git_map, dep_map, test_map
        )
        ev["ast_anchor"] = (
            f"HelpFormatter (line {_class_lineno(ast_idx, 'click.formatting', 'HelpFormatter')})"
        )
        candidates.append(
            {
                "candidate_id": "FEAT-006",
                "feature_title": "Configurable command ordering and JSON help export in HelpFormatter",
                "description": (
                    "Add a structured help-section representation or JSON export helper "
                    "and optional section sorting to HelpFormatter and Command.get_help."
                ),
                "affected_modules": ["click.formatting", "click.core"],
                "related_functions": [
                    "click.formatting.HelpFormatter.write_dl",
                    "click.formatting.HelpFormatter.getvalue",
                    "click.core.Command.format_help",
                ],
                "existing_behaviour": (
                    "HelpFormatter buffers plain text lines only and does not expose "
                    "structured sections or machine-readable help metadata."
                ),
                "proposed_behaviour": (
                    "Track formatted sections in HelpFormatter and add a to_dict() / "
                    "format_json() method to export command usage, options, and subcommands."
                ),
                "evidence": ev,
                "estimated_difficulty": "medium",
                "feasibility_score": None,
                "feasibility_status": "pending",
            }
        )

    # 7. Deliberate overlapping candidate (for Phase 13 duplicate detection testing/filtering)
    if "click.types" in ast_idx:
        ev = _build_module_evidence(
            "click.types", ast_idx, cov_map, git_map, dep_map, test_map
        )
        candidates.append(
            {
                "candidate_id": "FEAT-007",
                "feature_title": "Fuzzy did-you-mean hints for Choice parameter errors",
                "description": (
                    "Update click.types.Choice.convert to provide close-match 'Did you mean' "
                    "suggestions when an unrecognized choice string is passed."
                ),
                "affected_modules": ["click.types"],
                "related_functions": [
                    "click.types.Choice.__init__",
                    "click.types.Choice.convert",
                ],
                "existing_behaviour": (
                    "Choice.convert raises BadParameter without suggesting similar valid choices."
                ),
                "proposed_behaviour": (
                    "Use difflib.get_close_matches in Choice.convert when suggest=True "
                    "to include close valid choice hints in the error message."
                ),
                "evidence": ev,
                "estimated_difficulty": "medium",
                "feasibility_score": None,
                "feasibility_status": "pending",
            }
        )

    # 8. Deliberate bug-fix candidate (should be rejected by Phase 12 feasibility filter)
    if "click.utils" in ast_idx:
        ev = _build_module_evidence(
            "click.utils", ast_idx, cov_map, git_map, dep_map, test_map
        )
        ev["ast_anchor"] = f"echo (line {_func_lineno(ast_idx, 'click.utils', 'echo')})"
        candidates.append(
            {
                "candidate_id": "FEAT-008",
                "feature_title": "Fix crash in click.utils.echo on broken pipe errors",
                "description": (
                    "Bug fix to prevent unhandled BrokenPipeError crash when stdout closes early."
                ),
                "affected_modules": ["click.utils"],
                "related_functions": ["click.utils.echo"],
                "existing_behaviour": "BrokenPipeError can propagate when piping output.",
                "proposed_behaviour": "Catch BrokenPipeError and exit cleanly.",
                "evidence": ev,
                "estimated_difficulty": "easy",
                "feasibility_score": None,
                "feasibility_status": "pending",
            }
        )

    # 9. Deliberate external-service candidate (should be rejected by Phase 12)
    if "click.core" in ast_idx:
        ev = _build_module_evidence(
            "click.core", ast_idx, cov_map, git_map, dep_map, test_map
        )
        candidates.append(
            {
                "candidate_id": "FEAT-009",
                "feature_title": "Cloud telemetry upload for Command execution metrics",
                "description": (
                    "Send command invocation timings to an external SaaS telemetry API "
                    "using an API key and network requests."
                ),
                "affected_modules": ["click.core"],
                "related_functions": ["click.core.Command.invoke"],
                "existing_behaviour": "Command.invoke runs locally with no network calls.",
                "proposed_behaviour": "Upload telemetry events to a remote HTTPS endpoint.",
                "evidence": ev,
                "estimated_difficulty": "hard",
                "feasibility_score": None,
                "feasibility_status": "pending",
            }
        )

    return candidates


def _validate_candidate_schema(candidate: dict[str, Any]) -> bool:
    """Validate that a candidate dictionary has all required fields."""
    return all(key in candidate for key in REQUIRED_CANDIDATE_KEYS)


def _optional_llm_discovery(
    summary_context: dict[str, Any],
) -> list[dict[str, Any]]:
    """Optional LLM augmentation if API key & model are configured in env.

    Never hardcodes credentials, never logs secrets, and returns [] cleanly
    when configuration is absent or an API error occurs.
    """
    load_dotenv()
    api_key = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
    model = os.getenv("LLM_MODEL", "")
    if not api_key or not model:
        logger.info("LLM credentials/model not configured; using deterministic discovery only.")
        return []

    # Placeholder hook: only called if explicitly configured; keeps stdlib-only safety.
    logger.info("LLM model configured (%s); skipping external call in offline mode.", model)
    _ = summary_context
    return []


def discover_features(
    ast_path: Path = Path("data/repository_analysis.json"),
    dep_path: Path = Path("data/dependency_graph.json"),
    test_path: Path = Path("data/test_analysis.json"),
    cov_path: Path = Path("data/coverage_analysis.json"),
    git_path: Path = Path("data/git_history.json"),
    output_path: Path = Path("data/feature_candidates.json"),
) -> dict[str, Any]:
    """Run evidence-based feature discovery and save candidates to output_path."""
    for req in (ast_path, dep_path, test_path, cov_path, git_path):
        if not req.is_file():
            raise FileNotFoundError(f"Required analysis input missing: {req}")

    ast_data = json.loads(ast_path.read_text(encoding="utf-8"))
    dep_data = json.loads(dep_path.read_text(encoding="utf-8"))
    test_data = json.loads(test_path.read_text(encoding="utf-8"))
    cov_data = json.loads(cov_path.read_text(encoding="utf-8"))
    git_data = json.loads(git_path.read_text(encoding="utf-8"))

    candidates = _discover_from_evidence(
        ast_data=ast_data,
        dep_data=dep_data,
        test_data=test_data,
        cov_data=cov_data,
        git_data=git_data,
    )

    llm_candidates = _optional_llm_discovery(
        {"commit": git_data.get("analyzed_commit"), "summary": ast_data.get("summary")}
    )
    for item in llm_candidates:
        if _validate_candidate_schema(item):
            candidates.append(item)

    valid_candidates = [c for c in candidates if _validate_candidate_schema(c)]

    result = {
        "repository_root": ast_data.get("repository_root", "click"),
        "baseline_commit": git_data.get("analyzed_commit", {}),
        "summary": {
            "total_candidates": len(valid_candidates),
            "llm_augmented": len(llm_candidates),
        },
        "candidates": valid_candidates,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    logger.info("Feature candidates written to %s", output_path)
    return result


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(description="Discover candidate Click features.")
    parser.add_argument(
        "--output", type=Path, default=Path("data/feature_candidates.json")
    )
    args = parser.parse_args()
    result = discover_features(output_path=args.output)
    print(
        f"Feature discovery complete: {result['summary']['total_candidates']} "
        f"candidates -> {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
