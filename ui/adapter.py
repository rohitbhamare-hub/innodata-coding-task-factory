"""Adapter layer connecting the Streamlit testing dashboard to the existing pipeline."""

from __future__ import annotations

import contextlib
import io
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from main import DEFAULT_BASELINE_COMMIT, run_pipeline, verify_baseline
from src.phase2.pipeline import run_specs_stage, run_validation_stage

HARBOR_TASKS: dict[str, str] = {
    "FEAT-001": "harbor_tasks/feat-001-choice-suggestions",
    "FEAT-002": "harbor_tasks/feat-002-group-aliases",
    "FEAT-003": "harbor_tasks/feat-003-progressbar-rate",
    "FEAT-004": "harbor_tasks/feat-004",
    "FEAT-005": "harbor_tasks/feat-005-new-feature",
}

ALL_TASK_IDS: list[str] = ["FEAT-001", "FEAT-002", "FEAT-003", "FEAT-004", "FEAT-005"]

PIPELINE_OUTPUT_FILES: list[str] = [
    "repository_analysis.json",
    "dependency_graph.json",
    "test_analysis.json",
    "coverage_analysis.json",
    "git_history.json",
    "feature_candidates.json",
    "approved_features.json",
    "duplicate_analysis.json",
]


def check_repository_status(
    repo_root: str | Path,
    expected_commit: str = DEFAULT_BASELINE_COMMIT,
) -> dict[str, Any]:
    """Inspect repository existence, structure, and verify_baseline() status."""
    path = Path(repo_root)
    resolved = path.resolve()
    exists = path.is_dir()
    is_git = (path / ".git").exists() if exists else False
    has_src = (path / "src").is_dir() if exists else False
    has_tests = (path / "tests").is_dir() if exists else False

    actual_commit: str | None = None
    describe: str | None = None
    if exists and is_git:
        proc = subprocess.run(
            ["git", "-C", str(resolved), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            shell=False,
        )
        if proc.returncode == 0:
            actual_commit = proc.stdout.strip()
        desc_proc = subprocess.run(
            ["git", "-C", str(resolved), "describe", "--tags", "--always"],
            capture_output=True,
            text=True,
            shell=False,
        )
        if desc_proc.returncode == 0:
            describe = desc_proc.stdout.strip()

    expected_clean = expected_commit.strip() if expected_commit else None
    verified = False
    error: str | None = None
    try:
        info = verify_baseline(repo_root=path, expected_commit=expected_clean)
        verified = True
        actual_commit = info.get("commit", actual_commit)
        describe = info.get("describe", describe)
    except Exception as exc:
        error = str(exc)

    commit_match = bool(
        actual_commit and expected_clean and actual_commit == expected_clean
    ) if expected_clean else bool(actual_commit)

    return {
        "verified": verified,
        "repo_path": str(path),
        "resolved_path": str(resolved),
        "exists": exists,
        "is_git": is_git,
        "has_src": has_src,
        "has_tests": has_tests,
        "actual_commit": actual_commit,
        "expected_commit": expected_clean or "",
        "commit_match": commit_match,
        "describe": describe,
        "error": error,
    }


def run_project_tests(python_executable: str | None = None) -> dict[str, Any]:
    """Run the project-level pytest suite using subprocess with an argument list."""
    py = python_executable or sys.executable
    cmd = [py, "-m", "pytest", "-q"]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        shell=False,
    )
    combined = "\n".join(part for part in (proc.stdout, proc.stderr) if part).strip()
    return {
        "command": " ".join(cmd),
        "args": cmd,
        "returncode": proc.returncode,
        "passed": proc.returncode == 0,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "output": combined,
    }


def list_existing_data_files(data_dir: str | Path) -> list[str]:
    """Return names of existing JSON/log files in data_dir."""
    d = Path(data_dir)
    if not d.is_dir():
        return []
    return sorted(p.name for p in d.iterdir() if p.is_file())


