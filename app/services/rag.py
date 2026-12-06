"""RAG 检索服务：文本进、带引用的命中出。"""

from app.core.config import Settings
from app.services.embedding import Embedder, HashingEmbedder
from app.services.knowledge_base import build_documents, build_retriever
from app.services.query_rewrite import QueryRewriter
from app.services.retrieval import InMemoryRetriever
from app.services.vector_store import Retriever


class RagService:
    def __init__(
        self,
        retriever: InMemoryRetriever | Retriever,
        embedder: Embedder,
        rewriter: QueryRewriter | None = None,
    ) -> None:
        self._retriever = retriever
        self._embedder = embedder
        self._rewriter = rewriter

    def search(
        self,
        query: str,
        *,
        top_k: int = 3,
        min_score: float = 0.0,
    ) -> list[dict]:
        """检索并返回带引用信息的命中。"""
        if not query.strip():
            raise ValueError("查询不能为空")

        effective_query = (
            self._rewriter.rewrite(query) if self._rewriter is not None else query
        )
        query_vector = self._embedder.embed([effective_query])[0]
        hits = self._retriever.search(query_vector, top_k=top_k, min_score=min_score)
        return [
            {
                "id": doc.id,
                "text": doc.text,
                "score": round(score, 4),
                "metadata": doc.metadata,
            }
            for doc, score in hits
        ]


def build_rag_service(settings: Settings) -> RagService:
    """按配置选择向量后端；VECTOR_BACKEND=chroma 切换。"""
    embedder = HashingEmbedder(dim=256)
    rewriter = QueryRewriter() if settings.query_rewrite else None

    if settings.vector_backend == "chroma":
        from app.services.vector_store import ChromaRetriever

        retriever = ChromaRetriever(path=settings.chroma_path)
        if retriever.count() == 0:
            retriever.add_many(build_documents(embedder))
        return RagService(retriever, embedder, rewriter)

    return RagService(build_retriever(embedder), embedder, rewriter)
