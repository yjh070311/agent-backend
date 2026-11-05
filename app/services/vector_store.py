"""向量库适配层：同一接口，内存 / Chroma 可换。"""

from typing import Any, Protocol

from app.services.embedding import Embedder
from app.services.retrieval import Document


class Retriever(Protocol):
    """检索器统一接口。"""

    def add_many(self, documents: list[Document]) -> None: ...

    def search(
        self,
        query_vector: list[float],
        top_k: int = 3,
        min_score: float = 0.0,
        where: dict[str, Any] | None = None,
    ) -> list[tuple[Document, float]]: ...

    def count(self) -> int: ...


class ChromaRetriever:
    """基于 Chroma 的持久化检索。"""

    def __init__(self, path: str, collection_name: str = "interview_questions") -> None:
        import chromadb  # 延迟导入：没装时 memory 模式仍然可用

        self._client = chromadb.PersistentClient(path=path)
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},  # 距离 = 1 - 余弦相似度
        )

    def add_many(self, documents: list[Document]) -> None:
        if not documents:
            return
        self._collection.upsert(
            ids=[doc.id for doc in documents],
            documents=[doc.text for doc in documents],
            embeddings=[doc.vector for doc in documents],
            metadatas=[doc.metadata or {} for doc in documents],
        )

    def search(
        self,
        query_vector: list[float],
        top_k: int = 3,
        min_score: float = 0.0,
        where: dict[str, Any] | None = None,
    ) -> list[tuple[Document, float]]:
        result = self._collection.query(
            query_embeddings=[query_vector],
            n_results=top_k,
            where=where,
            include=["documents", "metadatas", "distances"],
        )

        ids = result.get("ids", [[]])[0]
        texts = result.get("documents", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0] or [{}] * len(ids)
        distances = result.get("distances", [[]])[0]

        hits: list[tuple[Document, float]] = []
        for doc_id, text, metadata, distance in zip(ids, texts, metadatas, distances):
            score = 1.0 - float(distance)   # 距离换回相似度
            if score >= min_score:
                hits.append(
                    (
                        Document(id=doc_id, text=text or "", vector=[], metadata=metadata or {}),
                        score,
                    )
                )
        return hits

    def count(self) -> int:
        return int(self._collection.count())