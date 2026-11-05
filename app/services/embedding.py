"""文本向量化。

今天的 v0 用「特征哈希」做本地 embedding：
    字符 n-gram → 哈希到固定维度 → L2 归一化。
它不需要 API、结果确定、能复现，适合把检索管线先跑通。
缺点是只懂字面相似，不懂同义词——W3 换成真正的 embedding 模型时，
只要实现同一个 Embedder 接口，检索层一行都不用改。
"""

import hashlib
import math
import re
from typing import Protocol


class Embedder(Protocol):
    """向量化接口：换模型时只需要实现它。"""

    def embed(self, texts: list[str]) -> list[list[float]]:
        ...


class HashingEmbedder:
    """本地特征哈希向量。"""

    def __init__(self, dim: int = 256) -> None:
        if dim <= 0:
            raise ValueError("dim 必须大于 0")
        self.dim = dim

    def _tokens(self, text: str) -> list[str]:
        """中文取字符 bigram，英文/数字按词切。"""
        lowered = text.lower()
        words = re.findall(r"[a-z0-9_]+", lowered)
        chinese = re.sub(r"[^\u4e00-\u9fff]", "", lowered)
        bigrams = [chinese[i : i + 2] for i in range(len(chinese) - 1)]
        if len(chinese) == 1:
            bigrams.append(chinese)
        return words + bigrams

    def embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dim
        for token in self._tokens(text):
            digest = hashlib.md5(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self.dim
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign

        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            return vector
        return [value / norm for value in vector]

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_one(text) for text in texts]