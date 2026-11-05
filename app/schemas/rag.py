"""RAG 检索接口的请求与响应模型。"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class RagSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=2000, description="检索问题")
    top_k: int = Field(default=3, ge=1, le=10, description="返回条数")
    min_score: float = Field(default=0.0, ge=-1.0, le=1.0, description="最低相似度")


class RagHit(BaseModel):
    id: str
    text: str
    score: float
    metadata: dict[str, Any] = Field(default_factory=dict)


class RagSearchResult(BaseModel):
    query: str
    hits: list[RagHit]