"""TF-IDF matrix and truncated SVD, shared by the GVSM and LSI models.

Why not scikit-learn
--------------------
The usual recipe is ``TfidfVectorizer`` + ``TruncatedSVD``. scikit-learn pulls
in scipy, which this server deliberately does not ship (``test_slim_server.py``
fails if scipy is ever imported). numpy, already a dependency, has the SVD
itself, so this module reproduces the two scikit-learn defaults by hand:

TF-IDF (TfidfVectorizer defaults)
    w(t, d) = tf(t, d) × idf(t),   idf(t) = ln((1 + N) / (1 + df(t))) + 1
    then every document row is scaled to unit length (L2 norm).

Truncated SVD (TruncatedSVD semantics)
    X ≈ U_k Σ_k V_kᵀ          keep the k largest singular values
    fit_transform(X) = U_k Σ_k     each row of X in the k-dim concept space
    transform(q)     = q V_k       a new row projected into the same space

The vocabulary is the index's own (stemmed, stopwords removed), so a query word
here is processed exactly as it is for every other model.
"""

import numpy as np

from .index import PoseIndex
from .text import preprocess

# Number of latent concepts, the k in TruncatedSVD(n_components=k).
DEFAULT_K = 50


class TfidfMatrix:
    """The document-term TF-IDF matrix X (N documents × M terms) of one index."""

    def __init__(self, index: PoseIndex):
        self.index = index
        self.doc_ids = list(index.doc_ids)
        self.terms = sorted(index.postings)
        self.col = {t: j for j, t in enumerate(self.terms)}
        N = index.N
        self.idf = np.array(
            [np.log((1 + N) / (1 + index.df(t))) + 1 for t in self.terms]
        )

        X = np.zeros((N, len(self.terms)))
        for i, doc_id in enumerate(self.doc_ids):
            for term in index.doc_terms[doc_id]:
                X[i, self.col[term]] += 1          # raw term frequency
        X *= self.idf
        self.X = _l2_rows(X)

    def query_vector(self, query: str) -> np.ndarray:
        """The query as one TF-IDF row, built exactly like a document row.
        Words outside the vocabulary contribute nothing."""
        q = np.zeros(len(self.terms))
        for term in preprocess(query):
            j = self.col.get(term)
            if j is not None:
                q[j] += 1
        return _l2_rows((q * self.idf)[None, :])[0]


def truncated_svd(A: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The k-component SVD of A: (U_k, σ_k, V_kᵀ), largest singular values first.

    k is capped at rank(A) - 1 — TruncatedSVD's own limit, and the point at
    which "keep the top k" stops discarding anything.
    """
    U, s, Vt = np.linalg.svd(A, full_matrices=False)
    k = max(1, min(k, len(s) - 1))
    return U[:, :k], s[:k], Vt[:k, :]


def cosine(vectors: np.ndarray, q: np.ndarray) -> np.ndarray:
    """Cosine similarity between q and every row of ``vectors``; 0 for a zero vector."""
    norms = np.linalg.norm(vectors, axis=1) * np.linalg.norm(q)
    dots = vectors @ q
    return np.divide(dots, norms, out=np.zeros_like(dots), where=norms > 0)


def _l2_rows(A: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(A, axis=1, keepdims=True)
    return np.divide(A, norms, out=np.zeros_like(A), where=norms > 0)


def distinct_terms(query: str) -> list[str]:
    """The query's index terms, each once, in query order."""
    return list(dict.fromkeys(preprocess(query)))


def term_evidence(index: PoseIndex, terms: list[str], doc_id: int) -> list[dict]:
    """Per query word: how common it is, and whether this document literally
    contains it. In a concept-space model a document can rank highly without
    containing a single query word, and this table is where that shows."""
    rows = []
    for term in terms:
        tf = index.tf(term, doc_id)
        rows.append({
            "term": term,
            "df": index.df(term),
            "tf": tf,
            "matched": tf > 0,
            "contribution": 0.0,   # a concept-space score does not split by word
        })
    return rows
