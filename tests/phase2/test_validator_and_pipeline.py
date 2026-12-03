"""Tests for src/phase2/validator.py and src/phase2/feature_test_generator.py."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from src.phase2.feature_test_generator import export_tests_patch, render_feature_test_skeleton
from src.phase2.patch_manager import export_patch
from src.phase2.validator import parse_pytest_summary, validate_feature_task
from src.phase2.worktree_manager import isolated_worktree


def _git(repo: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(repo), *args],
        text=True,
    ).strip()


def test_parse_pytest_summary() -> None:
    counts = parse_pytest_summary("2350 passed, 108 skipped, 31000 deselected, 1 xfailed in 6.20s")
    assert counts == {"passed": 2350, "skipped": 108, "deselected": 31000, "xfailed": 1}


def test_render_feature_test_skeleton() -> None:
    spec = json.loads(Path("tasks/FEAT-001/task_spec.json").read_text(encoding="utf-8"))
    content = render_feature_test_skeleton(spec)
    assert "[REQ-001-1]" in content
    assert "[REQ-001-6]" in content


def test_end_to_end_validator_on_synthetic_repo(tmp_path: Path) -> None:
    # Build a synthetic git repository resembling Click's layout
    repo = tmp_path / "mini_repo"
    (repo / "src" / "mini").mkdir(parents=True)
    (repo / "tests").mkdir(parents=True)
    (repo / "src" / "mini" / "__init__.py").write_text(
        "def greet(name: str) -> str:\n    return f'hello {name}'\n",
        encoding="utf-8",
    )
    (repo / "tests" / "test_base.py").write_text(
        "from mini import greet\n\ndef test_base():\n    assert greet('world') == 'hello world'\n",
        encoding="utf-8",
    )

    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "baseline")
    baseline_commit = _git(repo, "rev-parse", "HEAD")

    tasks_root = tmp_path / "tasks"
    task_dir = tasks_root / "FEAT-900"
    (task_dir / "tests").mkdir(parents=True)

    spec = {
        "schema_version": "1.0",
        "task_id": "FEAT-900",
        "title": "Add excited option to greet",
        "baseline": {"repository": "mini", "version": "0.1", "commit": baseline_commit},
        "scope": {"upstream_regression_tests": ["tests/test_base.py::test_base"]},
        "requirements": [
            {
                "id": "REQ-900-1",
                "summary": "Support excited=True.",
                "acceptance_criteria": ["Appends ! when excited=True."],
                "target_symbols": ["mini.greet"],
            }
        ],
    }
    (task_dir / "task_spec.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")

    feature_test = task_dir / "tests" / "test_feat_900_feature.py"
    feature_test.write_text(
        '''from mini import greet

def test_excited():
    """[REQ-900-1] Test excited=True."""
    assert greet("world", excited=True) == "hello world!"
''',
        encoding="utf-8",
    )

    decision_entry = {
        "feature_test_file": str(feature_test),
        "worktree_test_relpath": "tests/test_feat_900_feature.py",
        "upstream_regression_tests": ["tests/test_base.py::test_base"],
        "requirements": [
            {"id": "REQ-900-1", "regression_tests": ["tests/test_base.py::test_base"]}
        ],
    }

    export_tests_patch(
        repo_root=repo,
        worktree_path=tmp_path / "wt_tests",
        feature_test_file=feature_test,
        worktree_test_relpath="tests/test_feat_900_feature.py",
        output_patch=task_dir / "tests.patch",
        commit=baseline_commit,
    )

    with isolated_worktree(repo, tmp_path / "wt_ref", commit=baseline_commit) as wt_ref:
        (wt_ref / "src" / "mini" / "__init__.py").write_text(
            "def greet(name: str, excited: bool = False) -> str:\n"
            "    suffix = '!' if excited else ''\n"
            "    return f'hello {name}{suffix}'\n",
            encoding="utf-8",
        )
        export_patch(wt_ref, task_dir / "reference_solution.patch", pathspecs=["src"])

    report = validate_feature_task(
        task_id="FEAT-900",
        decision_entry=decision_entry,
        repo_root=repo,
        tasks_root=tasks_root,
        worktrees_root=tmp_path / "worktrees",
        commit=baseline_commit,
        run_full_baseline_check=True,
        python_executable=Path(sys.executable),
    )

    assert report["overall_status"] == "PASSED"
    assert report["checks"]["red_feature_tests_failed"] is True
    assert report["checks"]["red_upstream_regression_passed"] is True
    assert report["checks"]["green_feature_tests_passed"] is True
    assert report["checks"]["green_full_suite_passed"] is True
    assert (task_dir / "requirement_test_map.json").is_file()
    assert (task_dir / "validation_report.json").is_file()
