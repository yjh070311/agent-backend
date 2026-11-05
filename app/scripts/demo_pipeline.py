"""全链路 demo：一条命令从简历跑到报告（MockTransport，不花钱）。

用法：python scripts\\demo_pipeline.py
产物：reports/demo-report.md
"""

import asyncio
import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import httpx2  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.services.embedding import HashingEmbedder  # noqa: E402
from app.services.knowledge_base import build_retriever  # noqa: E402
from app.services.pipeline import run_pipeline  # noqa: E402
from app.services.rag import RagService  # noqa: E402

RESUME = {
    "name": "张三",
    "years_experience": 0,
    "skills": ["Python", "FastAPI", "SQLAlchemy"],
    "education": [{"school": "杭州电子科技大学", "major": "智能科学与技术",
                   "degree": "本科", "start": "2025", "end": "2029"}],
    "projects": [{"name": "agent-backend", "role": "后端",
                  "tech": ["FastAPI", "JWT"], "highlights": ["完成认证与异常体系"]}],
    "target_roles": ["AI Agent 应用开发实习"],
    "summary": "有后端项目经验、RAG 还在学习的学生",
}

JD = {
    "title": "AI Agent 应用开发实习",
    "seniority": "实习",
    "required_skills": ["Python", "FastAPI", "RAG"],
    "bonus_skills": ["Docker"],
    "responsibilities": ["开发后端接口", "维护题库检索"],
}

SCORE = {
    "dimensions": {"accuracy": 85, "completeness": 75, "depth": 70, "expression": 65},
    "strengths": ["讲清了整体流程"],
    "weaknesses": ["细节还不够具体"],
    "suggestions": ["补充一个项目里的真实例子"],
}

ANSWERS = {
    "q01": "RAG 是先检索资料，再让模型基于资料回答。",
    "q02": "切太大检索不准，太小上下文会断。",
    "q03": "top-k 太小会漏，太大会有噪声。",
}


def llm_reply(payload: dict) -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "model": "mock",
            "choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}],
            "usage": {},
        },
    )


def mock_handler(request: httpx2.Request) -> httpx2.Response:
    """按 system prompt 判断当前是哪一步。"""
    body = json.loads(request.content)
    system = body["messages"][0]["content"]
    if "简历解析器" in system:
        return llm_reply(RESUME)
    if "JD 解析器" in system:
        return llm_reply(JD)
    if "面试官" in system:
        return llm_reply(SCORE)
    return httpx2.Response(400, json={"error": "unknown prompt"})


async def main() -> None:
    os.environ["LLM_API_KEY"] = "demo-key"
    os.environ["LLM_BASE_URL"] = "https://demo.local"
    os.environ["LLM_MODEL"] = "demo-model"
    get_settings.cache_clear()

    embedder = HashingEmbedder(dim=256)
    rag = RagService(build_retriever(embedder), embedder)

    async with httpx2.AsyncClient(
        transport=httpx2.MockTransport(mock_handler),
        base_url="https://demo.local",
    ) as http:
        result = await run_pipeline(
            resume_text="张三，杭州电子科技大学，熟悉 Python/FastAPI/SQLAlchemy。",
            job_text="招聘 AI Agent 实习，要求 Python、FastAPI、RAG。",
            answers=ANSWERS,
            http=http,
            rag_service=rag,
        )

    output_dir = PROJECT_ROOT / "reports"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "demo-report.md"
    output_path.write_text(result["report"].markdown, encoding="utf-8")

    print("① 简历画像：", result["profile"].name, result["profile"].skills)
    print("② 岗位要求：", result["job"].title, result["job"].required_skills)
    print("③ 匹配结果：", result["match"]["score"], "缺失", result["match"]["missing"])
    print("④ 评分题目数：", len(result["scored"]))
    print("⑤ 报告已写入：", output_path)
    print("-" * 60)
    print("\n".join(result["report"].markdown.splitlines()[:14]))


if __name__ == "__main__":
    asyncio.run(main())
