"""Main pipeline controller for Repository Intelligence & Feature Discovery (Phase 14)."""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
from pathlib import Path
from typing import Any

from src.ast_analyzer import run_ast_analysis
from src.coverage_analyzer import run_coverage_analysis
from src.dependency_graph import run_dependency_graph
from src.duplicate_detector import run_duplicate_detection
from src.feasibility import filter_feasible_features
from src.feature_discovery import discover_features
from src.git_history import run_git_history_analysis
from src.test_analyzer import run_test_analysis

logger = logging.getLogger(__name__)

DEFAULT_BASELINE_COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"


def verify_baseline(
    repo_root: Path,
    expected_commit: str | None = DEFAULT_BASELINE_COMMIT,
) -> dict[str, str]:
    """Verify the target repository exists and matches the expected baseline commit."""
    repo_root = repo_root.resolve()
    if not repo_root.is_dir():
        raise FileNotFoundError(f"Target repository directory not found: {repo_root}")
    if not (repo_root / ".git").exists():
        raise FileNotFoundError(f"Target directory is not a Git repository: {repo_root}")
    if not (repo_root / "src").is_dir() or not (repo_root / "tests").is_dir():
        raise FileNotFoundError(
            f"Target repository missing expected src/ or tests/ directory: {repo_root}"
        )

    commit = subprocess.check_output(
        ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
        text=True,
    ).strip()
    tag = subprocess.check_output(
        ["git", "-C", str(repo_root), "describe", "--tags", "--always"],
        text=True,
    ).strip()

    if expected_commit and commit != expected_commit:
        raise RuntimeError(
            f"Baseline commit mismatch: expected {expected_commit}, found {commit}"
        )

    return {"commit": commit, "describe": tag, "repo_root": str(repo_root)}


def finalize_approved_features(
    approved_path: Path,
    duplicate_path: Path,
) -> dict[str, Any]:
    """Update approved_features.json with final deduplicated features for team handoff."""
    approved_data = json.loads(approved_path.read_text(encoding="utf-8"))
    dup_data = json.loads(duplicate_path.read_text(encoding="utf-8"))

    final_features = dup_data.get("retained_candidates", [])
    for feat in final_features:
        if "suggested_test_approach" not in feat:
            mods = ", ".join(feat.get("affected_modules", []))
            funcs = ", ".join(feat.get("related_functions", []))
            feat["suggested_test_approach"] = (
                f"Add pytest unit tests covering {funcs} in {mods} using "
                "CliRunner/ParamType assertions against both default and new options."
            )

    approved_data["final_approved_features"] = final_features
    approved_data["removed_duplicates"] = dup_data.get("removed_duplicates", [])
    approved_data["summary"]["final_unique_approved_count"] = len(final_features)
    approved_data["summary"]["duplicates_removed_count"] = len(
        dup_data.get("removed_duplicates", [])
    )

    approved_path.write_text(json.dumps(approved_data, indent=2), encoding="utf-8")
    return approved_data


