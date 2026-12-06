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

CLICK_REPO_URL = "https://github.com/pallets/click.git"
CLICK_REPO_PATH = "repository/click"
REQUIRED_HARBOR_SPEC = "harbor==0.25.*"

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


def _is_expected_remote(remote_url: str | None, expected_url: str = CLICK_REPO_URL) -> bool:
    """Return True if remote_url matches expected_url or points to pallets/click."""
    if not remote_url:
        return False
    norm = remote_url.strip().rstrip("/")
    exp_norm = expected_url.strip().rstrip("/")
    if norm == exp_norm or norm.removesuffix(".git") == exp_norm.removesuffix(".git"):
        return True
    if "pallets/click" in norm.lower() and "pallets/click" in exp_norm.lower():
        return True
    return False


def check_repository_status(
    repo_root: str | Path,
    expected_commit: str = DEFAULT_BASELINE_COMMIT,
    expected_remote: str = CLICK_REPO_URL,
) -> dict[str, Any]:
    """Inspect repository existence, structure, remote, working tree, and verify_baseline() status."""
    path = Path(repo_root)
    resolved = path.resolve()
    exists = path.is_dir()
    is_git = (path / ".git").exists() if exists else False
    has_src = (path / "src").is_dir() if exists else False
    has_tests = (path / "tests").is_dir() if exists else False

    actual_commit: str | None = None
    describe: str | None = None
    remote_url: str | None = None
    changed_files: list[str] = []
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
        remote_proc = subprocess.run(
            ["git", "-C", str(resolved), "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            shell=False,
        )
        if remote_proc.returncode == 0:
            remote_url = remote_proc.stdout.strip()
        status_proc = subprocess.run(
            ["git", "-C", str(resolved), "status", "--porcelain"],
            capture_output=True,
            text=True,
            shell=False,
        )
        if status_proc.returncode == 0:
            changed_files = [
                line for line in status_proc.stdout.splitlines() if line.strip()
            ]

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
    remote_match = _is_expected_remote(remote_url, expected_remote)
    is_clean = len(changed_files) == 0 if (exists and is_git) else False
    if not (exists and is_git):
        working_tree_status = "N/A"
    elif is_clean:
        working_tree_status = "Clean"
    else:
        working_tree_status = f"Dirty ({len(changed_files)} changed)"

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
        "remote_url": remote_url,
        "remote_match": remote_match,
        "is_clean": is_clean,
        "changed_files": changed_files,
        "working_tree_status": working_tree_status,
        "describe": describe,
        "error": error,
    }


