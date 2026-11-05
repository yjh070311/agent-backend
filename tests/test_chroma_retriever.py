import pytest

from app.services.embedding import HashingEmbedder
from app.services.knowledge_base import build_documents

pytest.importorskip("chromadb")

from app.services.vector_store import ChromaRetriever  # noqa: E402


@pytest.fixture()
def retriever(tmp_path) -> ChromaRetriever:
    store = ChromaRetriever(path=str(tmp_path / "chroma"))
    store.add_many(build_documents(HashingEmbedder(dim=128)))
    return store


def test_add_and_count(retriever):
    assert retriever.count() == 8


def test_search_returns_relevant_first(retriever):
    hits = retriever.search(HashingEmbedder(dim=128).embed_one("检索增强生成"), top_k=3)
    assert hits
    assert "RAG" in hits[0][0].text or "chunk" in hits[0][0].text


def test_persistence_across_reopen(tmp_path):
    path = str(tmp_path / "chroma")
    ChromaRetriever(path=path).add_many(build_documents(HashingEmbedder(dim=128)))
    assert ChromaRetriever(path=path).count() == 8


def test_where_filter(retriever):
    hits = retriever.search(
        HashingEmbedder(dim=128).embed_one("依赖注入"),
        top_k=5,
        where={"skill": "FastAPI"},
    )
    assert hits
    assert all(hit[0].metadata.get("skill") == "FastAPI" for hit in hits)