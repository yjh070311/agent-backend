import pytest

from app.services.retrieval import Document, InMemoryRetriever, cosine


def make_retriever() -> InMemoryRetriever:
    retriever = InMemoryRetriever()
    retriever.add(Document("q1", "RAG 检索增强生成", [0.9, 0.1, 0.0]))
    retriever.add(Document("q2", "FastAPI 依赖注入", [0.2, 0.9, 0.1]))
    retriever.add(Document("q3", "今天食堂吃什么", [0.0, 0.1, 0.9]))
    return retriever


def test_search_returns_most_similar_first():
    results = make_retriever().search([1.0, 0.0, 0.0], top_k=2)
    assert [doc.id for doc, _ in results] == ["q1", "q2"]


def test_min_score_filters_weak_matches():
    results = make_retriever().search([1.0, 0.0, 0.0], top_k=3, min_score=0.5)
    assert [doc.id for doc, _ in results] == ["q1"]


def test_dimension_mismatch_raises():
    with pytest.raises(ValueError):
        make_retriever().search([1.0, 0.0])


def test_empty_retriever_returns_empty_list():
    assert InMemoryRetriever().search([1.0]) == []


def test_zero_vector_scores_zero():
    assert cosine([0.0, 0.0], [1.0, 1.0]) == 0.0


def test_top_k_must_be_positive():
    with pytest.raises(ValueError):
        make_retriever().search([1.0, 0.0, 0.0], top_k=0)