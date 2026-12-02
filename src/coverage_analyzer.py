"""Coverage analyzer for Click's pytest suite (Phase 9).

Executes pytest with pytest-cov against the unmodified Click repository,
captures terminal output and JSON coverage data, and identifies modules
with comparatively low coverage.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def _path_to_module(rel_path: str) -> str:
    """Convert a relative source path like 'src/click/core.py' to 'click.core'."""
    p = Path(rel_path)
    parts = list(p.with_suffix("").parts)
    if parts and parts[0] == "src":
        parts = parts[1:]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def run_coverage_analysis(
    repo_root: Path = Path("repository/click"),
    output_path: Path = Path("data/coverage_analysis.json"),
    log_path: Path = Path("data/coverage_pytest_log.txt"),
    low_coverage_threshold: float = 85.0,
) -> dict[str, Any]:
    """Run pytest with coverage on repo_root and save structured coverage results."""
    repo_root = repo_root.resolve()
    if not repo_root.is_dir():
        raise FileNotFoundError(f"Repository directory not found: {repo_root}")

    src_dir = repo_root / "src"
    env = os.environ.copy()
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{src_dir}{os.pathsep}{existing_pp}" if existing_pp else str(src_dir)
    )

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        cov_file = tmp_path / ".coverage"
        cov_json = tmp_path / "coverage.json"
        cache_dir = tmp_path / ".pytest_cache"
        env["COVERAGE_FILE"] = str(cov_file)

        cmd = [
            sys.executable,
            "-m",
            "pytest",
            "--cov=click",
            "--cov-report=term-missing",
            f"--cov-report=json:{cov_json}",
            "-o",
            f"cache_dir={cache_dir}",
        ]
        logger.info("Running coverage command in %s", repo_root)
        proc = subprocess.run(
            cmd,
            cwd=str(repo_root),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

        combined_log = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(combined_log, encoding="utf-8")

        if not cov_json.is_file():
            raise RuntimeError(
                f"pytest-cov did not produce coverage JSON (exit code {proc.returncode}). "
                f"See {log_path}."
            )

        raw_cov = json.loads(cov_json.read_text(encoding="utf-8"))

    files_report: list[dict[str, Any]] = []
    for raw_file, info in sorted(raw_cov.get("files", {}).items()):
        rel_path = Path(raw_file).as_posix()
        # Normalize absolute paths if pytest-cov emitted them
        try:
            rel_path = Path(raw_file).resolve().relative_to(repo_root).as_posix()
        except Exception:
            pass

        summary = info.get("summary", {})
        percent = float(summary.get("percent_covered", 0.0))
        missing_lines = info.get("missing_lines", [])
        files_report.append(
            {
                "file_path": rel_path,
                "module_name": _path_to_module(rel_path),
                "num_statements": summary.get("num_statements", 0),
                "covered_lines": summary.get("covered_lines", 0),
                "missing_count": summary.get("missing_lines", len(missing_lines)),
                "percent_covered": round(percent, 2),
                "missing_lines": missing_lines,
            }
        )

    files_report.sort(key=lambda item: (item["percent_covered"], item["file_path"]))
    low_coverage_modules = [
        {
            "module_name": f["module_name"],
            "file_path": f["file_path"],
            "percent_covered": f["percent_covered"],
            "missing_count": f["missing_count"],
        }
        for f in files_report
        if f["percent_covered"] < low_coverage_threshold
    ]

    totals = raw_cov.get("totals", {})
    result = {
        "repository_root": repo_root.name,
        "pytest_exit_code": proc.returncode,
        "pytest_passed": proc.returncode == 0,
        "log_file": log_path.as_posix(),
        "evidence_note": (
            "Coverage percentages and missing lines are supporting evidence only; "
            "uncovered code does not automatically imply a missing feature."
        ),
        "low_coverage_threshold": low_coverage_threshold,
        "summary": {
            "total_files": len(files_report),
            "total_statements": totals.get("num_statements", 0),
            "total_covered_lines": totals.get("covered_lines", 0),
            "total_missing_lines": totals.get("missing_lines", 0),
            "overall_percent_covered": round(
                float(totals.get("percent_covered", 0.0)), 2
            ),
            "low_coverage_module_count": len(low_coverage_modules),
        },
        "low_coverage_modules": low_coverage_modules,
        "files": files_report,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    logger.info("Coverage analysis written to %s", output_path)
    return result


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(description="Run pytest-cov coverage analysis.")
    parser.add_argument("--repo", type=Path, default=Path("repository/click"))
    parser.add_argument(
        "--output", type=Path, default=Path("data/coverage_analysis.json")
    )
    parser.add_argument(
        "--log", type=Path, default=Path("data/coverage_pytest_log.txt")
    )
    parser.add_argument("--threshold", type=float, default=85.0)
    args = parser.parse_args()

    result = run_coverage_analysis(
        repo_root=args.repo,
        output_path=args.output,
        log_path=args.log,
        low_coverage_threshold=args.threshold,
    )
    s = result["summary"]
    print(
        f"Coverage analysis complete: {s['overall_percent_covered']}% overall "
        f"({s['total_files']} files, {s['low_coverage_module_count']} below "
        f"{args.threshold}%), pytest_exit_code={result['pytest_exit_code']} -> {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
