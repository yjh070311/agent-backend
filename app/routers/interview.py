"""面试相关路由：评分、报告、状态机。"""

import httpx2
from fastapi import APIRouter, Depends

from app.models import User
from app.schemas.interview import InterviewScoreRequest, InterviewScoreResult
from app.schemas.report import ReportRequest, ReportResult
from app.schemas.workflow import GraphRunRequest, GraphRunResult
from app.services.interview_graph import build_interview_graph
from app.services.llm_client import get_llm_http
from app.services.rag_runtime import get_rag_service
from app.services.report import build_report
from app.services.scoring import score_answer
from app.utils.deps import get_current_user
from app.utils.response import ApiResponse

router = APIRouter(prefix="/interview", tags=["面试评分"])


@router.post("/score", response_model=ApiResponse[InterviewScoreResult])
async def score(
    payload: InterviewScoreRequest,
    http: httpx2.AsyncClient = Depends(get_llm_http),
    user: User = Depends(get_current_user),
) -> ApiResponse[InterviewScoreResult]:
    """给一条面试回答打分：维度分由模型给，总分由代码算。"""
    result = await score_answer(http, payload)
    return ApiResponse.success(data=result)


@router.post("/report", response_model=ApiResponse[ReportResult])
async def report(
    payload: ReportRequest,
    user: User = Depends(get_current_user),
) -> ApiResponse[ReportResult]:
    """把匹配结果与逐题评分聚合成 Markdown 报告（不调模型）。"""
    return ApiResponse.success(data=build_report(payload))


@router.post("/graph", response_model=ApiResponse[GraphRunResult])
async def run_graph(
    payload: GraphRunRequest,
    user: User = Depends(get_current_user),
) -> ApiResponse[GraphRunResult]:
    """跑一遍状态机：匹配 → 条件路由 → 检索 → 评分 → 报告。"""
    graph = await build_interview_graph(get_rag_service())
    state = await graph.ainvoke(
        {"resume_skills": payload.resume_skills, "job_skills": payload.job_skills},
        config={"recursion_limit": 10},
    )
    return ApiResponse.success(
        data=GraphRunResult(
            score=state["score"],
            matched=state["matched"],
            missing=state["missing"],
            history=state["history"],
            report=state["report"],
        )
    )
