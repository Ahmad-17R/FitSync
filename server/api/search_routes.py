"""REST API for the pose-guide retrieval module (``ir/``).

Separate router from the yoga WebSocket: retrieval is request/response and
stateless, and nothing here touches a live session.
"""

from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from ir.boolean import boolean_search
from ir.evaluate import evaluate
from ir.extended_boolean import extended_boolean_expression, extended_boolean_search, positive_words
from ir.fuzzy import fuzzy_expression, fuzzy_search
from ir.fusion import reciprocal_rank_fusion, weighted_fusion
from ir.gvsm import gvsm_search
from ir.index import PoseIndex, Region, get_index
from ir.kb_evaluate import kb_evaluate
from ir.knowledge_base import get_kb_index
from ir.lsi import lsi_search
from ir.ranking import bim_search, bm25_search, bm25f_search, query_terms
from ir.structured import structured_search

router = APIRouter(prefix="/search", tags=["search"])

RankedModel = Literal["bim", "bim_feedback", "bm25", "bm25f", "fuzzy", "extended_boolean", "gvsm", "lsi", "rrf_lsi_extended", "weighted_lsi_extended"]
Model = Literal["boolean", "bim", "bim_feedback", "bm25", "bm25f", "fuzzy", "extended_boolean", "gvsm", "lsi", "rrf_lsi_extended", "weighted_lsi_extended"]

# guides: the 30 hand-written pose guides. kb: the 107-pose knowledge base CSV.
Corpus = Literal["guides", "kb"]

_RANKED = {
    "bim": lambda q, ix: bim_search(q, ix),
    "bim_feedback": lambda q, ix: bim_search(q, ix, feedback=True),
    "bm25": bm25_search,
    "bm25f": bm25f_search,
    "fuzzy": fuzzy_search,                      # adjacent words = fuzzy AND (min)
    "extended_boolean": extended_boolean_search,
    "gvsm": gvsm_search,                        # cosine in SVD concept space (k = 50)
    "lsi": lsi_search,
}

# The two operator-aware models parse AND / OR / NOT themselves. For them the
# displayed expression is the parsed tree, and the words highlighted in
# snippets are only the positive ones: an excluded word lighting up in a result
# would read as the reason it matched.
_EXPRESSIONS = {
    "fuzzy": fuzzy_expression,
    "extended_boolean": extended_boolean_expression,
}

MAX_QUERY_LENGTH = 200


def _check(q: str) -> str:
    q = q.strip()
    if not q:
        raise HTTPException(status_code=400, detail="Empty query")
    if len(q) > MAX_QUERY_LENGTH:
        raise HTTPException(status_code=400, detail="Query too long")
    return q


def _index(corpus: str) -> PoseIndex:
    return get_kb_index() if corpus == "kb" else get_index()


def _best_sentence(index: PoseIndex, doc_id: int, terms: list[str]) -> str | None:
    """The sentence of a guide sharing the most query terms — the snippet.

    Ties go to the earlier sentence, so a match in the name or overview wins
    over the same match buried in the cautions.
    """
    wanted = set(terms)
    best: tuple[int, Region] | None = None
    for r in index.regions:
        if r.doc_id != doc_id or r.list_name != "sentence":
            continue
        present = sum(
            1 for t in wanted
            if any(r.start <= p <= r.end for p in index.positions.get(t, {}).get(doc_id, []))
        )
        if present and (best is None or present > best[0]):
            best = (present, r)
    return best[1].text if best else None


