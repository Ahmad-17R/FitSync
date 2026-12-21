from ir.fusion import minmax_score, reciprocal_rank_fusion, weighted_fusion
from ir.fusion_evaluate import paired_permutation_test
from ir.ranking import ScoredDoc


def test_reciprocal_rank_fusion_k60():
    rankings = {
        "A": [ScoredDoc(1, 0.9), ScoredDoc(2, 0.8)],
        "B": [ScoredDoc(2, 1.0), ScoredDoc(1, 0.7)],
    }
    fused = reciprocal_rank_fusion(rankings, k=60)
    # Docs 1 and 2 each get 1/61 + 1/62: an exact tie, broken by doc id.
    assert [r.doc_id for r in fused] == [1, 2]
    assert fused[0].score == fused[1].score == round(1 / 61 + 1 / 62, 8)


def test_reciprocal_rank_fusion_tie_is_by_doc_id():
    rankings = {
        "A": [ScoredDoc(5, 1.0)],
        "B": [ScoredDoc(3, 1.0)],
    }
    fused = reciprocal_rank_fusion(rankings, k=60)
    assert [r.doc_id for r in fused] == [3, 5]


def test_reciprocal_rank_fusion_rewards_agreement():
    rankings = {
        "A": [ScoredDoc(1, 1.0), ScoredDoc(2, 0.5)],
        "B": [ScoredDoc(3, 1.0), ScoredDoc(2, 0.5)],
    }
    # Doc 2 is second in both lists; 2/62 beats a single 1/61.
    assert reciprocal_rank_fusion(rankings, k=60)[0].doc_id == 2


def test_minmax_constant_scores_are_all_zero():
    assert minmax_score({1: 0.4, 2: 0.4}) == {1: 0.0, 2: 0.0}
    assert minmax_score({1: 2.0, 2: 1.0, 3: 0.0}) == {1: 1.0, 2: 0.5, 3: 0.0}


def test_weighted_fusion_honours_weight():
    # LSI prefers doc 2; Extended Boolean retrieves only doc 1.
    lsi = [ScoredDoc(2, 0.9), ScoredDoc(1, 0.6), ScoredDoc(3, 0.1)]
    extended = [ScoredDoc(1, 1.0)]
    ids = [1, 2, 3]

    assert weighted_fusion(lsi, extended, ids, a=1.0)[0].doc_id == 2
    assert weighted_fusion(lsi, extended, ids, a=0.0)[0].doc_id == 1
    # a = 0.5: doc 1 = 0.5*0.625 + 0.5*1 beats doc 2 = 0.5*1 + 0.
    assert weighted_fusion(lsi, extended, ids, a=0.5)[0].doc_id == 1


def test_weighted_fusion_absent_documents_score_zero():
    fused = weighted_fusion([ScoredDoc(1, 1.0), ScoredDoc(2, 0.5)], [], [1, 2, 3], a=1.0)
    assert {r.doc_id: r.score for r in fused}[3] == 0.0


def test_permutation_test_detects_consistent_gain_only():
    assert paired_permutation_test([0.1] * 20, permutations=2000)["p_value"] < 0.01
    assert paired_permutation_test([0.1, -0.1] * 10, permutations=2000)["p_value"] > 0.5
