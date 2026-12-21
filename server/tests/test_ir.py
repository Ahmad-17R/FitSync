"""Retrieval module: each model on a tiny hand-checkable corpus, then the real
corpus and the HTTP endpoints."""

import math

import pytest
from fastapi.testclient import TestClient

from ir.boolean import boolean_search
from ir.evaluate import BENCHMARKS, average_precision, evaluate, precision_at, reciprocal_rank
from ir.index import PoseIndex, get_index
from ir.ranking import bim_search, bm25_search, bm25f_search, bim_weight
from ir.structured import count_overlaps, followed_by, shortest, structured_search
from ir.text import preprocess
from main import app


def _doc(id_, slug, name, overview, steps=(), mistakes=()):
    return {
        "id": id_, "slug": slug, "name": name, "sanskrit": slug.title(),
        "level": "beginner", "category": "standing", "trackable": False,
        "body_parts": [], "overview": overview, "steps": list(steps),
        "benefits": "", "cautions": "",
        "mistakes": [{"mistake": m, "correction": c} for m, c in mistakes],
    }


@pytest.fixture(scope="module")
def tiny():
    return PoseIndex([
        _doc(1, "a", "Alpha", "knee knee knee strong legs"),
        _doc(2, "b", "Beta", "knee balance"),
        _doc(3, "c", "Gamma", "balance focus calm calm calm calm calm calm calm calm calm calm"),
        _doc(4, "d", "Delta", "arms reach high",
             mistakes=[("Knee bent", "Keep the knee over the ankle")]),
    ])


# --------------------------------------------------------------------------- #
# Text
# --------------------------------------------------------------------------- #

def test_preprocess_stems_and_drops_stopwords():
    assert preprocess("Bending the knees") == ["bend", "knee"]


def test_domain_stopwords_are_removed():
    assert preprocess("Tree Pose yoga") == ["tree"]


# --------------------------------------------------------------------------- #
# Boolean
# --------------------------------------------------------------------------- #

def test_boolean_and_or_not(tiny):
    assert boolean_search("knee AND balance", tiny).doc_ids == [2]
    assert boolean_search("knee OR calm", tiny).doc_ids == [1, 2, 3, 4]
    assert boolean_search("knee NOT balance", tiny).doc_ids == [1, 4]


def test_boolean_adjacent_terms_mean_and(tiny):
    assert boolean_search("knee balance", tiny).doc_ids == [2]


def test_boolean_precedence_and_parentheses(tiny):
    # AND binds tighter than OR.
    assert boolean_search("calm OR knee AND arms", tiny).doc_ids == [3, 4]
    assert boolean_search("(calm OR knee) AND arms", tiny).doc_ids == [4]


def test_boolean_field_restriction(tiny):
    assert boolean_search("mistakes:knee", tiny).doc_ids == [4]


@pytest.mark.parametrize("bad", ["knee AND", "(knee", "knee )", "colour:red"])
def test_boolean_rejects_malformed_queries(tiny, bad):
    with pytest.raises(ValueError):
        boolean_search(bad, tiny)


# --------------------------------------------------------------------------- #
# BIM
# --------------------------------------------------------------------------- #

def test_bim_weight_matches_formula():
    assert bim_weight(30, 3) == pytest.approx(math.log((30 - 3 + 0.5) / 3.5))
    # A term in most of the collection is evidence against relevance.
    assert bim_weight(30, 25) < 0


def test_bim_ignores_term_frequency(tiny):
    """Doc 1 says 'knee' three times, doc 2 once: BIM cannot tell them apart."""
    scores = {s.doc_id: s.score for s in bim_search("knee", tiny)}
    assert scores[1] == scores[2]


def test_bim_feedback_reestimates_probabilities(tiny):
    plain = bim_search("balance focus", tiny)
    fed = bim_search("balance focus", tiny, feedback=True)
    assert [t["p"] for t in plain[0].terms] != [t["p"] for t in fed[0].terms]