def run_pipeline(
    repo_root: Path = Path("repository/click"),
    data_dir: Path = Path("data"),
    expected_commit: str | None = DEFAULT_BASELINE_COMMIT,
    skip_coverage: bool = False,
) -> dict[str, Any]:
    """Execute Phases 6-13 in sequence and produce final approved features."""
    data_dir.mkdir(parents=True, exist_ok=True)

    ast_path = data_dir / "repository_analysis.json"
    dep_path = data_dir / "dependency_graph.json"
    test_path = data_dir / "test_analysis.json"
    cov_path = data_dir / "coverage_analysis.json"
    cov_log_path = data_dir / "coverage_pytest_log.txt"
    git_path = data_dir / "git_history.json"
    cand_path = data_dir / "feature_candidates.json"
    approved_path = data_dir / "approved_features.json"
    dup_path = data_dir / "duplicate_analysis.json"

    print("[1/10] Verifying repository and baseline commit...")
    baseline = verify_baseline(repo_root=repo_root, expected_commit=expected_commit)
    print(f"       Verified {repo_root} at {baseline['commit'][:10]} ({baseline['describe']})")

    print("[2/10] Running AST analysis...")
    ast_res = run_ast_analysis(repo_root=repo_root, output_path=ast_path, source_subdir="src")
    print(
        f"       Parsed {ast_res['summary']['parsed_ok']}/{ast_res['summary']['total_files']} files, "
        f"{ast_res['summary']['total_classes']} classes, "
        f"{ast_res['summary']['total_top_level_functions']} top-level functions"
    )

    print("[3/10] Building dependency graph...")
    dep_res = run_dependency_graph(analysis_path=ast_path, output_path=dep_path)
    print(
        f"       {dep_res['summary']['internal_module_count']} internal modules, "
        f"{dep_res['summary']['internal_edge_count']} internal edges, "
        f"{dep_res['summary']['external_dependency_count']} external deps"
    )

    print("[4/10] Analyzing test suite...")
    test_res = run_test_analysis(
        repo_root=repo_root, analysis_path=ast_path, output_path=test_path
    )
    print(
        f"       {test_res['summary']['total_test_files']} test files, "
        f"{test_res['summary']['total_test_functions']} test functions"
    )

    if skip_coverage and cov_path.is_file():
        print("[5/10] Reusing existing coverage analysis (--skip-coverage)...")
        cov_res = json.loads(cov_path.read_text(encoding="utf-8"))
    else:
        print("[5/10] Running pytest coverage analysis (this may take a few seconds)...")
        cov_res = run_coverage_analysis(
            repo_root=repo_root, output_path=cov_path, log_path=cov_log_path
        )
    print(
        f"       Overall coverage: {cov_res['summary']['overall_percent_covered']}% "
        f"(pytest_exit_code={cov_res['pytest_exit_code']})"
    )

    print("[6/10] Analyzing read-only Git history...")
    git_res = run_git_history_analysis(repo_root=repo_root, output_path=git_path)
    print(
        f"       Inspected {git_res['summary']['commits_inspected']} commits across "
        f"{git_res['summary']['active_source_modules']} Click modules"
    )

    print("[7/10] Discovering feature candidates...")
    cand_res = discover_features(
        ast_path=ast_path,
        dep_path=dep_path,
        test_path=test_path,
        cov_path=cov_path,
        git_path=git_path,
        output_path=cand_path,
    )
    print(f"       Generated {cand_res['summary']['total_candidates']} feature candidates")

    print("[8/10] Filtering candidates for feasibility...")
    feas_res = filter_feasible_features(
        candidates_path=cand_path, ast_path=ast_path, output_path=approved_path
    )
    print(
        f"       Approved: {feas_res['summary']['approved_count']}, "
        f"Rejected: {feas_res['summary']['rejected_count']}"
    )

    print("[9/10] Detecting duplicate/overlapping candidates...")
    dup_res = run_duplicate_detection(approved_path=approved_path, output_path=dup_path)
    print(
        f"       Retained {dup_res['summary']['retained_unique_candidates']} unique, "
        f"removed {dup_res['summary']['duplicates_removed']} duplicate(s)"
    )

    print("[10/10] Finalizing approved features for team handoff...")
    final_res = finalize_approved_features(
        approved_path=approved_path, duplicate_path=dup_path
    )
    final_list = final_res["final_approved_features"]

    print("\n=== PIPELINE SUMMARY ===")
    print(f"Baseline: {baseline['commit']} ({baseline['describe']})")
    print(f"Final unique approved features: {len(final_list)}")
    for idx, feat in enumerate(final_list, start=1):
        print(
            f"  {idx}. [{feat['candidate_id']}] {feat['feature_title']} "
            f"(score={feat['feasibility_score']}, modules={', '.join(feat['affected_modules'])})"
        )
    print(f"Outputs saved to: {data_dir.resolve()}")

    return final_res


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(
        description="Innodata Coding Task Factory - Repository Intelligence Pipeline"
    )
    parser.add_argument(
        "--repo",
        type=Path,
        default=Path("repository/click"),
        help="Path to target repository (default: repository/click).",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data"),
        help="Directory for JSON pipeline outputs (default: data).",
    )
    parser.add_argument(
        "--expected-commit",
        type=str,
        default=DEFAULT_BASELINE_COMMIT,
        help="Expected baseline Git commit hash (pass '' to skip strict match).",
    )
    parser.add_argument(
        "--skip-coverage",
        action="store_true",
        help="Reuse existing data/coverage_analysis.json instead of re-running pytest-cov.",
    )
    args = parser.parse_args()
    expected = args.expected_commit if args.expected_commit else None

    try:
        run_pipeline(
            repo_root=args.repo,
            data_dir=args.data_dir,
            expected_commit=expected,
            skip_coverage=args.skip_coverage,
        )
    except Exception as exc:
        print(f"ERROR: Pipeline failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