def summarize_data_outputs(data_dir: str | Path) -> dict[str, Any]:
    """Read summary metrics from existing JSON artifacts in data_dir."""
    d = Path(data_dir)
    summary: dict[str, Any] = {"files": {}}

    def _read_json(name: str) -> dict[str, Any] | None:
        p = d / name
        if p.is_file():
            summary["files"][name] = str(p)
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                return None
        return None

    ast_data = _read_json("repository_analysis.json")
    if ast_data:
        s = ast_data.get("summary", {})
        summary["parsed_files"] = f"{s.get('parsed_ok', 0)}/{s.get('total_files', 0)}"
        summary["classes"] = s.get("total_classes", 0)
        summary["functions"] = s.get("total_top_level_functions", 0)

    dep_data = _read_json("dependency_graph.json")
    if dep_data:
        s = dep_data.get("summary", {})
        summary["internal_modules"] = s.get("internal_module_count", 0)
        summary["internal_edges"] = s.get("internal_edge_count", 0)

    test_data = _read_json("test_analysis.json")
    if test_data:
        s = test_data.get("summary", {})
        summary["test_files"] = s.get("total_test_files", 0)
        summary["test_functions"] = s.get("total_test_functions", 0)

    cov_data = _read_json("coverage_analysis.json")
    if cov_data:
        s = cov_data.get("summary", {})
        summary["coverage_percent"] = s.get("overall_percent_covered")

    git_data = _read_json("git_history.json")
    if git_data:
        s = git_data.get("summary", {})
        summary["commits_inspected"] = s.get("commits_inspected", 0)
        summary["active_source_modules"] = s.get("active_source_modules", 0)

    cand_data = _read_json("feature_candidates.json")
    if cand_data:
        summary["discovered_candidates"] = cand_data.get("summary", {}).get(
            "total_candidates", 0
        )

    app_data = _read_json("approved_features.json")
    if app_data:
        s = app_data.get("summary", {})
        summary["approved_features"] = s.get("approved_count", 0)
        summary["duplicates_removed"] = s.get("duplicates_removed_count", 0)
        summary["final_unique_features"] = s.get("final_unique_approved_count", 0)
        summary["final_feature_list"] = [
            {
                "candidate_id": f.get("candidate_id"),
                "feature_title": f.get("feature_title"),
                "feasibility_score": f.get("feasibility_score"),
            }
            for f in app_data.get("final_approved_features", [])
        ]

    _read_json("duplicate_analysis.json")
    return summary


def run_repository_analysis(
    repo_root: str | Path,
    data_dir: str | Path,
    expected_commit: str | None = DEFAULT_BASELINE_COMMIT,
    skip_coverage: bool = False,
) -> dict[str, Any]:
    """Run main.run_pipeline() and capture stdout/stderr without modifying main.py."""
    stdout_buf = io.StringIO()
    stderr_buf = io.StringIO()
    expected = expected_commit.strip() if expected_commit else None
    try:
        with contextlib.redirect_stdout(stdout_buf), contextlib.redirect_stderr(stderr_buf):
            run_pipeline(
                repo_root=Path(repo_root),
                data_dir=Path(data_dir),
                expected_commit=expected,
                skip_coverage=skip_coverage,
            )
        return {
            "success": True,
            "stdout": stdout_buf.getvalue(),
            "stderr": stderr_buf.getvalue(),
            "summary": summarize_data_outputs(data_dir),
            "error": None,
        }
    except Exception as exc:
        return {
            "success": False,
            "stdout": stdout_buf.getvalue(),
            "stderr": stderr_buf.getvalue(),
            "summary": None,
            "error": str(exc),
        }


def generate_task_specifications(
    repo_root: str | Path,
    data_dir: str | Path,
    tasks_root: str | Path = "tasks",
) -> dict[str, Any]:
    """Run src.phase2.pipeline.run_specs_stage() with graceful error handling."""
    try:
        res = run_specs_stage(
            repo_root=Path(repo_root),
            data_dir=Path(data_dir),
            tasks_root=Path(tasks_root),
        )
        return {"success": True, "result": res, "error": None}
    except Exception as exc:
        return {"success": False, "result": None, "error": str(exc)}


def run_phase2_validation(
    task_ids: list[str],
    repo_root: str | Path,
    data_dir: str | Path,
    tasks_root: str | Path = "tasks",
    worktrees_root: str | Path = ".worktrees",
    run_full_baseline_check: bool = True,
) -> dict[str, Any]:
    """Run src.phase2.pipeline.run_validation_stage() for selected tasks."""
    if not task_ids:
        return {"success": False, "result": None, "error": "Select at least one task ID."}
    try:
        res = run_validation_stage(
            task_ids=list(task_ids),
            repo_root=Path(repo_root),
            data_dir=Path(data_dir),
            tasks_root=Path(tasks_root),
            worktrees_root=Path(worktrees_root),
            run_full_baseline_check=run_full_baseline_check,
        )
        return {"success": True, "result": res, "error": None}
    except Exception as exc:
        return {"success": False, "result": None, "error": str(exc)}


