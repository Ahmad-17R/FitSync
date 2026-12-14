"""Latent Semantic Indexing (LSI).

Big idea
--------
Words are noisy evidence of meaning: "relax", "calm" and "stress" are
different terms, yet the same documents keep using them together. LSI finds
those co-occurrence patterns with a singular value decomposition and compares
query and documents by the *concepts* they express, not the exact words. A
document can therefore match a query it shares no word with.

Steps
-----
    1. X        TF-IDF document-term matrix, N × M            (latent.py)
    2. SVD      X ≈ U_k Σ_k V_kᵀ,  k = 50                     (TruncatedSVD on X)
    3. docs     D = U_k Σ_k        each document as k concept weights (N × k)
    4. query    q̂ = q V_k          the query folded into the same space
    5. score    cos(q̂, D_d)        ranked highest first

Keeping only the k largest singular values is what does the work: the dropped
dimensions carry the idiosyncratic word choices, the kept ones carry what
documents have in common.

Output
------
The same ``ScoredDoc`` shape as ``ranking.py``. Scores are cosines in [-1, 1];
documents scoring 0 or less are left out unless ``keep_zero`` is True.
"""

import numpy as np

from .index import PoseIndex    
from .latent import DEFAULT_K, TfidfMatrix, cosine, distinct_terms, term_evidence, truncated_svd
from .ranking import ScoredDoc


class LSIModel:
    """TruncatedSVD on the document-term matrix, fitted once per index."""

    def __init__(self, index: PoseIndex, k: int = DEFAULT_K):
        self.index = index
        self.tfidf = TfidfMatrix(index)
        U, s, Vt = truncated_svd(self.tfidf.X, k) #truncated SVD of the document-term matrix. Its left singular vectors are

        self.k = len(s)
        self.components = Vt                     # V_kᵀ, k × M (project a query into concept space: q V_k)
        self.doc_concepts = U * s                # U_k Σ_k, N × k (fit_transform) (each document in k dimensional concept space)

    def transform(self, query: str) -> np.ndarray:
        """Project a query into concept space: q V_k."""
        return self.components @ self.tfidf.query_vector(query)

    def scores(self, query: str) -> np.ndarray:
        """Cosine between the query and every document, in index.doc_ids order."""
        return cosine(self.doc_concepts, self.transform(query))


_CACHE: dict[tuple[int, int], LSIModel] = {}


def get_model(index: PoseIndex, k: int = DEFAULT_K) -> LSIModel:
    model = _CACHE.get((id(index), k))
    if model is None or model.index is not index:
        model = _CACHE[(id(index), k)] = LSIModel(index, k)
    return model


def lsi_search(query: str, index: PoseIndex, k: int = DEFAULT_K,
               keep_zero: bool = False) -> list[ScoredDoc]:
    """Rank documents by cosine similarity to the query in LSI concept space."""
    model = get_model(index, k)
    terms = distinct_terms(query)
    results = [
        ScoredDoc(doc_id, round(float(score), 4), term_evidence(index, terms, doc_id))
        for doc_id, score in zip(model.tfidf.doc_ids, model.scores(query))
        if score > 0 or keep_zero
    ]
    results.sort(key=lambda s: (-s.score, s.doc_id))
    return results


__all__ = ["LSIModel", "lsi_search"]