# --------------------------------------------------------------------------- #
# BM25
# --------------------------------------------------------------------------- #

def test_bm25_rewards_term_frequency(tiny):
    scores = {s.doc_id: s.score for s in bm25_search("knee", tiny)}
    assert scores[1] > scores[2]


def test_bm25_saturates_term_frequency(tiny):
    """Three occurrences score well under three times one occurrence."""
    one = next(t for s in bm25_search("knee", tiny) if s.doc_id == 2 for t in s.terms)
    three = next(t for s in bm25_search("knee", tiny) if s.doc_id == 1 for t in s.terms)
    assert three["contribution"] < 3 * one["contribution"]


def test_bm25_penalises_long_documents(tiny):
    """Doc 2 and doc 3 each say 'balance' once; doc 3 is much longer."""
    scores = {s.doc_id: s.score for s in bm25_search("balance", tiny)}
    assert scores[2] > scores[3]


def test_bm25_with_b_zero_ignores_length(tiny):
    scores = {s.doc_id: s.score for s in bm25_search("balance", tiny, b=0.0)}
    assert scores[2] == pytest.approx(scores[3])


def test_bm25f_weights_the_name_field(tiny):
    top = bm25f_search("delta knee", tiny)[0]
    assert top.doc_id == 4
    assert "name" in next(t for t in top.terms if t["term"] == "delta")["fields"]


# --------------------------------------------------------------------------- #
# Structured: non-overlapped and overlapped lists
# --------------------------------------------------------------------------- #

def test_non_overlapped_region_query(tiny):
    result = structured_search("fault CONTAINING ankle", tiny)
    assert [d["doc"]["id"] for d in result["documents"]] == [4]
    assert result["documents"][0]["regions"][0]["text"].startswith("Knee bent.")
    assert result["overlapping_pairs"] == 0


def test_regions_within_one_list_never_overlap():
    index = get_index()
    for list_name in ("section", "fault", "sentence"):
        for doc_id in index.doc_ids:
            spans = sorted(
                (r.start, r.end) for r in index.regions
                if r.doc_id == doc_id and r.list_name == list_name
            )
            for (_, end), (start, _) in zip(spans, spans[1:]):
                assert end < start, (list_name, doc_id)


def test_within_restricts_to_an_outer_list():
    index = get_index()
    everywhere = structured_search("sentence CONTAINING arms", index)["total_regions"]
    steps_only = structured_search("sentence CONTAINING arms WITHIN steps", index)
    assert 0 < steps_only["total_regions"] < everywhere
    assert all(r["label"] == "steps" for d in steps_only["documents"] for r in d["regions"])


def test_overlapped_spans_can_overlap(tiny):
    # Doc 1: "knee knee knee strong legs" -> three spans ending at "leg".
    spans = [s for s in followed_by(tiny, "knee", "leg") if s.doc_id == 1]
    assert len(spans) == 3
    assert count_overlaps(spans) == 3
    assert len(shortest(spans)) == 1


@pytest.mark.parametrize("bad", ["knee", "nowhere CONTAINING knee", "knee bent ... ankle",
                                  "fault CONTAINING the"])
def test_structured_rejects_malformed_queries(tiny, bad):
    with pytest.raises(ValueError):
        structured_search(bad, tiny)


# --------------------------------------------------------------------------- #
# Real corpus and evaluation
# --------------------------------------------------------------------------- #

def test_corpus_covers_every_live_pose():
    from exercises.yoga_registry import SUPPORTED_YOGA_LABELS
    trackable = {d["slug"] for d in get_index().documents if d["trackable"]}
    assert trackable == set(SUPPORTED_YOGA_LABELS)


def test_coach_corrections_are_in_the_guides():
    """Every correction the server can speak appears in its pose's guide, so a
    query built from a live correction can find the guide that explains it."""
    import ast
    from pathlib import Path

    source = (Path(__file__).parent.parent / "exercises" / "yoga_poses.py").read_text()
    spoken = {
        node.args[0].value
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "append"
        and getattr(node.func.value, "id", "") == "c"
    }
    in_guides = {m["correction"] for d in get_index().documents for m in d["mistakes"]}
    assert spoken - in_guides == set()


