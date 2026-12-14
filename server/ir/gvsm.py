"""Generalized Vector Space Model (GVSM).

Big idea
--------
The classic vector space model treats every term as its own axis, at right
angles to every other: "calm" and "relax" are as unrelated as "calm" and
"ankle". GVSM drops that assumption. Each term gets a vector of its own that
encodes how it relates to the other terms, and a document is built from the
vectors of the words it contains — so two documents using different but related
words end up close together.

Here the term vectors come from a truncated SVD of the term-document matrix:
terms that occur in the same documents get similar vectors.

Steps
-----
    1. X        TF-IDF document-term matrix, N × M                 (latent.py)
    2. SVD      TruncatedSVD (k = 50) on Xᵀ, the term-document matrix:
                T = V_k Σ_k   one k-dim concept vector per term (M × k)
    3. docs     d⃗ = Σ_t w(t, d) · T_t    weighted sum of its terms' vectors
    4. query    q⃗ = Σ_t w(t, q) · T_t    the same, over the query's words
    5. score    cos(q⃗, d⃗)               ranked highest first

How it relates to LSI
---------------------
Written as matrices, the documents are D = X T = X V_k Σ_k and the query is
q V_k Σ_k. LSI uses X V_k and q V_k. The two spaces have the same axes; GVSM
weights each concept by its singular value σ once more, so the strongest,
most corpus-wide concepts dominate the comparison even more than in LSI. The
evaluation shows what that does to precision and recall.

Output
------
The same ``ScoredDoc`` shape as ``ranking.py``. Scores are cosines in [-1, 1];
documents scoring 0 or less are left out unless ``keep_zero`` is True.
"""

import numpy as np

from .index import PoseIndex
from .latent import DEFAULT_K, TfidfMatrix, cosine, distinct_terms, term_evidence, truncated_svd
from .ranking import ScoredDoc


class GVSMModel:
    """Term concept vectors from TruncatedSVD on Xᵀ, fitted once per index."""

    def __init__(self, index: PoseIndex, k: int = DEFAULT_K):
        self.index = index
        self.tfidf = TfidfMatrix(index)

        #Singular Value decomposition of the M × N term-document matrix. 
        # SVD of the M × N term-document matrix. Its left singular vectors are
        # the term side: fit_transform(Xᵀ) = U'_k Σ_k, one row per term.
        U_terms, s, _ = truncated_svd(self.tfidf.X.T, k)
        self.k = len(s)
        self.term_vectors = U_terms * s    # T, M × k (Because stronger concepts should have more influence. 
        #A concept that explains a lot of the corpus variation (high singular value) should pull documents toward it more strongly than a minor concept.)

        self.doc_vectors = self.tfidf.X @ self.term_vectors      # Σ_t w(t,d)·T_t, N × k (Vector for each document, weighted sum of its terms' vectors.)

    def query_vector(self, query: str) -> np.ndarray:
        """Σ_t w(t, q) · T_t over the query's words."""
        return self.tfidf.query_vector(query) @ self.term_vectors

    def scores(self, query: str) -> np.ndarray:
        """Cosine between the query and every document, in index.doc_ids order."""
        return cosine(self.doc_vectors, self.query_vector(query))


_CACHE: dict[tuple[int, int], GVSMModel] = {}


def get_model(index: PoseIndex, k: int = DEFAULT_K) -> GVSMModel:
    model = _CACHE.get((id(index), k))
    if model is None or model.index is not index:
        model = _CACHE[(id(index), k)] = GVSMModel(index, k)
    return model


def gvsm_search(query: str, index: PoseIndex, k: int = DEFAULT_K,
                keep_zero: bool = False) -> list[ScoredDoc]:
    """Rank documents by cosine similarity of their GVSM vectors to the query's."""
    model = get_model(index, k)
    terms = distinct_terms(query)
    results = [
        ScoredDoc(doc_id, round(float(score), 4), term_evidence(index, terms, doc_id))
        for doc_id, score in zip(model.tfidf.doc_ids, model.scores(query))
        if score > 0 or keep_zero
    ]
    results.sort(key=lambda s: (-s.score, s.doc_id))
    return results


__all__ = ["GVSMModel", "gvsm_search"]
