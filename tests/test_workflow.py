"""LangGraph 状态机测试：路径、跳过、评分节点、递归保护。"""

import asyncio
from typing import TypedDict

import pytest
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph

from app.services.embedding import HashingEmbedder
from app.services.interview_graph import build_interview_graph
from app.services.knowledge_base import build_retriever
from app.services.rag import RagService


def make_rag() -> RagService:
    embedder = HashingEmbedder(dim=256)
    return RagService(build_retriever(embedder), embedder)


def run_graph(graph, state: dict, limit: int = 10) -> dict:
    return asyncio.run(graph.ainvoke(state, config={"recursion_limit": limit}))


def test_graph_with_missing_skills_goes_through_search_and_score():
    graph = asyncio.run(build_interview_graph(make_rag()))
    state = run_graph(
        graph, {"resume_skills": ["Python"], "job_skills": ["Python", "RAG"]}
    )

    assert state["history"] == ["match", "search", "score", "report"]
    assert state["missing"] == ["RAG"]
    assert state["report"]["question_count"] == 3


def test_graph_without_missing_skips_search():
    graph = asyncio.run(build_interview_graph(make_rag()))
    state = run_graph(
        graph,
        {"resume_skills": ["Python", "RAG"], "job_skills": ["Python", "RAG"]},
    )

    assert state["history"] == ["match", "report"]
    assert state["missing"] == []


def test_score_node_is_used_when_provided():
    async def fake_score(questions: list[dict]) -> list[dict]:
        return [{"question": item["text"], "score": 80} for item in questions]

    graph = asyncio.run(build_interview_graph(make_rag(), fake_score))
    state = run_graph(
        graph, {"resume_skills": ["Python"], "job_skills": ["Python", "RAG"]}
    )

    assert state["report"]["average_answer_score"] == 80.0


class LoopState(TypedDict, total=False):
    n: int


def test_recursion_limit_guards_infinite_loop():
    async def loop(state: LoopState) -> dict:
        return {"n": state.get("n", 0) + 1}

    graph = StateGraph(LoopState)
    graph.add_node("loop", loop)
    graph.add_edge(START, "loop")
    graph.add_edge("loop", "loop")
    app = graph.compile()

    with pytest.raises(GraphRecursionError):
        run_graph(app, {"n": 0}, limit=3)
