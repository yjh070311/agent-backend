"""全链路编排测试：MockTransport，不联网。"""

import asyncio
import json

import httpx2
import pytest

from app.core.config import get_settings
from app.services.embedding import HashingEmbedder
from app.services.knowledge_base import build_retriever
from app.services.pipeline import run_pipeline
from app.services.rag import RagService


@pytest.fixture(autouse=True)
def fake_settings(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://fake.local")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def reply(payload: dict) -> httpx2.Response:
    return httpx2.Response(200, json={
        "model": "mock",
        "choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}],
        "usage": {},
    })


def handler(request: httpx2.Request) -> httpx2.Response:
    system = json.loads(request.content)["messages"][0]["content"]
    if "简历解析器" in system:
        return reply({"name": "王五", "skills": ["Python", "FastAPI"]})
    if "JD 解析器" in system:
        return reply({"title": "AI Agent 实习", "required_skills": ["Python", "RAG"]})
    return reply({
        "dimensions": {"accuracy": 80, "completeness": 80, "depth": 60, "expression": 60},
        "strengths": ["方向正确"],
        "weaknesses": ["缺少细节"],
        "suggestions": ["补一个例子"],
    })


def run() -> dict:
    embedder = HashingEmbedder(dim=256)
    rag = RagService(build_retriever(embedder), embedder)

    async def go():
        async with httpx2.AsyncClient(
            transport=httpx2.MockTransport(handler), base_url="https://fake.local"
        ) as http:
            return await run_pipeline(
                resume_text="王五，会 Python 和 FastAPI。",
                job_text="招 AI Agent 实习，要求 Python、RAG。",
                answers={"q01": "RAG 是检索增强生成。"},
                http=http,
                rag_service=rag,
            )

    return asyncio.run(go())


def test_pipeline_runs_all_five_steps():
    result = run()
    assert result["profile"].name == "王五"
    assert result["job"].title == "AI Agent 实习"
    assert result["match"]["score"] == 50
    assert result["scored"]
    assert "面试报告：王五" in result["report"].markdown


def test_every_retrieved_question_gets_scored():
    result = run()
    assert len(result["scored"]) == len(result["match"]["questions"])