def test_metrics():
    assert precision_at(["a", "x", "b"], {"a", "b"}, 3) == pytest.approx(2 / 3)
    assert average_precision(["a", "x", "b"], {"a", "b"}) == pytest.approx((1 + 2 / 3) / 2)
    assert reciprocal_rank(["x", "a"], {"a"}) == 0.5


def test_benchmark_relevance_judgements_name_real_guides():
    slugs = {d["slug"] for d in get_index().documents}
    for bench in BENCHMARKS:
        assert bench.relevant <= slugs, bench.id


def test_bm25_beats_bim_on_the_benchmarks():
    """The comparison the presentation rests on. If a corpus edit flips it, the
    slides are wrong, and this is where that shows up."""
    summary = evaluate()["summary"]
    assert summary["BM25"]["MAP"] > summary["BIM"]["MAP"]
    assert summary["BM25F"]["MRR"] == 1.0


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #

client = TestClient(app)


def test_search_endpoint_explains_scores():
    r = client.get("/api/search", params={"q": "standing leg bent tree", "model": "bm25f"})
    assert r.status_code == 200
    body = r.json()
    assert body["results"][0]["doc"]["slug"] == "tree"
    assert body["results"][0]["terms"]
    assert body["results"][0]["snippet"]


def test_boolean_endpoint_is_unranked():
    r = client.get("/api/search", params={"q": "hamstring AND stretch", "model": "boolean"})
    body = r.json()
    assert body["ranked"] is False
    assert all(res["score"] is None for res in body["results"])


def test_compare_endpoint_runs_every_model():
    r = client.get("/api/search/compare", params={"q": "arms overhead"})
    assert [m["model"] for m in r.json()["models"]] == [
        "boolean", "bim", "bim_feedback", "bm25", "bm25f", "fuzzy", "extended_boolean",
        "gvsm", "lsi", "rrf_lsi_extended", "weighted_lsi_extended"]


def test_structured_endpoint_and_errors():
    assert client.get("/api/search/structured", params={"q": "cautions CONTAINING knee"}).status_code == 200
    assert client.get("/api/search/structured", params={"q": "knee"}).status_code == 400
    assert client.get("/api/search", params={"q": "knee AND", "model": "boolean"}).status_code == 400
    assert client.get("/api/search", params={"q": "   "}).status_code == 400


def test_doc_endpoint():
    assert client.get("/api/search/docs/tree").json()["sanskrit"] == "Vrksasana"
    assert client.get("/api/search/docs/nope").status_code == 404


def test_every_coach_correction_retrieves_its_own_guide_first():
    """The session summary links each correction to /search with the pose name
    and the correction as the query. That link is only useful if it lands on
    the right guide, for every correction the coach can give."""
    index = get_index()
    for doc in index.documents:
        if not doc["trackable"]:
            continue
        for m in doc["mistakes"]:
            top = bm25f_search(f"{doc['name']} {m['correction']}", index)[0]
            assert index.by_id[top.doc_id]["slug"] == doc["slug"], m["correction"]


def test_search_returns_every_ranked_guide_by_default():
    body = client.get("/api/search", params={"q": "gentle stretch lower back", "model": "bm25f"}).json()
    assert body["total"] > 10
    assert len(body["results"]) == body["total"]
    capped = client.get("/api/search", params={"q": "gentle stretch lower back", "limit": 3}).json()
    assert len(capped["results"]) == 3


# --------------------------------------------------------------------------- #
# Fuzzy model
# --------------------------------------------------------------------------- #

from ir.extended_boolean import extended_boolean_search
from ir.fuzzy import fuzzy_search, membership
from ir.ranking import ScoredDoc


def _fuzzy_scores(query):
    return {s.doc_id: s.score for s in fuzzy_search(query, get_index(), keep_zero=True)}


