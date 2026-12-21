"""Fusion methods for knowledge-base retrieval.

This module provides reciprocal-rank fusion and min-max weighted score fusion.
It does not change or replace any existing retrieval model.
"""

from typing import Iterable

from .ranking import ScoredDoc


RRF_K = 60
WEIGHT_GRID = tuple(round(i / 10, 1) for i in range(11))


def reciprocal_rank_fusion(
    rankings: dict[str, Iterable[ScoredDoc]],
    k: int = RRF_K,
) -> list[ScoredDoc]:
    """Fuse rankings by summing 1 / (k + 1-based rank) for each document."""
    scores: dict[int, float] = {}
    evidence: dict[int, list[str]] = {}

    for model_name, ranking in rankings.items():
        for rank, result in enumerate(ranking, start=1):
            scores[result.doc_id] = scores.get(result.doc_id, 0.0) + 1.0 / (k + rank)
            evidence.setdefault(result.doc_id, []).append(model_name)

    return [
        ScoredDoc(doc_id, round(score, 8))
        for doc_id, score in sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    ]


def minmax_score(values: dict[int, float]) -> dict[int, float]:
    """Min-max normalise a document-id to score mapping to [0, 1]."""
    if not values:
        return {}
    low = min(values.values())
    high = max(values.values())
    if high == low:  # every score equal: the model cannot separate documents
        return {doc_id: 0.0 for doc_id in values}
    width = high - low
    return {doc_id: (score - low) / width for doc_id, score in values.items()}


def weighted_fusion(
    lsi_ranking: Iterable[ScoredDoc],
    boolean_ranking: Iterable[ScoredDoc],
    doc_ids: Iterable[int],
    a: float,
) -> list[ScoredDoc]:
    """Fuse LSI and Extended Boolean scores with weight ``a`` on LSI.

    Scores are min-max normalised per query before combination. Documents absent
    from a model receive 0.0 for that model. Extended Boolean scores every
    retrieved document 1.0, so its contribution is effectively binary: a bonus of
    ``1 - a`` for documents inside its result set.
    """
    ids = list(doc_ids)
    lsi_scores = {result.doc_id: result.score for result in lsi_ranking}
    boolean_scores = {result.doc_id: result.score for result in boolean_ranking}

    lsi_full = {doc_id: lsi_scores.get(doc_id, 0.0) for doc_id in ids}
    boolean_full = {doc_id: boolean_scores.get(doc_id, 0.0) for doc_id in ids}

    lsi_norm = minmax_score(lsi_full)
    boolean_norm = minmax_score(boolean_full)

    combined = {
        doc_id: a * lsi_norm[doc_id] + (1.0 - a) * boolean_norm[doc_id]
        for doc_id in ids
    }
    return [
        ScoredDoc(doc_id, round(score, 8))
        for doc_id, score in sorted(combined.items(), key=lambda item: (-item[1], item[0]))
    ]


__all__ = [
    "RRF_K",
    "WEIGHT_GRID",
    "reciprocal_rank_fusion",
    "minmax_score",
    "weighted_fusion",
]
