"""Tests for src/phase2/requirement_mapper.py."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.phase2.requirement_mapper import (
    build_requirement_test_map,
    extract_feature_test_requirements,
    write_requirement_test_map,
)


def test_requirement_mapper_counts_unique_tests_and_validates(tmp_path: Path) -> None:
    spec = json.loads(Path("tasks/FEAT-003/task_spec.json").read_text(encoding="utf-8"))
    decisions = json.loads(Path("data/phase2_decisions.json").read_text(encoding="utf-8"))
    manifest = json.loads(
        Path("tasks/FEAT-003/regression_manifest.json").read_text(encoding="utf-8")
    )

    test_file = tmp_path / "test_feat_003_feature.py"
    test_file.write_text(
        '''def test_one():
    """[REQ-003-1] [REQ-003-4] Test defaults."""
    pass

def test_two():
    """[REQ-003-2] Test rate."""
    pass

def test_three():
    """[REQ-003-3] Test line placement."""
    pass
''',
        encoding="utf-8",
    )

    extracted = extract_feature_test_requirements(test_file)
    assert len(extracted["test_names"]) == 3

    mapping = build_requirement_test_map(
        spec=spec,
        decision_entry=decisions["features"]["FEAT-003"],
        feature_test_file=test_file,
        regression_manifest=manifest,
    )
    summary = mapping["coverage_summary"]
    assert summary["total_requirements"] == 4
    assert summary["covered_requirements"] == 4
    assert summary["uncovered_requirements"] == []
    assert summary["unique_feature_test_count"] == 3
    assert summary["unique_upstream_regression_test_count"] == 7

    out_path = write_requirement_test_map(mapping, tmp_path / "requirement_test_map.json")
    assert out_path.is_file()


def test_requirement_mapper_rejects_unknown_and_untagged_tests(tmp_path: Path) -> None:
    spec = json.loads(Path("tasks/FEAT-003/task_spec.json").read_text(encoding="utf-8"))
    decisions = json.loads(Path("data/phase2_decisions.json").read_text(encoding="utf-8"))

    bad_unknown = tmp_path / "test_unknown.py"
    bad_unknown.write_text('def test_x():\n    """[REQ-999-1] bad."""\n    pass\n', encoding="utf-8")
    with pytest.raises(ValueError, match="unknown requirement IDs"):
        build_requirement_test_map(spec, decisions["features"]["FEAT-003"], bad_unknown)

    bad_untagged = tmp_path / "test_untagged.py"
    bad_untagged.write_text('def test_x():\n    """No tag."""\n    pass\n', encoding="utf-8")
    with pytest.raises(ValueError, match="missing \\[REQ-...\\]"):
        build_requirement_test_map(spec, decisions["features"]["FEAT-003"], bad_untagged)
