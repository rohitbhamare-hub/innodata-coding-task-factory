"""Unit tests for Phase 12 Feasibility Filter (src/feasibility.py)."""

from __future__ import annotations

import json
from pathlib import Path

from src.feasibility import evaluate_candidate, filter_feasible_features


def test_rejects_bug_fix_and_external_service() -> None:
    known_mods = {"click.core", "click.utils"}
    known_syms = {"click.core.Command.invoke", "click.utils.echo"}

    bug_cand = {
        "candidate_id": "T-1",
        "feature_title": "Fix crash in echo",
        "description": "Bug fix for broken pipe crash in echo.",
        "affected_modules": ["click.utils"],
        "related_functions": ["click.utils.echo"],
        "existing_behaviour": "Crashes on broken pipe.",
        "proposed_behaviour": "Catch error cleanly.",
        "evidence": {"module": "click.utils", "file_path": "src/click/utils.py"},
        "estimated_difficulty": "easy",
    }
    res_bug = evaluate_candidate(bug_cand, known_mods, known_syms)
    assert res_bug["feasibility_status"] == "rejected"
    assert "bug fix" in res_bug["rejection_reason"].lower()

    ext_cand = {
        "candidate_id": "T-2",
        "feature_title": "Cloud telemetry upload",
        "description": "Send telemetry to remote HTTPS SaaS API using API key.",
        "affected_modules": ["click.core"],
        "related_functions": ["click.core.Command.invoke"],
        "existing_behaviour": "No remote telemetry.",
        "proposed_behaviour": "Upload metrics via external service.",
        "evidence": {"module": "click.core", "file_path": "src/click/core.py"},
        "estimated_difficulty": "hard",
    }
    res_ext = evaluate_candidate(ext_cand, known_mods, known_syms)
    assert res_ext["feasibility_status"] == "rejected"


def test_filter_real_candidates(tmp_path: Path) -> None:
    out = tmp_path / "approved_features.json"
    result = filter_feasible_features(output_path=out)
    assert out.is_file()
    loaded = json.loads(out.read_text(encoding="utf-8"))
    assert loaded["summary"]["approved_count"] >= 5
    assert loaded["summary"]["rejected_count"] >= 2
