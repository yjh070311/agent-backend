"""AI-Interview 的 LangGraph 状态机：匹配 → 路由 → 检索/评分 → 报告。

与 Day 31 自己写的 60 行内核相比：
    节点函数几乎不变；变的是编排层（StateGraph / START / conditional edges / compile）。
"""

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.services.similarity import skill_match


class InterviewState(TypedDict, total=False):
    resume_skills: list[str]
    job_skills: list[str]
    score: int
    matched: list[str]
    missing: list[str]
    questions: list[dict[str, Any]]
    scored: list[dict[str, Any]]
    report: dict[str, Any]
    history: list[str]


async def build_interview_graph(rag_service, score_fn=None):
    """返回编译后的 LangGraph 应用。"""

    async def match_node(state: InterviewState) -> dict:
        result = skill_match(state["resume_skills"], state["job_skills"])
        return {**result, "history": state.get("history", []) + ["match"]}

    async def search_node(state: InterviewState) -> dict:
        query = " ".join(state.get("missing") or state["job_skills"])
        return {
            "questions": rag_service.search(query, top_k=3),
            "history": state.get("history", []) + ["search"],
        }

    async def score_node(state: InterviewState) -> dict:
        scored = await score_fn(state.get("questions", [])) if score_fn else []
        return {
            "scored": scored,
            "history": state.get("history", []) + ["score"],
        }

    async def report_node(state: InterviewState) -> dict:
        questions = state.get("questions", [])
        scored = state.get("scored", [])
        report = {
            "score": state["score"],
            "missing": state["missing"],
            "question_count": len(questions),
            "average_answer_score": (
                round(sum(item["score"] for item in scored) / len(scored), 1)
                if scored
                else None
            ),
        }
        return {"report": report, "history": state.get("history", []) + ["report"]}

    def route(state: InterviewState) -> str:
        return "search" if state.get("missing") else "report"

    graph = StateGraph(InterviewState)
    graph.add_node("match", match_node)
    graph.add_node("search", search_node)
    graph.add_node("score", score_node)
    graph.add_node("report", report_node)

    graph.add_edge(START, "match")
    graph.add_conditional_edges(
        "match",
        route,
        {"search": "search", "report": "report"},
    )
    graph.add_edge("search", "score")
    graph.add_edge("score", "report")
    graph.add_edge("report", END)
    return graph.compile()
