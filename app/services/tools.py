"""Agent 可调用的工具：schema 与实现（支持异步工具）。

tool schema 描述「模型能调用什么」；实现负责「真正执行」。
两者分开，模型才能在不改代码的情况下组合工具。
"""

import json
from typing import Any

from app.services.similarity import skill_match


TOOL_SCHEMAS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "search_questions",
            "description": "按关键词检索面试题库，返回题干与相似度",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "检索关键词"},
                    "top_k": {"type": "integer", "minimum": 1, "maximum": 5},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "match_skills",
            "description": "对比简历技能与岗位要求，返回匹配分与缺失项",
            "parameters": {
                "type": "object",
                "properties": {
                    "resume_skills": {"type": "array", "items": {"type": "string"}},
                    "job_skills": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["resume_skills", "job_skills"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "score_answer",
            "description": "根据参考答案与关键点给候选人的回答打分",
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {"type": "string"},
                    "reference_answer": {"type": "string"},
                    "key_points": {"type": "array", "items": {"type": "string"}},
                    "user_answer": {"type": "string"},
                },
                "required": ["question", "reference_answer", "key_points", "user_answer"],
            },
        },
    },
]


async def execute_tool(
    name: str,
    arguments: dict[str, Any],
    rag_service,
    http=None,
) -> dict:
    """执行工具并返回可 JSON 序列化的结果。

    统一成 async，是因为工具里可能调用 LLM（score_answer）。
    """
    if name == "search_questions":
        query = str(arguments.get("query", "")).strip()
        if not query:
            raise ValueError("query 不能为空")
        top_k = int(arguments.get("top_k", 3))
        hits = rag_service.search(query, top_k=top_k)
        return {"count": len(hits), "hits": hits}

    if name == "match_skills":
        resume_skills = [str(item) for item in arguments.get("resume_skills", [])]
        job_skills = [str(item) for item in arguments.get("job_skills", [])]
        return skill_match(resume_skills, job_skills)

    if name == "score_answer":
        from app.schemas.interview import InterviewScoreRequest
        from app.services.scoring import score_answer as run_scoring

        request = InterviewScoreRequest(
            question=str(arguments["question"]),
            reference_answer=str(arguments["reference_answer"]),
            key_points=[str(item) for item in arguments.get("key_points", [])],
            user_answer=str(arguments.get("user_answer", "")),
        )
        result = await run_scoring(http, request)
        return {
            "total": result.total,
            "dimensions": result.dimensions.model_dump(),
            "strengths": result.strengths,
            "weaknesses": result.weaknesses,
        }

    raise ValueError(f"未知工具：{name}")
