import pytest

from app.services.evaluation import EVAL_CASES, evaluate


def perfect_search(query: str, top_k: int) -> list[dict]:
    for case in EVAL_CASES:
        if case.query == query:
            return [{"id": case.expected_ids[0]}]
    return []


def test_perfect_search_scores_one():
    result = evaluate(perfect_search, top_k=3)
    assert result["recall_at_k"] == 1.0
    assert result["mrr"] == 1.0


def test_empty_results_score_zero():
    result = evaluate(lambda query, k: [], top_k=3)
    assert result["recall_at_k"] == 0.0
    assert result["mrr"] == 0.0


def test_second_place_gives_half_mrr():
    def second_place(query: str, top_k: int) -> list[dict]:
        for case in EVAL_CASES:
            if case.query == query:
                return [{"id": "noise"}, {"id": case.expected_ids[0]}]
        return []

    result = evaluate(second_place, top_k=3)
    assert result["recall_at_k"] == 1.0
    assert result["mrr"] == 0.5


def test_top_k_must_be_positive():
    with pytest.raises(ValueError):
        evaluate(perfect_search, top_k=0)