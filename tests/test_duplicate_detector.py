"""Unit tests for Phase 13 Duplicate Detector (src/duplicate_detector.py)."""

from __future__ import annotations

import json
from pathlib import Path

from src.duplicate_detector import detect_duplicates, run_duplicate_detection


def test_detect_duplicates_keeps_stronger_and_avoids_wording_only_false_positive() -> None:
    cands = [
        {
            "candidate_id": "A",
            "feature_title": "Close-match suggestions for invalid Choice values",
            "description": "Suggest close valid choices using difflib when invalid choice is given.",
            "proposed_behaviour": "Add suggest_on_error to Choice.__init__.",
            "affected_modules": ["click.types"],
            "related_functions": ["click.types.Choice.__init__", "click.types.Choice.convert"],
            "feasibility_score": 95,
        },
        {
            "candidate_id": "B",
            "feature_title": "Fuzzy did-you-mean hints for Choice parameter errors",
            "description": "Suggest close valid choices via difflib when invalid choice is passed.",
            "proposed_behaviour": "Add suggest to Choice.convert.",
            "affected_modules": ["click.types"],
            "related_functions": ["click.types.Choice.__init__", "click.types.Choice.convert"],
            "feasibility_score": 90,
        },
        {
            "candidate_id": "C",
            "feature_title": "Close-match suggestions for Group commands",
            "description": "Suggest close command names when an unknown command is invoked.",
            "proposed_behaviour": "Use difflib in Group.resolve_command.",
            "affected_modules": ["click.core"],
            "related_functions": ["click.core.Group.resolve_command"],
            "feasibility_score": 92,
        },
    ]
    res = detect_duplicates(cands, similarity_threshold=0.40)
    retained_ids = [c["candidate_id"] for c in res["retained_candidates"]]
    assert retained_ids == ["A", "C"]
    assert res["summary"]["duplicates_removed"] == 1


def test_real_approved_features_deduplication(tmp_path: Path) -> None:
    out = tmp_path / "duplicate_analysis.json"
    result = run_duplicate_detection(output_path=out)
    assert out.is_file()
    loaded = json.loads(out.read_text(encoding="utf-8"))
    assert loaded["summary"]["duplicates_removed"] >= 1
    assert loaded["summary"]["retained_unique_candidates"] >= 5
