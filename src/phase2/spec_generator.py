"""Task specification and PROMPT.md generator for Phase 2."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.phase2.worktree_manager import DEFAULT_BASELINE_COMMIT


def load_phase2_inputs(
    approved_path: Path = Path("data/approved_features.json"),
    decisions_path: Path = Path("data/phase2_decisions.json"),
    ast_path: Path = Path("data/repository_analysis.json"),
    test_path: Path = Path("data/test_analysis.json"),
) -> dict[str, Any]:
    """Load and validate Phase 1 artifacts alongside frozen Phase 2 decisions."""
    for required in (approved_path, decisions_path, ast_path, test_path):
        if not required.is_file():
            raise FileNotFoundError(f"Required input file missing: {required}")

    approved_data = json.loads(approved_path.read_text(encoding="utf-8"))
    decisions_data = json.loads(decisions_path.read_text(encoding="utf-8"))
    ast_data = json.loads(ast_path.read_text(encoding="utf-8"))
    test_data = json.loads(test_path.read_text(encoding="utf-8"))

    baseline_hash = approved_data.get("baseline_commit", {}).get("hash")
    decision_hash = decisions_data.get("baseline", {}).get("commit")
    if baseline_hash != DEFAULT_BASELINE_COMMIT or decision_hash != DEFAULT_BASELINE_COMMIT:
        raise RuntimeError(
            f"Baseline commit mismatch: approved={baseline_hash}, decisions={decision_hash}, "
            f"expected={DEFAULT_BASELINE_COMMIT}"
        )

    approved_by_id = {
        feat["candidate_id"]: feat
        for feat in approved_data.get("final_approved_features", [])
    }
    selected = decisions_data.get("selected_features", [])
    if "FEAT-006" in selected or "FEAT-007" in selected:
        raise ValueError("Excluded/reserve feature IDs must not appear in selected_features.")

    features = decisions_data.get("features", {})
    for feat_id in selected:
        if feat_id not in features:
            raise KeyError(f"Selected feature {feat_id} missing from phase2_decisions.json.")
        candidate_id = features[feat_id].get("source_candidate_id", feat_id)
        if candidate_id not in approved_by_id:
            raise KeyError(
                f"Source candidate {candidate_id} for {feat_id} not found in final_approved_features."
            )

    return {
        "approved_by_id": approved_by_id,
        "decisions": decisions_data,
        "ast_data": ast_data,
        "test_data": test_data,
    }


def _verify_scope_grounding(
    decision_entry: dict[str, Any],
    ast_data: dict[str, Any],
    test_data: dict[str, Any],
) -> None:
    """Verify target files and upstream regression test files exist in Phase 1 data."""
    known_files = {m["file_path"] for m in ast_data.get("modules", [])}
    for tf in decision_entry.get("target_files", []):
        if tf not in known_files:
            raise ValueError(f"Target file {tf!r} not found in repository_analysis.json.")

    known_test_files = {tf["file_path"] for tf in test_data.get("test_files", [])}
    known_test_funcs: dict[str, set[str]] = {}
    for tf in test_data.get("test_files", []):
        names = {fn["name"] for fn in tf.get("test_functions", [])}
        for cls in tf.get("test_classes", []):
            names.update(m["name"] for m in cls.get("test_methods", []))
        known_test_funcs[tf["file_path"]] = names

    for ref in decision_entry.get("upstream_regression_tests", []):
        file_part, _, func_part = ref.partition("::")
        if file_part not in known_test_files:
            raise ValueError(f"Upstream regression test file {file_part!r} not in test_analysis.json.")
        if func_part and func_part not in known_test_funcs.get(file_part, set()):
            raise ValueError(
                f"Upstream regression test function {ref!r} not found in test_analysis.json."
            )


def build_task_spec(
    feature_id: str,
    approved_feature: dict[str, Any],
    decision_entry: dict[str, Any],
    baseline: dict[str, str],
    ast_data: dict[str, Any],
    test_data: dict[str, Any],
) -> dict[str, Any]:
    """Build the complete structured task_spec.json dictionary for one feature."""
    _verify_scope_grounding(decision_entry, ast_data=ast_data, test_data=test_data)

    requirements = [
        {
            "id": req["id"],
            "summary": req["summary"],
            "acceptance_criteria": list(req["acceptance_criteria"]),
            "target_symbols": list(req["target_symbols"]),
        }
        for req in decision_entry["requirements"]
    ]

    return {
        "schema_version": "1.0",
        "task_id": feature_id,
        "title": approved_feature["feature_title"],
        "difficulty": approved_feature["estimated_difficulty"],
        "baseline": dict(baseline),
        "scope": {
            "affected_modules": list(decision_entry["affected_modules"]),
            "target_files": list(decision_entry["target_files"]),
            "related_symbols": list(decision_entry["related_symbols"]),
            "upstream_regression_tests": list(decision_entry["upstream_regression_tests"]),
        },
        "design_decisions": dict(decision_entry["design_decisions"]),
        "constraints": list(decision_entry["constraints"]),
        "requirements": requirements,
        "non_goals": list(decision_entry["non_goals"]),
    }


def render_prompt_markdown(spec: dict[str, Any]) -> str:
    """Render a clean, self-contained agent PROMPT.md with zero solution leakage."""
    baseline = spec["baseline"]
    scope = spec["scope"]
    lines: list[str] = [
        f"# Coding Task: {spec['task_id']} — {spec['title']}",
        "",
        "## Repository & Baseline",
        f"- **Repository**: `{baseline['repository']}`",
        f"- **Version**: `{baseline['version']}`",
        f"- **Baseline Commit**: `{baseline['commit']}`",
        f"- **Estimated Difficulty**: `{spec['difficulty']}`",
        "",
        "## Target Files & Symbols",
        "Files to inspect/modify:",
    ]
    for tf in scope["target_files"]:
        lines.append(f"- `{tf}`")
    lines.append("")
    lines.append("Relevant symbols:")
    for sym in scope["related_symbols"]:
        lines.append(f"- `{sym}`")

    lines.extend(["", "## Frozen API & Design Decisions"])
    for key, val in spec["design_decisions"].items():
        lines.append(f"- **{key}**: `{val}`")

    lines.extend(["", "## Requirements & Acceptance Criteria"])
    for req in spec["requirements"]:
        lines.append(f"### {req['id']}: {req['summary']}")
        for ac in req["acceptance_criteria"]:
            lines.append(f"- {ac}")
        lines.append("")

    lines.append("## Backward-Compatibility Constraints")
    for constraint in spec["constraints"]:
        lines.append(f"- {constraint}")

    lines.extend(["", "## Non-Goals"])
    for ng in spec["non_goals"]:
        lines.append(f"- {ng}")

    lines.extend(
        [
            "",
            "## Verification",
            "Run the Click pytest suite from the repository root with `PYTHONPATH=src` and ensure "
            "all existing tests pass with zero warnings.",
            "",
        ]
    )
    return "\n".join(lines)


def generate_all_specs(
    approved_path: Path = Path("data/approved_features.json"),
    decisions_path: Path = Path("data/phase2_decisions.json"),
    ast_path: Path = Path("data/repository_analysis.json"),
    test_path: Path = Path("data/test_analysis.json"),
    tasks_root: Path = Path("tasks"),
) -> dict[str, dict[str, Path]]:
    """Generate task_spec.json and PROMPT.md for every selected feature."""
    inputs = load_phase2_inputs(
        approved_path=approved_path,
        decisions_path=decisions_path,
        ast_path=ast_path,
        test_path=test_path,
    )
    decisions = inputs["decisions"]
    baseline = decisions["baseline"]
    generated: dict[str, dict[str, Path]] = {}

    for feat_id in decisions["selected_features"]:
        decision_entry = decisions["features"][feat_id]
        candidate_id = decision_entry.get("source_candidate_id", feat_id)
        spec = build_task_spec(
            feature_id=feat_id,
            approved_feature=inputs["approved_by_id"][candidate_id],
            decision_entry=decision_entry,
            baseline=baseline,
            ast_data=inputs["ast_data"],
            test_data=inputs["test_data"],
        )
        task_dir = tasks_root / feat_id
        task_dir.mkdir(parents=True, exist_ok=True)
        spec_path = task_dir / "task_spec.json"
        prompt_path = task_dir / "PROMPT.md"

        spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
        prompt_path.write_text(render_prompt_markdown(spec), encoding="utf-8")
        generated[feat_id] = {"task_spec": spec_path, "prompt": prompt_path}

    return generated
