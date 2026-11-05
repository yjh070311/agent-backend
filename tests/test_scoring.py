import asyncio
import json

import httpx2
import pytest

from app.core.config import get_settings
from app.schemas.interview import InterviewScoreRequest, ScoreDimension
from app.services.scoring import ScoreError, compute_total, score_answer


@pytest.fixture(autouse=True)
def fake_settings(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://fake.local")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


REQUEST = InterviewScoreRequest(
    question="RAG 的召回和排序有什么区别？",
    reference_answer="召回负责候选集，排序负责精排，二者是两阶段。",
    key_points=["召回是候选集", "排序是精排", "提高 top-k 救不了没召回"],
    user_answer="召回先找一批候选，排序再把最相关的排前面。",
)

FEEDBACK = {
    "dimensions": {"accuracy": 90, "completeness": 80, "depth": 70, "expression": 60},
    "strengths": ["区分了召回和排序"],
    "weaknesses": ["没提到提高 top-k 救不了没召回"],
    "suggestions": ["补一句两阶段的失败模式"],
}


def test_compute_total_uses_weights():
    dims = ScoreDimension(accuracy=80, completeness=60, depth=40, expression=20)
    assert compute_total(dims) == 59


def run_score(handler, request: InterviewScoreRequest = REQUEST):
    async def run():
        async with httpx2.AsyncClient(
            transport=httpx2.MockTransport(handler), base_url="https://fake.local"
        ) as http:
            return await score_answer(http, request)

    return asyncio.run(run())


def test_score_answer_computes_total_in_code():
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, json={
            "model": "test-model",
            "choices": [{"message": {"content": json.dumps(FEEDBACK, ensure_ascii=False)}}],
            "usage": {},
        })

    result = run_score(handler)
    assert result.total == 80
    assert result.dimensions.accuracy == 90


def test_model_total_is_ignored():
    payload = dict(FEEDBACK)
    payload["total"] = 999

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, json={
            "model": "test-model",
            "choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}],
            "usage": {},
        })

    assert run_score(handler).total == 80


def test_score_retries_once():
    calls = {"n": 0}

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls["n"] += 1
        content = "无法评分" if calls["n"] == 1 else json.dumps(FEEDBACK, ensure_ascii=False)
        return httpx2.Response(200, json={
            "model": "test-model",
            "choices": [{"message": {"content": content}}],
            "usage": {},
        })

    assert run_score(handler).total == 80
    assert calls["n"] == 2


def test_score_raises_after_two_failures():
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, json={
            "model": "test-model",
            "choices": [{"message": {"content": "不是 JSON"}}],
            "usage": {},
        })

    with pytest.raises(ScoreError) as exc_info:
        run_score(handler)
    assert exc_info.value.code == 42213