def ensure_click_repository(
    repo_root: str | Path = CLICK_REPO_PATH,
    expected_commit: str = DEFAULT_BASELINE_COMMIT,
    repo_url: str = CLICK_REPO_URL,
    checkout_if_clean: bool = False,
) -> dict[str, Any]:
    """Verify, reuse, or set up the Click repository at the required baseline commit."""
    path = Path(repo_root)
    expected_clean = expected_commit.strip()

    # Case C: Path exists on disk but is not a Git repository
    if path.exists() and (not path.is_dir() or not (path / ".git").exists()):
        status = check_repository_status(path, expected_clean, repo_url)
        return {
            **status,
            "ok": False,
            "status": "not_git",
            "can_checkout": False,
            "message": (
                f"Path '{path}' exists but is not a Git repository. "
                "Inspect or move this directory before retrying."
            ),
            "error": (
                f"Directory '{path}' exists without .git. "
                "It was not deleted or overwritten."
            ),
        }

    # Case B: Repository is missing -> clone full history and checkout baseline commit
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        clone_proc = subprocess.run(
            ["git", "clone", repo_url, str(path)],
            capture_output=True,
            text=True,
            shell=False,
        )
        if clone_proc.returncode != 0:
            err_txt = clone_proc.stderr.strip() or clone_proc.stdout.strip() or "git clone failed."
            status = check_repository_status(path, expected_clean, repo_url)
            return {
                **status,
                "ok": False,
                "status": "clone_failed",
                "can_checkout": False,
                "message": "Failed to clone Click repository.",
                "error": err_txt,
            }

        co_proc = subprocess.run(
            ["git", "-C", str(path), "checkout", expected_clean],
            capture_output=True,
            text=True,
            shell=False,
        )
        if co_proc.returncode != 0:
            err_txt = co_proc.stderr.strip() or co_proc.stdout.strip() or "git checkout failed."
            status = check_repository_status(path, expected_clean, repo_url)
            return {
                **status,
                "ok": False,
                "status": "checkout_failed",
                "can_checkout": False,
                "message": f"Cloned repository but failed to checkout {expected_clean}.",
                "error": err_txt,
            }

        status = check_repository_status(path, expected_clean, repo_url)
        ok = bool(status["verified"] and status["remote_match"])
        return {
            **status,
            "ok": ok,
            "status": "cloned" if ok else "verification_failed",
            "can_checkout": False,
            "message": (
                "Cloned Click repository and verified baseline commit."
                if ok
                else (status["error"] or "Repository verification failed after clone.")
            ),
        }

    # Existing Git repository: inspect status, remote, commit, and working tree
    status = check_repository_status(path, expected_clean, repo_url)

    if not status["remote_match"]:
        return {
            **status,
            "ok": False,
            "status": "wrong_remote",
            "can_checkout": False,
            "message": "Origin remote does not point to the expected Click repository.",
            "error": (
                f"Expected origin remote '{repo_url}', found '{status['remote_url'] or 'none'}'."
            ),
        }

    # Case D: Incorrect commit
    if not status["commit_match"]:
        if not status["is_clean"]:
            return {
                **status,
                "ok": False,
                "status": "dirty_mismatch",
                "can_checkout": False,
                "message": "Commit mismatch with dirty working tree; repository was not modified.",
                "error": (
                    f"Expected commit {expected_clean}, found {status['actual_commit']}. "
                    "Working tree has uncommitted changes."
                ),
            }

        if checkout_if_clean:
            co_proc = subprocess.run(
                ["git", "-C", str(status["resolved_path"]), "checkout", expected_clean],
                capture_output=True,
                text=True,
                shell=False,
            )
            if co_proc.returncode != 0:
                err_txt = co_proc.stderr.strip() or co_proc.stdout.strip() or "git checkout failed."
                return {
                    **status,
                    "ok": False,
                    "status": "checkout_failed",
                    "can_checkout": True,
                    "message": "Failed to checkout expected baseline commit.",
                    "error": err_txt,
                }
            updated = check_repository_status(path, expected_clean, repo_url)
            ok = bool(updated["verified"] and updated["remote_match"])
            return {
                **updated,
                "ok": ok,
                "status": "checked_out" if ok else "verification_failed",
                "can_checkout": False,
                "message": (
                    "Checked out expected baseline commit and verified repository."
                    if ok
                    else (updated["error"] or "Verification failed after checkout.")
                ),
            }

        return {
            **status,
            "ok": False,
            "status": "commit_mismatch",
            "can_checkout": True,
            "message": "Repository commit does not match expected baseline.",
            "error": (
                f"Expected commit {expected_clean}, found {status['actual_commit']}. "
                "Working tree is clean."
            ),
        }

    # Case A: Existing valid clone -> reuse without downloading or cloning
    if status["verified"]:
        return {
            **status,
            "ok": True,
            "status": "reused",
            "can_checkout": False,
            "message": "Existing Click repository verified and reused.",
        }

    return {
        **status,
        "ok": False,
        "status": "verification_failed",
        "can_checkout": False,
        "message": "Repository verification failed.",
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


def resolve_harbor_executable(python_executable: str | None = None) -> str | None:
    """Locate the harbor CLI binary in the active Python environment."""
    py_path = Path(python_executable or sys.executable)
    for name in ("harbor", "harbor.exe"):
        candidate = py_path.parent / name
        if candidate.is_file():
            return str(candidate)
    return None


def _is_compatible_harbor_version(version: str | None) -> bool:
    """Return True if version belongs to the required 0.25.x family."""
    if not version:
        return False
    cleaned = version.strip().lstrip("v")
    match = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", cleaned)
    if not match:
        return False
    return int(match.group(1)) == 0 and int(match.group(2)) == 25


def check_harbor_installation(python_executable: str | None = None) -> dict[str, Any]:
    """Check whether harbor==0.25.* and its CLI are installed in the active Python env."""
    py = str(python_executable or sys.executable)
    harbor_bin = resolve_harbor_executable(py)

    version: str | None = None
    # Query package metadata from the target Python interpreter
    meta_proc = subprocess.run(
        [py, "-c", "import importlib.metadata as m; print(m.version('harbor'))"],
        capture_output=True,
        text=True,
        shell=False,
    )
    if meta_proc.returncode == 0 and meta_proc.stdout.strip():
        version = meta_proc.stdout.strip()
    elif harbor_bin:
        ver_proc = subprocess.run(
            [harbor_bin, "--version"],
            capture_output=True,
            text=True,
            shell=False,
        )
        if ver_proc.returncode == 0:
            raw = (ver_proc.stdout or ver_proc.stderr).strip()
            if raw:
                version = raw.splitlines()[-1].strip()

    installed = bool(harbor_bin and version)
    compatible = installed and _is_compatible_harbor_version(version)

    if compatible:
        status = "ready"
        message = f"Harbor {version} is installed and ready in the active environment."
    elif not harbor_bin and not version:
        status = "missing"
        message = (
            f"Harbor is not installed in {py}. "
            f"Install {REQUIRED_HARBOR_SPEC} to enable Harbor validation."
        )
    elif not harbor_bin:
        status = "missing"
        message = (
            f"Harbor package ({version}) was found, but the harbor CLI binary is missing "
            f"in {Path(py).parent}."
        )
    else:
        status = "incompatible"
        message = (
            f"Incompatible Harbor version {version or 'unknown'} found; "
            f"required {REQUIRED_HARBOR_SPEC}."
        )

    return {
        "status": status,
        "installed": installed,
        "compatible": compatible,
        "version": version,
        "required": REQUIRED_HARBOR_SPEC,
        "harbor_bin": harbor_bin,
        "python_executable": py,
        "message": message,
    }


def install_harbor(python_executable: str | None = None) -> dict[str, Any]:
    """Install harbor==0.25.* into the active Python environment and verify it."""
    py = str(python_executable or sys.executable)
    cmd = [py, "-m", "pip", "install", REQUIRED_HARBOR_SPEC]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        shell=False,
    )
    verification = check_harbor_installation(py)
    success = proc.returncode == 0 and verification["compatible"]
    error = None
    if not success:
        if proc.returncode != 0:
            error = proc.stderr.strip() or proc.stdout.strip() or f"pip exited with code {proc.returncode}"
        else:
            error = verification["message"]

    return {
        "success": success,
        "returncode": proc.returncode,
        "command": " ".join(cmd),
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "verification": verification,
        "error": error,
    }