def _mu(stem):
    return membership(get_index(), stem)


def test_fuzzy_and_is_min_of_memberships():
    index = get_index()
    tree, balance = _mu("tree"), _mu("balanc")
    scores = _fuzzy_scores("tree AND balance")
    for doc_id in index.doc_ids:
        expected = min(tree.get(doc_id, 0.0), balance.get(doc_id, 0.0))
        assert scores[doc_id] == pytest.approx(expected, abs=1e-4)
    # Adjacent words default to AND.
    assert _fuzzy_scores("tree balance") == scores


def test_fuzzy_or_is_max_of_memberships():
    index = get_index()
    tree, balance = _mu("tree"), _mu("balanc")
    scores = _fuzzy_scores("tree OR balance")
    for doc_id in index.doc_ids:
        expected = max(tree.get(doc_id, 0.0), balance.get(doc_id, 0.0))
        assert scores[doc_id] == pytest.approx(expected, abs=1e-4)


def test_fuzzy_not_flips_membership():
    index = get_index()
    knee = _mu("knee")
    scores = _fuzzy_scores("NOT knee")
    for doc_id in index.doc_ids:
        assert scores[doc_id] == pytest.approx(1.0 - knee.get(doc_id, 0.0), abs=1e-4)


@pytest.mark.parametrize("query", ["tree", "hamstring stretch", "balance OR focus",
                                   "NOT knee", "(gentle OR calm) AND NOT intermediate"])
def test_fuzzy_scores_every_doc_between_zero_and_one(query):
    scores = _fuzzy_scores(query)
    assert len(scores) == 30
    assert all(0.0 <= s <= 1.0 for s in scores.values())


def test_fuzzy_perfect_single_term_match_beats_unrelated_guide():
    index = get_index()
    by_slug = {d["slug"]: d["id"] for d in index.documents}
    scores = _fuzzy_scores("tree")
    assert scores[by_slug["tree"]] == 1.0
    assert scores[by_slug["tree"]] > scores[by_slug["corpse"]]


def test_fuzzy_hides_zero_scores_by_default():
    assert [s.score for s in fuzzy_search("tree", get_index())] == [1.0]


# --------------------------------------------------------------------------- #
# Extended Boolean model
# --------------------------------------------------------------------------- #

def _ext_slugs(query):
    index = get_index()
    return [index.by_id[s.doc_id]["slug"] for s in extended_boolean_search(query, index)]


def test_extended_boolean_tree_and_balance_returns_tree():
    assert _ext_slugs("tree AND balance") == ["tree"]


def test_extended_boolean_not_cautions_excludes_guides_whose_cautions_match():
    """`cautions` is a field, not a word in the text, so the exclusion is
    field-scoped: drop every guide whose cautions mention the knee."""
    index = get_index()
    knee_cautions = set(index.posting("knee", "cautions"))
    kept = {s.doc_id for s in extended_boolean_search("balance NOT cautions:knee", index)}
    assert kept, "expected some balance guides without knee cautions"
    assert not kept & knee_cautions
    assert kept == set(index.posting("balanc")) - knee_cautions


def test_extended_boolean_or_inside_and_is_non_empty():
    index = get_index()
    results = extended_boolean_search("(beginner OR intermediate) AND balance", index)
    assert results
    expected = (set(index.posting("beginn")) | set(index.posting("intermedi"))) & set(index.posting("balanc"))
    assert {s.doc_id for s in results} == expected


def test_extended_boolean_scores_one_and_orders_by_bm25f():
    index = get_index()
    results = extended_boolean_search("hamstring AND stretch", index)
    assert all(s.score == 1.0 for s in results)
    bm25f_order = [s.doc_id for s in bm25f_search("hamstring stretch", index)]
    assert [s.doc_id for s in results] == [d for d in bm25f_order if d in {s.doc_id for s in results}]


def test_extended_boolean_precedence_not_and_or():
    # NOT binds tighter than AND, AND tighter than OR.
    assert set(_ext_slugs("tree OR cobra AND NOT floor")) == set(_ext_slugs("tree OR (cobra AND (NOT floor))"))