def resolve_harbor_executable() -> str | None:
    """Locate the harbor CLI binary in PATH or the active Python environment."""
    found = shutil.which("harbor")
    if found:
        return found
    candidate = Path(sys.executable).parent / "harbor"
    if candidate.is_file():
        return str(candidate)
    return None


def check_harbor_prerequisites(task_path: str | Path) -> dict[str, Any]:
    """Verify harbor CLI, Docker daemon accessibility, task directory, and task.toml."""
    harbor_bin = resolve_harbor_executable()
    docker_bin = shutil.which("docker")
    docker_ok = False
    docker_msg = "Docker CLI not found on PATH."
    if docker_bin:
        proc = subprocess.run(
            [docker_bin, "info"],
            capture_output=True,
            text=True,
            shell=False,
        )
        docker_ok = proc.returncode == 0
        docker_msg = "Docker daemon accessible." if docker_ok else (
            proc.stderr.strip() or proc.stdout.strip() or "Docker daemon not accessible."
        )

    tp = Path(task_path)
    task_exists = tp.is_dir()
    toml_exists = (tp / "task.toml").is_file() if task_exists else False

    ready = bool(harbor_bin and docker_ok and task_exists and toml_exists)
    return {
        "ready": ready,
        "harbor_bin": harbor_bin,
        "harbor_installed": harbor_bin is not None,
        "docker_accessible": docker_ok,
        "docker_message": docker_msg,
        "task_exists": task_exists,
        "task_toml_exists": toml_exists,
        "task_path": str(tp),
    }


def run_harbor_validation(
    task_id: str,
    task_path: str | Path,
    agent: str,
    results_root: str | Path = "results/ui-runs",
) -> dict[str, Any]:
    """Execute a single Harbor run with unique output directory and shell=False."""
    prereq = check_harbor_prerequisites(task_path)
    if not prereq["ready"]:
        return {
            "success": False,
            "returncode": -1,
            "command": "",
            "results_dir": "",
            "stdout": "",
            "stderr": "",
            "error": "Harbor prerequisites not met.",
            "prerequisites": prereq,
        }

    agent_norm = agent.lower()
    if agent_norm not in ("nop", "oracle"):
        return {
            "success": False,
            "returncode": -1,
            "command": "",
            "results_dir": "",
            "stdout": "",
            "stderr": "",
            "error": f"Unsupported agent: {agent}",
            "prerequisites": prereq,
        }

    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    unique_dir = Path(results_root) / f"{task_id.lower()}-{agent_norm}-{ts}"
    unique_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        prereq["harbor_bin"],
        "run",
        "-p",
        str(task_path),
        "-a",
        agent_norm,
        "-k",
        "1",
        "-o",
        str(unique_dir),
        "--no-delete",
        "-y",
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        shell=False,
    )
    return {
        "success": proc.returncode == 0,
        "returncode": proc.returncode,
        "command": " ".join(cmd),
        "results_dir": str(unique_dir),
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "error": None if proc.returncode == 0 else f"Harbor exited with code {proc.returncode}",
        "prerequisites": prereq,
    }


def _infer_task_id_and_agent(path_str: str, job_data: dict[str, Any] | None = None) -> tuple[str, str]:
    """Extract FEAT-00X and agent name from path or job result metadata."""
    upper = path_str.upper()
    task_id = "UNKNOWN"
    for tid in ALL_TASK_IDS:
        if tid in upper:
            task_id = tid
            break

    agent = "UNKNOWN"
    if job_data:
        evals = job_data.get("stats", {}).get("evals", {})
        for key in evals:
            low = key.lower()
            if "oracle" in low:
                agent = "ORACLE"
                break
            if "nop" in low:
                agent = "NOP"
                break
    if agent == "UNKNOWN":
        low_path = path_str.lower()
        if "oracle" in low_path:
            agent = "ORACLE"
        elif "nop" in low_path:
            agent = "NOP"
    return task_id, agent


