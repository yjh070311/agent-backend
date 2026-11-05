"""Function Calling / Agent 循环测试：MockTransport，不联网。"""

import asyncio
import json

import httpx2
import pytest

from app.core.config import get_settings
from app.services.agent import AgentError, run_agent
from app.services.embedding import HashingEmbedder
from app.services.knowledge_base import build_retriever
from app.services.rag import RagService
from app.services.tools import TOOL_SCHEMAS, execute_tool


@pytest.fixture(autouse=True)
def fake_settings(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://fake.local")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def make_rag() -> RagService:
    embedder = HashingEmbedder(dim=256)
    return RagService(build_retriever(embedder), embedder)


def tool_message(name: str, arguments: dict, call_id: str = "call_1") -> httpx2.Response:
    return httpx2.Response(200, json={
        "model": "mock",
        "choices": [{
            "message": {
                "role": "assistant",
                "content": None,
                "tool_calls": [{
                    "id": call_id,
                    "type": "function",
                    "function": {"name": name, "arguments": json.dumps(arguments)},
                }],
            }
        }],
        "usage": {},
    })


def text_message(text: str) -> httpx2.Response:
    return httpx2.Response(200, json={
        "model": "mock",
        "choices": [{"message": {"role": "assistant", "content": text}}],
        "usage": {},
    })


def test_execute_tool_searches_questions():
    result = asyncio.run(
        execute_tool("search_questions", {"query": "RAG", "top_k": 2}, make_rag(), None)
    )
    assert result["count"] == 2
    assert result["hits"][0]["id"] == "q01"


def test_agent_executes_tool_then_answers():
    calls = {"n": 0}

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return tool_message("search_questions", {"query": "RAG", "top_k": 2})
        return text_message("建议先复习 RAG 的召回与排序")

    async def go():
        async with httpx2.AsyncClient(
            transport=httpx2.MockTransport(handler), base_url="https://fake.local"
        ) as http:
            return await run_agent(
                http,
                [{"role": "user", "content": "帮我找 RAG 题"}],
                TOOL_SCHEMAS,
                rag_service=make_rag(),
            )

    result = asyncio.run(go())
    assert result["answer"].startswith("建议先复习")
    assert result["steps"] == 2
    assert len(result["trace"]) == 1
    assert result["trace"][0]["tool"] == "search_questions"
    assert result["trace"][0]["result"]["count"] == 2


def test_unknown_tool_error_is_fed_back():
    calls = {"n": 0}

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return tool_message("no_such_tool", {})
        return text_message("已忽略未知工具")

    async def go():
        async with httpx2.AsyncClient(
            transport=httpx2.MockTransport(handler), base_url="https://fake.local"
        ) as http:
            return await run_agent(
                http,
                [{"role": "user", "content": "试一下"}],
                TOOL_SCHEMAS,
                rag_service=make_rag(),
            )

    result = asyncio.run(go())
    assert "error" in result["trace"][0]["result"]
    assert result["answer"] == "已忽略未知工具"


def test_max_steps_raises():
    def handler(request: httpx2.Request) -> httpx2.Response:
        return tool_message("search_questions", {"query": "RAG"})

    async def go():
        async with httpx2.AsyncClient(
            transport=httpx2.MockTransport(handler), base_url="https://fake.local"
        ) as http:
            await run_agent(
                http,
                [{"role": "user", "content": "循环"}],
                TOOL_SCHEMAS,
                rag_service=make_rag(),
                max_steps=1,
            )

    with pytest.raises(AgentError) as exc_info:
        asyncio.run(go())
    assert exc_info.value.code == 50004


def test_execute_tool_scores_answer():
    feedback = {
        "dimensions": {"accuracy": 90, "completeness": 80, "depth": 70, "expression": 60},
        "strengths": ["方向正确"],
        "weaknesses": ["细节不足"],
        "suggestions": ["补例子"],
    }

    def handler(request: httpx2.Request) -> httpx2.Response:
        return text_message(json.dumps(feedback, ensure_ascii=False))

    async def go():
        async with httpx2.AsyncClient(
            transport=httpx2.MockTransport(handler), base_url="https://fake.local"
        ) as http:
            return await execute_tool(
                "score_answer",
                {
                    "question": "什么是 RAG？",
                    "reference_answer": "先检索再生成",
                    "key_points": ["先检索", "再生成"],
                    "user_answer": "先查资料再回答",
                },
                make_rag(),
                http,
            )

    result = asyncio.run(go())
    assert result["total"] == 80
    assert result["dimensions"]["accuracy"] == 90


def test_agent_chains_match_then_search():
    """上一步的工具结果决定下一步的查询——ReAct 的核心。"""

    def handler(request: httpx2.Request) -> httpx2.Response:
        messages = json.loads(request.content)["messages"]
        tool_messages = [message for message in messages if message.get("role") == "tool"]

        if not tool_messages:
            return tool_message(
                "match_skills",
                {"resume_skills": ["Python"], "job_skills": ["Python", "RAG"]},
            )
        if len(tool_messages) == 1:
            previous = json.loads(tool_messages[0]["content"])
            query = " ".join(previous.get("missing") or ["RAG"])
            return tool_message("search_questions", {"query": query, "top_k": 2})
        return text_message("先补 RAG，再准备项目案例")

    async def go():
        async with httpx2.AsyncClient(
            transport=httpx2.MockTransport(handler), base_url="https://fake.local"
        ) as http:
            return await run_agent(
                http,
                [{"role": "user", "content": "我离这个岗位还差什么？"}],
                TOOL_SCHEMAS,
                rag_service=make_rag(),
            )

    result = asyncio.run(go())
    assert result["steps"] == 3
    assert [item["tool"] for item in result["trace"]] == [
        "match_skills",
        "search_questions",
    ]
    assert result["trace"][1]["arguments"]["query"] == "RAG"
    assert result["answer"].startswith("先补 RAG")
