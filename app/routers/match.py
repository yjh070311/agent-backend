"""岗位匹配路由：技能集合打分 + JD 解析分析。"""

import httpx2
from fastapi import APIRouter, Depends

from app.models import User
from app.schemas.job import MatchAnalyzeRequest, MatchAnalyzeResult, QuestionHit
from app.schemas.match import SkillMatchRequest, SkillMatchResult
from app.services.job_parser import parse_job_text
from app.services.llm_client import get_llm_http
from app.services.matching import analyze_match
from app.services.rag_runtime import get_rag_service
from app.services.similarity import skill_match
from app.utils.deps import get_current_user
from app.utils.response import ApiResponse

router = APIRouter(prefix="/match", tags=["岗位匹配"])
_rag_service = get_rag_service()


@router.post("/skills", response_model=ApiResponse[SkillMatchResult])
async def match_skills(
    payload: SkillMatchRequest,
    user: User = Depends(get_current_user),
) -> ApiResponse[SkillMatchResult]:
    """输入两组技能，返回匹配度、命中项、缺失项。

    分数由代码算，不由模型给——这是可复现、可解释的前提。
    """
    result = skill_match(payload.resume_skills, payload.job_skills)
    return ApiResponse.success(data=SkillMatchResult(**result))


@router.post("/analyze", response_model=ApiResponse[MatchAnalyzeResult])
async def analyze(
    payload: MatchAnalyzeRequest,
    http: httpx2.AsyncClient = Depends(get_llm_http),
    user: User = Depends(get_current_user),
) -> ApiResponse[MatchAnalyzeResult]:
    """JD 文本 → 结构化要求 → 技能打分 → 按缺失技能推荐题目。"""
    job = await parse_job_text(http, payload.job_text)
    summary = analyze_match(
        payload.resume_skills, job, _rag_service, top_questions=payload.top_questions
    )
    return ApiResponse.success(
        data=MatchAnalyzeResult(
            job=job,
            score=summary["score"],
            matched=summary["matched"],
            missing=summary["missing"],
            questions=[QuestionHit(**item) for item in summary["questions"]],
        )
    )