def check_docker_status() -> dict[str, Any]:
    """Non-destructively check Docker CLI and daemon availability."""
    docker_bin = shutil.which("docker")
    if not docker_bin:
        return {
            "available": False,
            "status": "unavailable",
            "message": "Docker CLI not found on PATH. Install Docker Desktop to run Harbor.",
        }
    try:
        proc = subprocess.run(
            [docker_bin, "info"],
            capture_output=True,
            text=True,
            shell=False,
            timeout=10,
        )
    except subprocess.TimeoutExpired:
        return {
            "available": False,
            "status": "daemon_not_running",
            "message": "Timed out waiting for Docker daemon. Ensure Docker Desktop is running.",
        }

    if proc.returncode == 0:
        return {
            "available": True,
            "status": "available",
            "message": "Docker daemon is running and accessible.",
        }
    detail = proc.stderr.strip() or proc.stdout.strip() or "Docker daemon is not running."
    return {
        "available": False,
        "status": "daemon_not_running",
        "message": detail,
    }


def check_harbor_prerequisites(
    task_path: str | Path,
    repo_root: str | Path = CLICK_REPO_PATH,
    python_executable: str | None = None,
) -> dict[str, Any]:
    """Verify Harbor 0.25.*, Docker daemon, Click repo, task dir, and task.toml."""
    harbor_info = check_harbor_installation(python_executable)
    docker_info = check_docker_status()
    repo_info = check_repository_status(repo_root)

    tp = Path(task_path)
    task_exists = tp.is_dir()
    toml_exists = (tp / "task.toml").is_file() if task_exists else False

    ready = bool(
        harbor_info["compatible"]
        and docker_info["available"]
        and repo_info["verified"]
        and task_exists
        and toml_exists
    )
    return {
        "ready": ready,
        "harbor_bin": harbor_info["harbor_bin"],
        "harbor_installed": harbor_info["compatible"],
        "harbor_status": harbor_info["status"],
        "harbor_version": harbor_info["version"],
        "harbor_message": harbor_info["message"],
        "docker_accessible": docker_info["available"],
        "docker_status": docker_info["status"],
        "docker_message": docker_info["message"],
        "repo_verified": repo_info["verified"],
        "repo_error": repo_info["error"],
        "task_exists": task_exists,
        "task_toml_exists": toml_exists,
        "task_path": str(tp),
    }


def run_harbor_validation(
    task_id: str,
    task_path: str | Path,
    agent: str,
    results_root: str | Path = "results/ui-runs",
    repo_root: str | Path = CLICK_REPO_PATH,
) -> dict[str, Any]:
    """Execute a single Harbor run with unique output directory and shell=False."""
    prereq = check_harbor_prerequisites(task_path, repo_root=repo_root)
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
