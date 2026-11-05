"""RAG 检索路由：搜索 + 评估。"""

from fastapi import APIRouter, Depends, Query

from app.core.config import get_settings
from app.models import User
from app.schemas.evaluation import EvaluationResult
from app.schemas.rag import RagHit, RagSearchRequest, RagSearchResult
from app.services.evaluation import evaluate
from app.services.rag import build_rag_service
from app.utils.deps import get_current_user
from app.utils.response import ApiResponse

router = APIRouter(prefix="/rag", tags=["RAG"])

# 只建一次：默认 memory；.env 里 VECTOR_BACKEND=chroma 时走 Chroma
from app.services.rag_runtime import get_rag_service

_rag_service = get_rag_service()


@router.post("/search", response_model=ApiResponse[RagSearchResult])
async def search(
    payload: RagSearchRequest,
    user: User = Depends(get_current_user),
) -> ApiResponse[RagSearchResult]:
    hits = _rag_service.search(
        payload.query,
        top_k=payload.top_k,
        min_score=payload.min_score,
    )
    return ApiResponse.success(
        data=RagSearchResult(query=payload.query, hits=[RagHit(**hit) for hit in hits])
    )


@router.get("/evaluate", response_model=ApiResponse[EvaluationResult])
async def evaluate_retrieval(
    top_k: int = Query(default=3, ge=1, le=10),
    user: User = Depends(get_current_user),
) -> ApiResponse[EvaluationResult]:
    metrics = evaluate(
        lambda query, k: _rag_service.search(query, top_k=k),
        top_k=top_k,
    )
    return ApiResponse.success(data=EvaluationResult(**metrics))