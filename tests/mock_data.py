"""集中式 Mock 数据与 httpx2 MockTransport 工厂，供单元与集成测试复用。"""

from __future__ import annotations

import json
from typing import Any, Callable

import httpx2

# ---------------------------------------------------------------------------
# 1. 简历与岗位 JD Mock 数据
# ---------------------------------------------------------------------------

MOCK_RESUME_TEXT = (
    "张三，杭州电子科技大学智能科学与技术本科（2025-2029），"
    "1 年后端与 AI 应用开发实习经验，熟悉 Python、FastAPI、SQLAlchemy。"
    "主导开发 AI-Interview 智能模拟面试系统，负责接口设计与 RAG 检索落地。"
)

MOCK_RESUME_PROFILE: dict[str, Any] = {
    "name": "张三",
    "years_experience": 1,
    "skills": ["Python", "FastAPI", "SQLAlchemy"],
    "education": [
        {
            "school": "杭州电子科技大学",
            "major": "智能科学与技术",
            "degree": "本科",
            "start": "2025",
            "end": "2029",
        }
    ],
    "projects": [
        {
            "name": "AI-Interview",
            "role": "后端开发",
            "tech": ["Python", "FastAPI", "RAG"],
            "highlights": ["完成简历解析到面试报告全链路闭环"],
        }
    ],
    "target_roles": ["AI Agent 开发实习"],
    "summary": "具备 FastAPI 与 AI Agent 工程落地经验的在校开发者",
}

MOCK_MINIMAL_RESUME_PROFILE: dict[str, Any] = {
    "name": "李四",
    "skills": ["Python"],
}

MOCK_JD_TEXT = (
    "招聘 AI Agent 应用开发实习生：熟悉 Python、FastAPI、RAG，"
    "了解 Docker 优先。职责：负责后端 API 开发与面试题库检索优化。"
)

MOCK_JOB_REQUIREMENT: dict[str, Any] = {
    "title": "AI Agent 应用开发实习",
    "seniority": "实习",
    "required_skills": ["Python", "FastAPI", "RAG"],
    "bonus_skills": ["Docker", "LangGraph"],
    "responsibilities": ["负责后端 API 开发", "维护 RAG 题库检索"],
}

# ---------------------------------------------------------------------------
# 2. 面试评分与报告 Mock 数据
# ---------------------------------------------------------------------------

MOCK_SCORE_REQUEST: dict[str, Any] = {
    "question": "什么是 RAG？检索增强生成如何工作？",
    "reference_answer": "RAG 先检索相关知识，再把检索结果与问题一起交给模型生成答案。",
    "key_points": ["先检索", "再生成", "解决知识时效与私有数据问题"],
    "user_answer": "RAG 先从向量库检索相关文档，再拼接上下文交给大模型生成回答，缓解幻觉。",
}

MOCK_SCORE_FEEDBACK: dict[str, Any] = {
    "dimensions": {
        "accuracy": 90,
        "completeness": 80,
        "depth": 70,
        "expression": 60,
    },
    "strengths": ["准确说明了先检索后生成的两阶段流程"],
    "weaknesses": ["未展开私有数据与知识时效性场景"],
    "suggestions": ["结合具体项目举例说明 chunk 切分与召回优化"],
}

MOCK_REPORT_PAYLOAD: dict[str, Any] = {
    "candidate_name": "张三",
    "job_title": "AI Agent 应用开发实习",
    "match_score": 67,
    "missing_skills": ["RAG", "Docker"],
    "answers": [
        {
            "question": "什么是 RAG？",
            "score": 85,
            "strengths": ["概念清晰"],
            "weaknesses": ["缺少量化指标"],
        },
        {
            "question": "向量检索 top-k 怎么选？",
            "score": 52,
            "strengths": ["提到了召回数量"],
            "weaknesses": ["未说明噪声与阈值权衡"],
        },
    ],
}

# ---------------------------------------------------------------------------
# 3. 文件上传 Mock 数据
# ---------------------------------------------------------------------------

VALID_PDF_HEADER_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
INVALID_PDF_BYTES = b"NOT-A-PDF-FILE-CONTENT"

# ---------------------------------------------------------------------------
# 4. OpenAI-Compatible LLM 响应构造器
# ---------------------------------------------------------------------------


def make_chat_response(
    content: str,
    *,
    model: str = "test-model",
    prompt_tokens: int = 10,
    completion_tokens: int = 20,
    status_code: int = 200,
) -> httpx2.Response:
    """构造标准 OpenAI-compatible chat/completions JSON 响应。"""
    return httpx2.Response(
        status_code,
        json={
            "model": model,
            "choices": [{"message": {"role": "assistant", "content": content}}],
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
            },
        },
    )


def make_json_chat_response(payload: dict[str, Any], *, fenced: bool = False) -> httpx2.Response:
    """把字典序列化为模型 JSON 输出，可选包裹 ```json 代码块。"""
    raw = json.dumps(payload, ensure_ascii=False)
    if fenced:
        raw = f"```json\n{raw}\n```"
    return make_chat_response(raw)


def make_tool_call_response(
    tool_calls: list[dict[str, Any]],
    *,
    content: str | None = None,
    model: str = "test-model",
) -> httpx2.Response:
    """构造含 tool_calls 的 assistant message 响应。"""
    formatted_calls = []
    for idx, call in enumerate(tool_calls, start=1):
        args = call.get("arguments", {})
        raw_args = args if isinstance(args, str) else json.dumps(args, ensure_ascii=False)
        formatted_calls.append(
            {
                "id": call.get("id", f"call_{idx}"),
                "type": "function",
                "function": {"name": call["name"], "arguments": raw_args},
            }
        )
    return httpx2.Response(
        200,
        json={
            "model": model,
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": content,
                        "tool_calls": formatted_calls,
                    }
                }
            ],
            "usage": {},
        },
    )


def make_sse_body(*chunks: str, include_done: bool = True) -> bytes:
    """构造 OpenAI-compatible SSE 流式响应体。"""
    lines = [
        f"data: {json.dumps({'choices': [{'delta': {'content': chunk}}]}, ensure_ascii=False)}"
        for chunk in chunks
    ]
    if include_done:
        lines.append("data: [DONE]")
    return ("\n\n".join(lines) + "\n\n").encode("utf-8")


def make_mock_client(handler: Callable[[httpx2.Request], httpx2.Response]) -> httpx2.AsyncClient:
    """创建挂载 MockTransport 的异步客户端。"""
    return httpx2.AsyncClient(
        transport=httpx2.MockTransport(handler),
        base_url="https://fake.local",
    )
