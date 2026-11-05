import pytest

from app.services.embedding import HashingEmbedder
from app.services.knowledge_base import build_retriever
from app.services.rag import RagService


@pytest.fixture()
def service() -> RagService:
    embedder = HashingEmbedder(dim=128)
    return RagService(build_retriever(embedder), embedder)


def test_embedding_is_deterministic_and_normalized():
    embedder = HashingEmbedder(dim=64)
    first = embedder.embed_one("什么是 RAG")
    second = embedder.embed_one("什么是 RAG")
    assert first == second
    norm = sum(value * value for value in first) ** 0.5
    assert abs(norm - 1.0) < 1e-6


def test_different_text_gives_different_vector():
    embedder = HashingEmbedder(dim=64)
    assert embedder.embed_one("RAG 检索") != embedder.embed_one("Docker 部署")


def test_search_returns_rag_question_first(service):
    hits = service.search("检索增强生成怎么做", top_k=3)
    assert hits
    assert "RAG" in hits[0]["text"] or "chunk" in hits[0]["text"]


def test_min_score_filters_hits(service):
    hits = service.search("RAG 检索", top_k=5, min_score=0.5)
    assert all(hit["score"] >= 0.5 for hit in hits)


def test_empty_query_raises(service):
    with pytest.raises(ValueError):
        service.search("   ")


def test_top_k_limits_results(service):
    hits = service.search("FastAPI", top_k=2)
    assert len(hits) <= 2
