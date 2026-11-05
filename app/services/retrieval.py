"""内存向量检索：RAG 的最小内核。

为什么先自己实现一遍：
    向量库（Chroma/pgvector）本质上就是「存向量 + 算相似度 + 取 top-k」。
    先写 40 行看清内核，再换 Chroma 时你知道它替你做了什么。
"""

import math
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Document:
    """一条可检索的知识。"""

    id: str
    text: str
    vector: list[float]
    metadata: dict[str, Any] = field(default_factory=dict)


def cosine(a: list[float], b: list[float]) -> float:
    """余弦相似度，范围 [-1, 1]。"""
    if len(a) != len(b):
        raise ValueError(f"向量维度不一致：{len(a)} vs {len(b)}")

    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


class InMemoryRetriever:
    """最小检索器：add + search。"""

    def __init__(self) -> None:
        self._docs: list[Document] = []

    def __len__(self) -> int:
        return len(self._docs)

    def add(self, doc: Document) -> None:
        if self._docs and len(doc.vector) != len(self._docs[0].vector):
            raise ValueError(
                f"新增文档维度 {len(doc.vector)} 与已有 {len(self._docs[0].vector)} 不一致"
            )
        self._docs.append(doc)

    def search(
        self,
        query_vector: list[float],
        top_k: int = 3,
        min_score: float = 0.0,
    ) -> list[tuple[Document, float]]:
        """返回 [(doc, score), ...]，按分数从高到低。"""
        if top_k <= 0:
            raise ValueError("top_k 必须大于 0")
        if not self._docs:
            return []
        if len(query_vector) != len(self._docs[0].vector):
            raise ValueError(
                f"查询维度 {len(query_vector)} 与文档维度 {len(self._docs[0].vector)} 不一致"
            )

        scored = [(doc, cosine(query_vector, doc.vector)) for doc in self._docs]
        filtered = [(doc, score) for doc, score in scored if score >= min_score]
        filtered.sort(key=lambda item: item[1], reverse=True)
        return filtered[:top_k]