def run_model(model: str, q: str, limit: int | None, corpus: str = "guides", boolean_q: str | None = None) -> dict:
    index = _index(corpus)
    if model == "boolean":
        try:
            result = boolean_search(q, index)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "model": model,
            "corpus": corpus,
            "query": q,
            "expression": result.expression,
            "terms": result.terms,
            "ranked": False,
            "total": len(result.doc_ids),
            "results": [
                {"doc": index.summary(d), "score": None, "terms": [],
                 "snippet": _best_sentence(index, d, result.terms)}
                for d in result.doc_ids[:limit]
            ],
        }

    if model in ("rrf_lsi_extended", "weighted_lsi_extended"):
        expression = boolean_q or q
        try:
            lsi = lsi_search(q, index)
            extended = extended_boolean_search(expression, index)
            ranked = (reciprocal_rank_fusion({"LSI": lsi, "Extended Boolean": extended})
                      if model == "rrf_lsi_extended"
                      else weighted_fusion(lsi, extended, index.doc_ids, a=0.8))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        terms = query_terms(q)
        return {
            "model": model, "corpus": corpus, "query": q,
            "expression": expression, "terms": terms, "ranked": True,
            "total": len(ranked),
            "results": [
                {"doc": index.summary(s.doc_id), "score": s.score, "terms": s.terms,
                 "snippet": _best_sentence(index, s.doc_id, terms)}
                for s in ranked[:limit]
            ],
        }

    try:
        ranked = _RANKED[model](q, index)
        expression = _EXPRESSIONS[model](q) if model in _EXPRESSIONS else None
    except ValueError as exc:  # malformed AND / OR / NOT syntax
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    terms = query_terms(" ".join(positive_words(q))) if model in _EXPRESSIONS else query_terms(q)
    return {
        "model": model,
        "corpus": corpus,
        "query": q,
        "expression": expression,
        "terms": terms,
        "ranked": True,
        "total": len(ranked),
        "results": [
            {"doc": index.summary(s.doc_id), "score": s.score, "terms": s.terms,
             "snippet": _best_sentence(index, s.doc_id, terms)}
            for s in ranked[:limit]
        ],
    }


@router.get("")
async def search(
    q: str = Query(..., description="Query text, or a Boolean expression for model=boolean"),
    model: Model = "bm25f",
    limit: int | None = Query(None, ge=1, description="Omit to return every matching guide"),
    corpus: Corpus = "guides",
    boolean: str | None = Query(None, description="Boolean expression used by fusion and operator-aware models"),
):
    """Search the pose guides (or the 107-pose knowledge base) with one retrieval
    model. Returns every match by default — the corpus is small, and the page
    shows the full ranking."""
    return run_model(model, _check(q), limit, corpus, boolean)


@router.get("/compare")
async def compare(
    q: str = Query(..., description="Free-text query for the ranked models"),
    boolean: str | None = Query(None, description="Boolean form for the set models (Boolean, extended Boolean); defaults to the terms ANDed"),
    limit: int = Query(5, ge=1, le=30),
    corpus: Corpus = "guides",
):
    """The same information need through every model, side by side."""
    q = _check(q)
    boolean_q = _check(boolean) if boolean else q
    return {
        "query": q,
        "boolean": boolean_q,
        "models": [run_model("boolean", boolean_q, limit, corpus)]
        # Extended Boolean is a set model too, so it gets the expression; the
        # others, fuzzy included, get the plain words.
        + [run_model(m, boolean_q if m == "extended_boolean" else q, limit, corpus,
                     boolean_q if m in ("rrf_lsi_extended", "weighted_lsi_extended") else None)
           for m in (*_RANKED, "rrf_lsi_extended", "weighted_lsi_extended")],
    }


@router.get("/structured")
async def structured(q: str = Query(..., description="e.g. 'cautions CONTAINING knee' or 'knee ... ankle WITHIN fault'")):
    """Region queries over non-overlapped and overlapped lists."""
    try:
        return structured_search(_check(q), get_index())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/benchmarks")
async def benchmarks():
    """Judged queries and every model's metrics on them."""
    return evaluate()


@router.get("/benchmarks/kb")
async def benchmarks_kb():
    """Fuzzy, extended Boolean, GVSM, LSI and fusion on the 107-pose knowledge base:
    accuracy, precision, recall and F1 over 35 judged queries, plus the
    robustness checks. Computed once (a few seconds), then cached."""
    return kb_evaluate()


@router.get("/docs/{slug}")
async def document(slug: str, corpus: Corpus = "guides"):
    """One full pose guide."""
    for doc in _index(corpus).documents:
        if doc["slug"] == slug:
            return doc
    raise HTTPException(status_code=404, detail="No such pose guide")