def _parse_verifier_stdout(stdout_path: Path) -> dict[str, Any]:
    """Parse feature and regression test summaries from verifier/test-stdout.txt."""
    if not stdout_path.is_file():
        return {
            "has_log": False,
            "feature_result": "Not Run",
            "regression_result": "Not Run",
            "feature_verified": False,
            "regression_verified": False,
        }

    text = stdout_path.read_text(encoding="utf-8", errors="replace")
    if "=== REGRESSION TESTS ===" in text:
        feat_sec, _, reg_sec = text.partition("=== REGRESSION TESTS ===")
        feat_lines = [
            l.strip("= ").strip()
            for l in feat_sec.splitlines()
            if re.search(r"\b(passed|failed|error)\b", l) and "===" in l
        ]
        reg_lines = [
            l.strip("= ").strip()
            for l in reg_sec.splitlines()
            if re.search(r"\b(passed|failed|error)\b", l) and "===" in l
        ]
        feature_result = feat_lines[-1] if feat_lines else "Present (unparsed)"
        regression_result = reg_lines[-1] if reg_lines else "Not Run"

        reg_status_match = re.search(r"REGRESSION_STATUS=(\d+)", reg_sec)
        feat_status_match = re.search(r"FEATURE_STATUS=(\d+)", reg_sec)
        regression_verified = (
            reg_status_match.group(1) == "0"
            if reg_status_match
            else ("passed" in regression_result and "failed" not in regression_result)
        )
        feature_verified = (
            feat_status_match is not None
            or ("passed" in feature_result or "failed" in feature_result)
        )
        return {
            "has_log": True,
            "feature_result": feature_result,
            "regression_result": regression_result,
            "feature_verified": feature_verified,
            "regression_verified": regression_verified,
        }

    # Older logs without section headers
    summary_lines = [
        l.strip("= ").strip()
        for l in text.splitlines()
        if re.search(r"\b(passed|failed|error)\b", l) and "===" in l
    ]
    is_feat_005 = "test_feat_005_feature.py" in text
    if is_feat_005 and len(summary_lines) >= 2:
        return {
            "has_log": True,
            "feature_result": summary_lines[0],
            "regression_result": summary_lines[1],
            "feature_verified": True,
            "regression_verified": "passed" in summary_lines[1] and "failed" not in summary_lines[1],
        }
    return {
        "has_log": True,
        "feature_result": summary_lines[-1] if summary_lines else "Present (unparsed)",
        "regression_result": "Not Run",
        "feature_verified": bool(summary_lines),
        "regression_verified": False,
    }


def load_harbor_results(results_root: str | Path = "results") -> list[dict[str, Any]]:
    """Scan results_root for Harbor job and trial result.json files."""
    root = Path(results_root)
    if not root.is_dir():
        return []

    rows: list[dict[str, Any]] = []
    for result_file in sorted(root.rglob("result.json")):
        try:
            data = json.loads(result_file.read_text(encoding="utf-8"))
        except Exception:
            continue

        # Process job-level result.json files and link their trial verifier logs
        if "stats" not in data:
            continue

        task_id, agent = _infer_task_id_and_agent(str(result_file), data)
        evals = data.get("stats", {}).get("evals", {})
        reward_val: float | None = None
        completed = 0
        errored = 0
        exceptions: list[str] = []

        for eval_entry in evals.values():
            metrics = eval_entry.get("metrics", [])
            if metrics and isinstance(metrics[0], dict) and "mean" in metrics[0]:
                reward_val = metrics[0]["mean"]
            completed += eval_entry.get("n_trials", data.get("n_total_trials", 0))
            errored += eval_entry.get("n_errors", 0)
            exc_stats = eval_entry.get("exception_stats", {}) or {}
            exceptions.extend(exc_stats.keys())

        if data.get("n_errors"):
            errored = max(errored, int(data["n_errors"]))

        # Find trial verifier/test-stdout.txt inside this job folder
        job_dir = result_file.parent
        stdout_files = sorted(job_dir.glob("*/verifier/test-stdout.txt"))
        verifier_info = (
            _parse_verifier_stdout(stdout_files[0])
            if stdout_files
            else {
                "has_log": False,
                "feature_result": "Not Run",
                "regression_result": "Not Run",
                "feature_verified": False,
                "regression_verified": False,
            }
        )

        env_error = errored > 0 or bool(exceptions)
        reward_verified = (reward_val is not None) and not env_error

        rows.append(
            {
                "task_id": task_id,
                "agent": agent,
                "reward": reward_val if reward_val is not None else "Not Run",
                "completed_trials": completed,
                "errored_trials": errored,
                "feature_result": verifier_info["feature_result"],
                "regression_result": verifier_info["regression_result"],
                "exceptions": ", ".join(exceptions) if exceptions else "0",
                "reward_verified": reward_verified,
                "feature_verified": verifier_info["feature_verified"],
                "regression_verified": verifier_info["regression_verified"],
                "environment_error": env_error,
                "result_path": str(result_file),
            }
        )

    return rows
