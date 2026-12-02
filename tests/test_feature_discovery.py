"""Unit tests for Phase 11 Feature Discovery (src/feature_discovery.py)."""

from __future__ import annotations

import json
from pathlib import Path

from src.feature_discovery import REQUIRED_CANDIDATE_KEYS, discover_features


def test_discover_features_on_real_analysis(tmp_path: Path) -> None:
    out = tmp_path / "feature_candidates.json"
    result = discover_features(output_path=out)
    assert out.is_file()
    loaded = json.loads(out.read_text(encoding="utf-8"))
    candidates = loaded["candidates"]
    assert len(candidates) >= 6
    for cand in candidates:
        for key in REQUIRED_CANDIDATE_KEYS:
            assert key in cand
        assert cand["evidence"]["module"] in cand["affected_modules"]
    assert (
        result["baseline_commit"]["hash"]
        == "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
    )