@pytest.mark.parametrize("bad", ["tree AND", "(tree", "tree )", "colour:red"])
def test_new_models_reject_malformed_queries(bad):
    with pytest.raises(ValueError):
        fuzzy_search(bad, get_index())
    with pytest.raises(ValueError):
        extended_boolean_search(bad, get_index())


# --------------------------------------------------------------------------- #
# Shape, API and the slim-server guard
# --------------------------------------------------------------------------- #

def test_new_models_return_scored_docs_with_score_and_terms():
    index = get_index()
    for results in (fuzzy_search("hamstring stretch", index),
                    extended_boolean_search("hamstring AND stretch", index)):
        assert results
        for s in results:
            assert isinstance(s, ScoredDoc)
            assert isinstance(s.score, float)
            assert s.terms and all("term" in t and "contribution" in t and "df" in t for t in s.terms)


def test_compare_endpoint_includes_both_new_models():
    body = client.get("/api/search/compare", params={
        "q": "beginner balance", "boolean": "beginner AND balance NOT floor"}).json()
    models = {m["model"]: m for m in body["models"]}
    assert {"fuzzy", "extended_boolean"} <= models.keys()
    assert models["extended_boolean"]["query"] == "beginner AND balance NOT floor"
    assert models["fuzzy"]["query"] == "beginner balance"


def test_search_endpoint_serves_new_models():
    fz = client.get("/api/search", params={"q": "hamstring stretch", "model": "fuzzy"}).json()
    assert fz["ranked"] and fz["results"][0]["snippet"]
    eb = client.get("/api/search", params={"q": "balance NOT cautions:knee", "model": "extended_boolean"}).json()
    assert eb["expression"] == "(balanc AND NOT cautions:knee)"
    assert "knee" not in eb["terms"]  # excluded words are not highlighted
    assert client.get("/api/search", params={"q": "tree AND", "model": "fuzzy"}).status_code == 400


from pathlib import Path


