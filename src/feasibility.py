"""Feasibility filter and scoring engine for feature candidates (Phase 12).

Evaluates candidates against Click's AST baseline and rejects those that:
1. Already exist in the baseline.
2. Are bug fixes rather than feature developments.
3. Are too large or unrealistic.
4. Are poorly defined.
5. Cannot be tested reliably.
6. Are unrelated to Click.
7. Depend on external services or credentials.
8. Have insufficient repository evidence.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

BUG_FIX_PATTERN = re.compile(
    r"\b(bug\s*fix|fix\s+crash|fix\s+bug|regression|hotfix|patch\s+crash|unhandled\s+\w*error)\b",
    re.IGNORECASE,
)
EXTERNAL_SERVICE_PATTERN = re.compile(
    r"\b(api\s*key|saas|telemetry|remote\s+https|cloud\s+upload|oauth|external\s+service|third[- ]party\s+api)\b",
    re.IGNORECASE,
)

SCORING_METHOD = {
    "max_score": 100,
    "approval_threshold": 65,
    "weights": {
        "novelty_and_baseline_fit": 20,
        "definition_clarity": 25,
        "testability_and_self_containment": 25,
        "repository_evidence_strength": 20,
        "scope_and_difficulty_fit": 10,
    },
    "hard_rejection_rules": [
        "already_exists_in_baseline",
        "bug_fix_out_of_scope",
        "external_service_or_credentials",
        "unrelated_to_click",
        "poorly_defined",
        "insufficient_evidence",
        "unrealistic_scope",
    ],
}


def _build_ast_symbol_set(ast_data: dict[str, Any]) -> tuple[set[str], set[str]]:
    """Return (known_modules, known_qualified_symbols) from repository_analysis.json."""
    modules: set[str] = set()
    symbols: set[str] = set()
    for mod in ast_data.get("modules", []):
        mod_name = mod.get("module_name", "")
        if mod_name:
            modules.add(mod_name)
        for fn in mod.get("functions", []):
            symbols.add(f"{mod_name}.{fn['name']}")
        for cls in mod.get("classes", []):
            cls_q = f"{mod_name}.{cls['name']}"
            symbols.add(cls_q)
            for method in cls.get("methods", []):
                symbols.add(f"{cls_q}.{method['name']}")
    return modules, symbols


def evaluate_candidate(
    candidate: dict[str, Any],
    known_modules: set[str],
    known_symbols: set[str],
    approval_threshold: int = 65,
) -> dict[str, Any]:
    """Evaluate a single feature candidate and return an annotated copy."""
    evaluated = dict(candidate)
    title = candidate.get("feature_title", "")
    desc = candidate.get("description", "")
    existing = candidate.get("existing_behaviour", "")
    proposed = candidate.get("proposed_behaviour", "")
    combined_text = f"{title} {desc} {proposed}"

    affected_modules = candidate.get("affected_modules", [])
    related_functions = candidate.get("related_functions", [])
    evidence = candidate.get("evidence", {}) or {}
    difficulty = (candidate.get("estimated_difficulty") or "").lower()

    rejection_reasons: list[str] = []

    # 1. Bug fix check
    if BUG_FIX_PATTERN.search(combined_text):
        rejection_reasons.append(
            "Candidate is a bug fix rather than a new feature development task."
        )

    # 2. External service / credentials check
    if EXTERNAL_SERVICE_PATTERN.search(combined_text):
        rejection_reasons.append(
            "Candidate depends on external network services, SaaS, or credentials."
        )

    # 3. Related to Click check
    valid_modules = [m for m in affected_modules if m in known_modules]
    if not affected_modules or not valid_modules:
        rejection_reasons.append(
            "Affected modules are missing or do not belong to the Click repository."
        )

    # 4. Poorly defined check
    if (
        len(title.strip()) < 8
        or len(desc.strip()) < 20
        or len(existing.strip()) < 15
        or len(proposed.strip()) < 15
        or not related_functions
    ):
        rejection_reasons.append(
            "Candidate is poorly defined (missing clear description, behaviour diff, or target functions)."
        )

    # 5. Repository evidence check
    ev_module = evidence.get("module")
    has_evidence = bool(
        ev_module
        and ev_module in known_modules
        and (
            evidence.get("file_path")
            or evidence.get("ast_anchor")
            or evidence.get("coverage_percent") is not None
        )
    )
    if not has_evidence:
        rejection_reasons.append(
            "Insufficient repository evidence linking candidate to analyzed Click files."
        )

    # 6. Unrealistic scope check
    if len(affected_modules) > 6 or difficulty in {"very_hard", "unrealistic"}:
        rejection_reasons.append(
            "Scope is too large or unrealistic for a single self-contained task."
        )

    # 7. Check if proposed method/symbol already exists verbatim in baseline
    for fn in related_functions:
        # Only flag if candidate claims to add a brand-new top-level/class symbol that already exists
        if "add new class" in combined_text.lower() and fn in known_symbols:
            rejection_reasons.append(f"Target symbol {fn} already exists in baseline.")

    # Compute deterministic score breakdown
    novelty_score = 20 if not rejection_reasons else 10
    clarity_score = (
        25
        if (
            len(desc.strip()) >= 30
            and len(existing.strip()) >= 20
            and len(proposed.strip()) >= 20
            and related_functions
        )
        else 10
    )
    testability_score = (
        0
        if EXTERNAL_SERVICE_PATTERN.search(combined_text)
        else (25 if valid_modules and related_functions else 10)
    )
    evidence_score = 20 if has_evidence else 5
    if evidence.get("coverage_percent") is not None and evidence.get("git_commit_count", 0) > 0:
        evidence_score = 20
    elif has_evidence:
        evidence_score = 15

    diff_scores = {"easy": 10, "medium": 10, "hard": 6}
    scope_score = diff_scores.get(difficulty, 5)
    if len(affected_modules) > 4:
        scope_score = max(2, scope_score - 4)

    total_score = (
        novelty_score
        + clarity_score
        + testability_score
        + evidence_score
        + scope_score
    )

    if rejection_reasons or total_score < approval_threshold:
        status = "rejected"
        reason = (
            "; ".join(rejection_reasons)
            if rejection_reasons
            else f"Feasibility score {total_score} below threshold {approval_threshold}."
        )
    else:
        status = "approved"
        reason = None

    evaluated["feasibility_score"] = total_score
    evaluated["feasibility_status"] = status
    evaluated["rejection_reason"] = reason
    evaluated["evaluation_details"] = {
        "score_breakdown": {
            "novelty_and_baseline_fit": novelty_score,
            "definition_clarity": clarity_score,
            "testability_and_self_containment": testability_score,
            "repository_evidence_strength": evidence_score,
            "scope_and_difficulty_fit": scope_score,
        },
        "verified_click_modules": valid_modules,
        "verified_related_symbols": [
            fn for fn in related_functions if fn in known_symbols
        ],
        "hard_rule_violations": rejection_reasons,
    }
    return evaluated


def filter_feasible_features(
    candidates_path: Path = Path("data/feature_candidates.json"),
    ast_path: Path = Path("data/repository_analysis.json"),
    output_path: Path = Path("data/approved_features.json"),
    approval_threshold: int = 65,
) -> dict[str, Any]:
    """Evaluate all feature candidates and write approved & rejected lists."""
    if not candidates_path.is_file():
        raise FileNotFoundError(f"Candidates file not found: {candidates_path}")
    if not ast_path.is_file():
        raise FileNotFoundError(f"AST analysis file not found: {ast_path}")

    cand_data = json.loads(candidates_path.read_text(encoding="utf-8"))
    ast_data = json.loads(ast_path.read_text(encoding="utf-8"))
    known_modules, known_symbols = _build_ast_symbol_set(ast_data)

    evaluated_all = [
        evaluate_candidate(
            cand,
            known_modules=known_modules,
            known_symbols=known_symbols,
            approval_threshold=approval_threshold,
        )
        for cand in cand_data.get("candidates", [])
    ]

    approved = [c for c in evaluated_all if c["feasibility_status"] == "approved"]
    rejected = [c for c in evaluated_all if c["feasibility_status"] == "rejected"]

    result = {
        "repository_root": cand_data.get("repository_root", "click"),
        "baseline_commit": cand_data.get("baseline_commit", {}),
        "scoring_method": SCORING_METHOD,
        "summary": {
            "total_evaluated": len(evaluated_all),
            "approved_count": len(approved),
            "rejected_count": len(rejected),
        },
        "approved_features": approved,
        "rejected_features": rejected,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    logger.info("Feasibility results written to %s", output_path)
    return result


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(description="Filter feature candidates by feasibility.")
    parser.add_argument(
        "--candidates", type=Path, default=Path("data/feature_candidates.json")
    )
    parser.add_argument(
        "--ast", type=Path, default=Path("data/repository_analysis.json")
    )
    parser.add_argument(
        "--output", type=Path, default=Path("data/approved_features.json")
    )
    args = parser.parse_args()

    result = filter_feasible_features(
        candidates_path=args.candidates,
        ast_path=args.ast,
        output_path=args.output,
    )
    s = result["summary"]
    print(
        f"Feasibility filter complete: {s['approved_count']} approved, "
        f"{s['rejected_count']} rejected out of {s['total_evaluated']} -> {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
