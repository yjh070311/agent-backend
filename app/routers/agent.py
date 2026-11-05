"""Agent 路由：让模型自己决定调用哪个工具。"""

import httpx2
from fastapi import APIRouter, Depends

from app.models import User
from app.schemas.agent import AgentAskRequest, AgentResult
from app.services.agent import run_agent
from app.services.llm_client import get_llm_http
from app.services.rag_runtime import get_rag_service
from app.services.tools import TOOL_SCHEMAS
from app.utils.deps import get_current_user
from app.utils.response import ApiResponse

router = APIRouter(prefix="/agent", tags=["Agent"])


@router.post("/ask", response_model=ApiResponse[AgentResult])
async def ask(
    payload: AgentAskRequest,
    http: httpx2.AsyncClient = Depends(get_llm_http),
    user: User = Depends(get_current_user),
) -> ApiResponse[AgentResult]:
    """模型可自主调用 search_questions / match_skills，最后给出答案。"""
    result = await run_agent(
        http,
        [{"role": "user", "content": payload.question}],
        TOOL_SCHEMAS,
        rag_service=get_rag_service(),
    )
    return ApiResponse.success(data=AgentResult(**result))
