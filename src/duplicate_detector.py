"""Duplicate and functional-overlap detector for feature candidates (Phase 13).

Combines pure-Python TF-IDF cosine similarity across title, description, and
proposed behaviour with structural overlap on affected_modules and
related_functions so candidates are never rejected on wording alone.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

TOKEN_RE = re.compile(r"[a-z0-9_]+")
STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "in",
        "into",
        "is",
        "it",
        "of",
        "on",
        "or",
        "so",
        "that",
        "the",
        "to",
        "use",
        "via",
        "when",
        "with",
    }
)


def _tokenize(text: str) -> list[str]:
    """Tokenize text into lowercase alphanumeric terms, dropping common stopwords."""
    return [
        tok for tok in TOKEN_RE.findall(text.lower()) if tok not in STOPWORDS and len(tok) > 1
    ]


def _compute_tfidf_vectors(docs: list[str]) -> list[dict[str, float]]:
    """Compute normalized TF-IDF vectors for a list of text documents."""
    tokenized = [_tokenize(d) for d in docs]
    n_docs = len(tokenized)
    if n_docs == 0:
        return []

    df: Counter[str] = Counter()
    for tokens in tokenized:
        df.update(set(tokens))

    vectors: list[dict[str, float]] = []
    for tokens in tokenized:
        if not tokens:
            vectors.append({})
            continue
        tf = Counter(tokens)
        total_terms = len(tokens)
        vec: dict[str, float] = {}
        for term, count in tf.items():
            idf = math.log((1 + n_docs) / (1 + df[term])) + 1.0
            vec[term] = (count / total_terms) * idf
        norm = math.sqrt(sum(v * v for v in vec.values()))
        if norm > 0:
            vec = {k: v / norm for k, v in vec.items()}
        vectors.append(vec)
    return vectors


def _cosine_similarity(v1: dict[str, float], v2: dict[str, float]) -> float:
    """Compute cosine similarity between two sparse L2-normalized vectors."""
    if not v1 or not v2:
        return 0.0
    if len(v1) > len(v2):
        v1, v2 = v2, v1
    return sum(val * v2.get(term, 0.0) for term, val in v1.items())


def _jaccard(a: set[str], b: set[str]) -> float:
    """Compute Jaccard similarity between two sets."""
    if not a and not b:
        return 0.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def _candidate_rank_key(cand: dict[str, Any]) -> tuple[float, int, int]:
    """Rank key for selecting the best candidate among duplicates (higher is better)."""
    score = float(cand.get("feasibility_score") or 0)
    num_funcs = len(cand.get("related_functions", []))
    desc_len = len(cand.get("proposed_behaviour", "")) + len(cand.get("description", ""))
    return (score, num_funcs, desc_len)


def detect_duplicates(
    candidates: list[dict[str, Any]],
    similarity_threshold: float = 0.40,
) -> dict[str, Any]:
    """Detect overlapping/duplicate candidates and retain the strongest per cluster."""
    docs = [
        " ".join(
            [
                c.get("feature_title", ""),
                c.get("description", ""),
                c.get("proposed_behaviour", ""),
            ]
        )
        for c in candidates
    ]
    vectors = _compute_tfidf_vectors(docs)

    pairwise_comparisons: list[dict[str, Any]] = []
    duplicate_pairs: list[tuple[int, int]] = []

    n = len(candidates)
    for i in range(n):
        for j in range(i + 1, n):
            c1, c2 = candidates[i], candidates[j]
            text_sim = _cosine_similarity(vectors[i], vectors[j])
            mod_sim = _jaccard(
                set(c1.get("affected_modules", [])),
                set(c2.get("affected_modules", [])),
            )
            func_sim = _jaccard(
                set(c1.get("related_functions", [])),
                set(c2.get("related_functions", [])),
            )
            structural_sim = 0.4 * mod_sim + 0.6 * func_sim
            combined_sim = 0.65 * text_sim + 0.35 * structural_sim

            # Require both semantic text overlap AND functional/target overlap
            is_duplicate = (
                combined_sim >= similarity_threshold
                and func_sim > 0.0
                and text_sim >= 0.25
            )
            is_flagged = is_duplicate or combined_sim >= (similarity_threshold * 0.75)

            if is_flagged:
                pairwise_comparisons.append(
                    {
                        "candidate_a": c1["candidate_id"],
                        "candidate_b": c2["candidate_id"],
                        "title_a": c1["feature_title"],
                        "title_b": c2["feature_title"],
                        "text_similarity": round(text_sim, 4),
                        "module_overlap": round(mod_sim, 4),
                        "function_overlap": round(func_sim, 4),
                        "combined_similarity": round(combined_sim, 4),
                        "classified_as_duplicate": is_duplicate,
                    }
                )
            if is_duplicate:
                duplicate_pairs.append((i, j))

    # Resolve duplicates by keeping the highest-ranked candidate in each duplicate pair
    dropped_indices: dict[int, dict[str, Any]] = {}
    for i, j in duplicate_pairs:
        if i in dropped_indices or j in dropped_indices:
            continue
        if _candidate_rank_key(candidates[i]) >= _candidate_rank_key(candidates[j]):
            winner, loser = i, j
        else:
            winner, loser = j, i
        dropped_indices[loser] = {
            "dropped_id": candidates[loser]["candidate_id"],
            "dropped_title": candidates[loser]["feature_title"],
            "retained_id": candidates[winner]["candidate_id"],
            "retained_title": candidates[winner]["feature_title"],
            "reason": "Substantial semantic and target-function overlap.",
        }

    retained = [c for idx, c in enumerate(candidates) if idx not in dropped_indices]
    removed = list(dropped_indices.values())

    return {
        "methodology_note": (
            "Combines TF-IDF cosine similarity (title, description, proposed_behaviour) "
            "with Jaccard overlap on affected_modules and related_functions. "
            "Candidates are marked duplicate only when both text and target symbols overlap."
        ),
        "similarity_threshold": similarity_threshold,
        "summary": {
            "input_candidates": len(candidates),
            "flagged_pairs": len(pairwise_comparisons),
            "duplicates_removed": len(removed),
            "retained_unique_candidates": len(retained),
        },
        "flagged_overlaps": pairwise_comparisons,
        "removed_duplicates": removed,
        "retained_candidates": retained,
    }


def run_duplicate_detection(
    approved_path: Path = Path("data/approved_features.json"),
    output_path: Path = Path("data/duplicate_analysis.json"),
    similarity_threshold: float = 0.40,
) -> dict[str, Any]:
    """Run duplicate detection on approved feature candidates and save report."""
    if not approved_path.is_file():
        raise FileNotFoundError(f"Approved features file not found: {approved_path}")

    approved_data = json.loads(approved_path.read_text(encoding="utf-8"))
    candidates = approved_data.get("approved_features", [])
    dup_result = detect_duplicates(
        candidates, similarity_threshold=similarity_threshold
    )
    dup_result["repository_root"] = approved_data.get("repository_root", "click")
    dup_result["baseline_commit"] = approved_data.get("baseline_commit", {})

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(dup_result, indent=2), encoding="utf-8")
    logger.info("Duplicate analysis written to %s", output_path)
    return dup_result


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(description="Detect duplicate feature candidates.")
    parser.add_argument(
        "--input", type=Path, default=Path("data/approved_features.json")
    )
    parser.add_argument(
        "--output", type=Path, default=Path("data/duplicate_analysis.json")
    )
    parser.add_argument("--threshold", type=float, default=0.40)
    args = parser.parse_args()

    result = run_duplicate_detection(
        approved_path=args.input,
        output_path=args.output,
        similarity_threshold=args.threshold,
    )
    s = result["summary"]
    print(
        f"Duplicate detection complete: {s['retained_unique_candidates']} unique retained, "
        f"{s['duplicates_removed']} duplicates removed "
        f"({s['flagged_pairs']} pairs flagged) -> {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