def test_new_models_add_no_dependencies():
    """test_slim_server.py guards the exercise pipeline; this guards the new
    modules: importing them loads nothing outside the standard library and the
    packages already in requirements.txt."""
    import ast
    import subprocess
    import sys

    code = ("import sys, ir.fuzzy, ir.extended_boolean; "
            "print(sorted({m.split('.')[0] for m in sys.modules}))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         cwd=str(Path(__file__).parent.parent), timeout=60)
    assert out.returncode == 0, out.stderr
    loaded = set(ast.literal_eval(out.stdout))
    for heavy in ("sklearn", "nltk", "scipy", "rank_bm25", "numpy"):
        assert heavy not in loaded, heavy


# --------------------------------------------------------------------------- #
# Fuzzy vs extended Boolean: accuracy, precision, recall, F1
# --------------------------------------------------------------------------- #

from ir.evaluate import (
    EXTRA_BENCHMARKS,
    FUZZY_ALPHA,
    classification_evaluate,
    confusion,
)


def test_confusion_metrics_by_hand():
    # 10 documents; relevant {a, b, c}; retrieved {a, b, x, y}.
    m = confusion({"a", "b", "x", "y"}, {"a", "b", "c"}, 10)
    assert (m["tp"], m["fp"], m["fn"], m["tn"]) == (2, 2, 1, 5)
    assert m["accuracy"] == pytest.approx(7 / 10)
    assert m["precision"] == pytest.approx(2 / 4)
    assert m["recall"] == pytest.approx(2 / 3)
    assert m["f1"] == pytest.approx(2 * 0.5 * (2 / 3) / (0.5 + 2 / 3))


def test_confusion_with_nothing_retrieved():
    m = confusion(set(), {"a"}, 30)
    assert m["precision"] == 0.0 and m["recall"] == 0.0 and m["f1"] == 0.0
    assert m["accuracy"] == pytest.approx(29 / 30)


def test_extra_benchmark_judgements_name_real_guides():
    slugs = {d["slug"] for d in get_index().documents}
    ids = [b.id for b in (*BENCHMARKS, *EXTRA_BENCHMARKS)]
    assert len(ids) == len(set(ids)) == 12
    for bench in EXTRA_BENCHMARKS:
        assert bench.relevant <= slugs, bench.id


def test_classification_covers_both_models_on_every_query():
    result = classification_evaluate()
    assert result["n_queries"] == 12 and result["n_docs"] == 30
    for q in result["queries"]:
        for model in ("Fuzzy", "Extended Boolean"):
            m = q["models"][model]
            assert m["tp"] + m["fp"] + m["fn"] + m["tn"] == 30
            assert m["accuracy"] == pytest.approx((m["tp"] + m["tn"]) / 30)
    for model, scores in result["summary"].items():
        assert set(scores) == {"accuracy", "precision", "recall", "f1"}
        assert all(0.0 <= v <= 1.0 for v in scores.values()), model


def test_fuzzy_retrieves_only_at_or_above_alpha():
    index = get_index()
    result = classification_evaluate(index)
    by_slug = {d["slug"]: d["id"] for d in index.documents}
    for q, bench in zip(result["queries"], (*BENCHMARKS, *EXTRA_BENCHMARKS)):
        scores = {s.doc_id: s.score for s in fuzzy_search(bench.boolean, index, keep_zero=True)}
        retrieved = set(q["models"]["Fuzzy"]["retrieved"])
        expected = {slug for slug, d in by_slug.items() if scores[d] >= FUZZY_ALPHA}
        assert retrieved == expected, q["id"]


def test_extended_boolean_retrieves_its_full_set():
    index = get_index()
    result = classification_evaluate(index)
    for q, bench in zip(result["queries"], (*BENCHMARKS, *EXTRA_BENCHMARKS)):
        own = {index.by_id[s.doc_id]["slug"] for s in extended_boolean_search(bench.boolean, index)}
        assert set(q["models"]["Extended Boolean"]["retrieved"]) == own, q["id"]


def test_benchmarks_endpoint_includes_classification():
    body = client.get("/api/search/benchmarks").json()
    assert set(body["classification"]["summary"]) == {"Fuzzy", "Extended Boolean"}
    assert len(body["classification"]["queries"]) == 12


# --------------------------------------------------------------------------- #
# GVSM and LSI
# --------------------------------------------------------------------------- #

import numpy as np

from ir.gvsm import GVSMModel, gvsm_search
from ir.knowledge_base import LABEL_COLUMNS, get_kb_index, load_rows
from ir.latent import TfidfMatrix, truncated_svd
from ir.lsi import LSIModel, lsi_search


@pytest.fixture(scope="module")
def concepts():
    """Two topics that never share a document word-for-word: 'calm' and
    'relax' co-occur in docs 1-2, 'knee' and 'ankle' in docs 3-4. Doc 5 says
    only 'relax', doc 6 only 'calm'."""
    return PoseIndex([
        _doc(1, "a", "Alpha", "calm relax breathe"),
        _doc(2, "b", "Beta", "calm relax rest"),
        _doc(3, "c", "Gamma", "knee ankle strong"),
        _doc(4, "d", "Delta", "knee ankle balance"),
        _doc(5, "e", "Epsilon", "relax"),
        _doc(6, "f", "Zeta", "calm"),
    ])


def test_tfidf_rows_are_unit_length_and_use_smooth_idf(concepts):
    m = TfidfMatrix(concepts)
    assert np.allclose(np.linalg.norm(m.X, axis=1), 1.0)
    N, df = concepts.N, concepts.df("calm")
    assert m.idf[m.col["calm"]] == pytest.approx(math.log((1 + N) / (1 + df)) + 1)


def test_truncated_svd_caps_k_below_rank():
    U, s, Vt = truncated_svd(np.eye(4), 50)
    assert len(s) == 3 and U.shape == (4, 3) and Vt.shape == (3, 4)


def test_lsi_matches_the_textbook_formula(concepts):
    model = LSIModel(concepts, k=2)
    U, s, Vt = np.linalg.svd(model.tfidf.X, full_matrices=False)
    docs = U[:, :2] * s[:2]
    q = Vt[:2] @ model.tfidf.query_vector("calm")
    expected = docs @ q / (np.linalg.norm(docs, axis=1) * np.linalg.norm(q))
    assert np.allclose(model.scores("calm"), expected)


def test_gvsm_documents_are_weighted_sums_of_term_vectors(concepts):
    model = GVSMModel(concepts, k=2)
    i = concepts.doc_ids.index(1)
    by_hand = sum(model.tfidf.X[i, j] * model.term_vectors[j] for j in range(len(model.tfidf.terms)))
    assert np.allclose(model.doc_vectors[i], by_hand)


def test_lsi_and_gvsm_match_documents_without_a_shared_word(concepts):
    """The point of both models: 'relax' finds the doc that only says 'calm'."""
    for search in (lsi_search, gvsm_search):
        ranked = search("relax", concepts, k=2, keep_zero=True)
        score = {s.doc_id: s.score for s in ranked}
        assert score[6] > 0.9, search.__name__                         # 'calm' only
        assert score[6] > max(score[3], score[4]) + 0.5, search.__name__  # other topic far below
        calm_only = next(s for s in ranked if s.doc_id == 6)
        assert calm_only.terms[0]["matched"] is False
    # LSI puts the other topic at right angles; GVSM, weighting the concept all
    # six docs share ("beginner standing") by σ², leaves it slightly positive.
    assert lsi_search("relax", concepts, k=2, keep_zero=True)[-1].score <= 0.0


@pytest.mark.parametrize("search", [lsi_search, gvsm_search])
def test_latent_models_return_sorted_cosines(search):
    ranked = search("gentle stretch lower back", get_index())
    scores = [s.score for s in ranked]
    assert scores == sorted(scores, reverse=True)
    assert all(0 < s <= 1.0 for s in scores)
    everything = search("gentle stretch lower back", get_index(), keep_zero=True)
    assert len(everything) == get_index().N


@pytest.mark.parametrize("search", [lsi_search, gvsm_search])
def test_latent_models_handle_unknown_words(search):
    assert search("zzzz qqqq", get_index()) == []


# --------------------------------------------------------------------------- #
# Knowledge base corpus
# --------------------------------------------------------------------------- #

def test_knowledge_base_loads_every_row():
    kb = get_kb_index()
    assert kb.N == len(load_rows()) == 107
    assert len({d["slug"] for d in kb.documents}) == kb.N


def test_knowledge_base_keeps_label_columns_out_of_the_index():
    hidden, shown = get_kb_index(), get_kb_index(include_labels=True)
    assert hidden.field_postings["tags"] == {}
    assert shown.field_postings["tags"]
    # 'slouching' appears only in pain_keywords (Mountain Pose's label column).
    assert all("slouching" not in r[c] for r in load_rows() for c in r if c not in LABEL_COLUMNS
               and c != "combined_text")
    assert hidden.df("slouch") == 0 and shown.df("slouch") > 0


def test_search_endpoint_serves_gvsm_and_lsi_on_both_corpora():
    for model in ("gvsm", "lsi"):
        body = client.get("/api/search", params={"q": "open the hips", "model": model}).json()
        assert body["ranked"] and body["corpus"] == "guides" and body["results"]
        kb = client.get("/api/search", params={"q": "open the hips", "model": model, "corpus": "kb"}).json()
        assert kb["corpus"] == "kb" and kb["total"] > 30
        assert kb["results"][0]["doc"]["name"] == "Pigeon Pose"
    assert client.get("/api/search", params={"q": "hips", "model": "lsi", "corpus": "nope"}).status_code == 422


def test_compare_endpoint_includes_every_model():
    body = client.get("/api/search/compare", params={"q": "hip opener", "corpus": "kb"}).json()
    assert [m["model"] for m in body["models"]] == [
        "boolean", "bim", "bim_feedback", "bm25", "bm25f", "fuzzy", "extended_boolean",
        "gvsm", "lsi", "rrf_lsi_extended", "weighted_lsi_extended"]


def test_fusion_search_models():
    for model in ("rrf_lsi_extended", "weighted_lsi_extended"):
        body = client.get("/api/search", params={
            "q": "open the hips", "boolean": "hip AND open", "model": model, "corpus": "kb"
        }).json()
        assert body["ranked"] is True
        assert body["corpus"] == "kb"
        assert body["total"] == len(body["results"])


def test_latent_models_add_no_heavy_dependencies():
    """numpy is already a server dependency; scikit-learn and scipy are not."""
    import ast
    import subprocess
    import sys

    code = ("import sys, ir.gvsm, ir.lsi, ir.kb_evaluate; "
            "print(sorted({m.split('.')[0] for m in sys.modules}))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         cwd=str(Path(__file__).parent.parent), timeout=60)
    assert out.returncode == 0, out.stderr
    loaded = set(ast.literal_eval(out.stdout))
    assert not {"sklearn", "scipy", "nltk"} & loaded


# --------------------------------------------------------------------------- #
# Four-model evaluation on the knowledge base
# --------------------------------------------------------------------------- #

from ir.kb_evaluate import GRID, KB_QUERIES, MODELS, kb_evaluate, relevant_ids


def test_every_kb_query_has_relevant_and_non_relevant_poses():
    kb = get_kb_index()
    for q in KB_QUERIES:
        rel = relevant_ids(q, kb)
        assert 0 < len(rel) < kb.N, q.id


def test_kb_query_ids_are_unique():
    assert len({q.id for q in KB_QUERIES}) == len(KB_QUERIES) == 35


def test_kb_evaluation_confusions_are_consistent():
    result = kb_evaluate()
    assert result["n_docs"] == 107 and result["n_queries"] == 35
    for q in result["queries"]:
        for model in MODELS:
            m = q["models"][model]
            assert m["tp"] + m["fp"] + m["fn"] + m["tn"] == 107
            assert m["tp"] + m["fn"] == len(q["relevant"])
            assert m["tp"] + m["fp"] == len(m["retrieved"])
            assert m["cutoff"] is None if model == "Extended Boolean" else m["cutoff"] in GRID
    for summary in (result["summary"], result["fixed_summary"], result["leakage"]["summary"]):
        assert set(summary) == set(MODELS)
        assert all(0.0 <= v <= 1.0 for s in summary.values() for v in s.values())


def test_kb_evaluation_headline_is_cross_validated_not_tuned_on_itself():
    """The leave-one-out F1 can never beat the best F1 of the sweep, which is
    what tuning the cut-off on the test queries would report."""
    result = kb_evaluate()
    for model in ("Fuzzy", "GVSM", "LSI"):
        best = max(row["f1"] for row in result["sweep"][model])
        assert result["summary"][model]["f1"] <= best + 1e-9


def test_indexing_the_labels_inflates_every_model():
    """The leakage check: with the answer key indexed, ranking quality rises."""
    result = kb_evaluate()
    for model in MODELS:
        assert result["leakage"]["ranked"][model]["MAP"] > result["ranked"][model]["MAP"], model


def test_kb_benchmarks_endpoint():
    body = client.get("/api/search/benchmarks/kb").json()
    assert set(body["summary"]) == set(MODELS)
    assert len(body["queries"]) == 35 and body["k_sweep"] and body["bootstrap"]
    assert body["fusion"]["ranked"]["RRF (LSI + EB)"]["MAP"] > body["fusion"]["ranked"]["LSI"]["MAP"]
    assert len(body["fusion"]["per_query"]) == 35
    assert "RRF (LSI + EB, free text)" in body["fusion"]["ranked"]
    assert "RRF free text vs LSI" in body["fusion"]["significance"]
