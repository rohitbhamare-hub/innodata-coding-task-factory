"""Read-only Git history analyzer for the target repository (Phase 10)."""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
from collections import defaultdict
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def _run_git(repo_root: Path, args: list[str]) -> str:
    """Execute a read-only git command and return stdout."""
    proc = subprocess.run(
        ["git", "-C", str(repo_root), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout


def _file_to_module(file_path: str) -> str | None:
    """Map a src/click/... path to a dotted Click module name if applicable."""
    p = Path(file_path)
    parts = list(p.with_suffix("").parts)
    if len(parts) >= 2 and parts[0] == "src" and parts[1] == "click" and p.suffix == ".py":
        mod_parts = parts[1:]
        if mod_parts[-1] == "__init__":
            mod_parts = mod_parts[:-1]
        return ".".join(mod_parts)
    return None


def analyze_git_history(
    repo_root: Path = Path("repository/click"),
    max_commits: int = 200,
    recent_limit: int = 25,
) -> dict[str, Any]:
    """Analyze read-only Git history of repo_root."""
    repo_root = repo_root.resolve()
    if not (repo_root / ".git").exists():
        raise FileNotFoundError(f"Git repository not found at: {repo_root}")

    head_commit = _run_git(repo_root, ["rev-parse", "HEAD"]).strip()
    head_tag = _run_git(repo_root, ["describe", "--tags", "--always"]).strip()
    head_date = _run_git(repo_root, ["show", "-s", "--format=%cI", "HEAD"]).strip()

    # Parse recent commits with numstat for churn and frequency
    log_output = _run_git(
        repo_root,
        [
            "log",
            f"-n{max_commits}",
            "--no-merges",
            "--numstat",
            "--format=__COMMIT__%H%x1f%h%x1f%an%x1f%cI%x1f%s",
        ],
    )

    commits: list[dict[str, Any]] = []
    file_stats: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"commits": 0, "insertions": 0, "deletions": 0, "total_churn": 0}
    )

    current_commit: dict[str, Any] | None = None
    for line in log_output.splitlines():
        if line.startswith("__COMMIT__"):
            if current_commit is not None:
                commits.append(current_commit)
            parts = line[len("__COMMIT__") :].split("\x1f")
            current_commit = {
                "hash": parts[0],
                "short_hash": parts[1],
                "author": parts[2],
                "date": parts[3],
                "subject": parts[4],
                "files_changed": [],
            }
        elif line.strip() and current_commit is not None:
            cols = line.split("\t")
            if len(cols) == 3:
                ins_str, del_str, fp = cols
                ins = int(ins_str) if ins_str.isdigit() else 0
                dels = int(del_str) if del_str.isdigit() else 0
                current_commit["files_changed"].append(fp)
                stats = file_stats[fp]
                stats["commits"] += 1
                stats["insertions"] += ins
                stats["deletions"] += dels
                stats["total_churn"] += ins + dels

    if current_commit is not None:
        commits.append(current_commit)

    frequently_modified_files = sorted(
        (
            {
                "file_path": fp,
                "commit_count": st["commits"],
                "insertions": st["insertions"],
                "deletions": st["deletions"],
                "total_churn": st["total_churn"],
            }
            for fp, st in file_stats.items()
        ),
        key=lambda x: (-x["commit_count"], -x["total_churn"], x["file_path"]),
    )

    high_churn_files = sorted(
        frequently_modified_files,
        key=lambda x: (-x["total_churn"], -x["commit_count"], x["file_path"]),
    )

    module_activity: dict[str, dict[str, Any]] = {}
    for item in frequently_modified_files:
        mod = _file_to_module(item["file_path"])
        if mod:
            module_activity[mod] = {
                "module_name": mod,
                "file_path": item["file_path"],
                "commit_count": item["commit_count"],
                "insertions": item["insertions"],
                "deletions": item["deletions"],
                "total_churn": item["total_churn"],
            }

    frequently_changed_modules = sorted(
        module_activity.values(),
        key=lambda x: (-x["commit_count"], -x["total_churn"], x["module_name"]),
    )

    recent_commits = [
        {
            "hash": c["hash"],
            "short_hash": c["short_hash"],
            "author": c["author"],
            "date": c["date"],
            "subject": c["subject"],
            "files_changed_count": len(c["files_changed"]),
        }
        for c in commits[:recent_limit]
    ]

    return {
        "repository_root": repo_root.name,
        "analyzed_commit": {
            "hash": head_commit,
            "describe": head_tag,
            "commit_date": head_date,
        },
        "commits_inspected": len(commits),
        "summary": {
            "commits_inspected": len(commits),
            "unique_files_changed": len(file_stats),
            "active_source_modules": len(frequently_changed_modules),
        },
        "frequently_changed_modules": frequently_changed_modules,
        "frequently_modified_files": frequently_modified_files[:30],
        "high_churn_files": high_churn_files[:30],
        "recent_commits": recent_commits,
    }


def run_git_history_analysis(
    repo_root: Path = Path("repository/click"),
    output_path: Path = Path("data/git_history.json"),
    max_commits: int = 200,
) -> dict[str, Any]:
    """Run read-only Git history analysis and write JSON output."""
    result = analyze_git_history(repo_root=repo_root, max_commits=max_commits)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    logger.info("Git history analysis written to %s", output_path)
    return result


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(description="Analyze read-only Git history.")
    parser.add_argument("--repo", type=Path, default=Path("repository/click"))
    parser.add_argument(
        "--output", type=Path, default=Path("data/git_history.json")
    )
    parser.add_argument("--max-commits", type=int, default=200)
    args = parser.parse_args()

    result = run_git_history_analysis(
        repo_root=args.repo,
        output_path=args.output,
        max_commits=args.max_commits,
    )
    c = result["analyzed_commit"]
    s = result["summary"]
    print(
        f"Git history complete: commit {c['hash'][:10]} ({c['describe']}), "
        f"{s['commits_inspected']} commits inspected, "
        f"{s['active_source_modules']} active Click modules -> {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
