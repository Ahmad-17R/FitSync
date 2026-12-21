from ir.paper_evaluate import _first_relevant_rank, _holm


def test_first_relevant_rank():
    assert _first_relevant_rank([5, 3, 9], {9, 3}) == 2
    assert _first_relevant_rank([5, 3], {7}) is None


def test_holm_is_step_down_and_monotone():
    adjusted = _holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert adjusted["a"] == 0.03          # 3 * 0.01
    assert adjusted["c"] == 0.06          # 2 * 0.03
    assert adjusted["b"] == 0.06          # max(1 * 0.04, previous)
    assert _holm({"x": 0.9, "y": 0.8})["x"] == 1.0


def test_contraindication_check_flags_the_blood_pressure_case():
    from ir.kb_evaluate import KB_QUERIES
    from ir.paper_evaluate import _contraindicated

    row = {"query": next(q for q in KB_QUERIES if q.id == "K19")}
    flagged = _contraindicated([row])[0]
    assert flagged, "Headstand and others list high blood pressure as a contraindication"
