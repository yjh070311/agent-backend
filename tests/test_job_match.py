import asyncio
import json

import httpx2
import pytest

from app.core.config import get_settings
from app.schemas.job import JobRequirement
from app.services.job_parser import JobParseError, parse_job_text
from app.services.matching import analyze_match


@pytest.fixture(autouse=True)
def fake_settings(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://fake.local")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


JD = {
    "title": "AI Agent 应用开发实习",
    "seniority": "实习",
    "required_skills": ["Python", "FastAPI", "RAG"],
    "bonus_skills": ["Docker"],
    "responsibilities": ["开发后端接口", "维护题库检索"],
}


def run_parse(handler, text: str = "招聘 AI Agent 开发实习生，要求 Python/FastAPI/RAG"):
    async def run():
        async with httpx2.AsyncClient(
            transport=httpx2.MockTransport(handler), base_url="https://fake.local"
        ) as http:
            return await parse_job_text(http, text)

    return asyncio.run(run())


def test_parse_job_returns_structured_requirement():
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, json={
            "model": "test-model",
            "choices": [{"message": {"content": json.dumps(JD, ensure_ascii=False)}}],
            "usage": {},
        })

    job = run_parse(handler)
    assert isinstance(job, JobRequirement)
    assert job.required_skills == ["Python", "FastAPI", "RAG"]


def test_parse_job_retries_once():
    calls = {"n": 0}

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls["n"] += 1
        content = "无法解析" if calls["n"] == 1 else json.dumps(JD, ensure_ascii=False)
        return httpx2.Response(200, json={
            "model": "test-model",
            "choices": [{"message": {"content": content}}],
            "usage": {},
        })

    job = run_parse(handler)
    assert calls["n"] == 2
    assert job.title.startswith("AI Agent")


def test_parse_job_raises_after_two_failures():
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, json={
            "model": "test-model",
            "choices": [{"message": {"content": "不是 JSON"}}],
            "usage": {},
        })

    with pytest.raises(JobParseError) as exc_info:
        run_parse(handler)
    assert exc_info.value.code == 42212


class FakeRag:
    def __init__(self):
        self.queries = []

    def search(self, query, top_k=3, min_score=0.0):
        self.queries.append(query)
        return [{"id": "q01", "text": "什么是 RAG", "score": 0.9}]


def test_analyze_match_scores_and_queries_missing_skills():
    rag = FakeRag()
    result = analyze_match(["Python", "FastAPI"], JobRequirement(**JD), rag, top_questions=2)

    assert result["score"] == 67
    assert result["missing"] == ["RAG"]
    assert rag.queries == ["RAG"]
    assert result["questions"][0]["id"] == "q01"


def test_analyze_uses_required_skills_when_nothing_missing():
    rag = FakeRag()
    result = analyze_match(["Python", "FastAPI", "RAG"], JobRequirement(**JD), rag)

    assert result["score"] == 100
    assert result["missing"] == []
    assert rag.queries == ["Python FastAPI RAG"]