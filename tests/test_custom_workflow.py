"""自研最小状态机 app/services/workflow.py 的单元测试与边界用例。"""

import asyncio

import pytest

from app.services.workflow import END, StateGraph, WorkflowError


def test_linear_graph_executes_nodes_in_order_and_records_history():
    async def step_a(state: dict) -> dict:
        return {**state, "value": state.get("value", 0) + 1}

    async def step_b(state: dict) -> dict:
        return {**state, "value": state["value"] * 10}

    graph = (
        StateGraph()
        .add_node("a", step_a)
        .add_node("b", step_b)
        .add_edge("a", "b")
        .add_edge("b", END)
        .set_entry_point("a")
    )

    result = asyncio.run(graph.run({"value": 2}))
    assert result["value"] == 30
    assert result["_history"] == ["a", "b"]


def test_conditional_edge_routes_dynamically():
    async def check(state: dict) -> dict:
        return state

    async def high_branch(state: dict) -> dict:
        return {**state, "tier": "high"}

    async def low_branch(state: dict) -> dict:
        return {**state, "tier": "low"}

    graph = (
        StateGraph()
        .add_node("check", check)
        .add_node("high", high_branch)
        .add_node("low", low_branch)
        .add_conditional_edges("check", lambda s: "high" if s["score"] >= 80 else "low")
        .set_entry_point("check")
    )

    high_res = asyncio.run(graph.run({"score": 90}))
    assert high_res["tier"] == "high"
    assert high_res["_history"] == ["check", "high"]

    low_res = asyncio.run(graph.run({"score": 50}))
    assert low_res["tier"] == "low"
    assert low_res["_history"] == ["check", "low"]


def test_run_with_none_state_defaults_to_empty_dict():
    async def init_node(state: dict) -> dict:
        return {**state, "initialized": True}

    graph = StateGraph().add_node("init", init_node).set_entry_point("init")
    result = asyncio.run(graph.run(None))
    assert result["initialized"] is True
    assert result["_history"] == ["init"]


def test_duplicate_node_raises_workflow_error():
    async def noop(state: dict) -> dict:
        return state

    graph = StateGraph().add_node("dup", noop)
    with pytest.raises(WorkflowError, match="节点重复"):
        graph.add_node("dup", noop)


def test_missing_entry_point_raises_workflow_error():
    graph = StateGraph()
    with pytest.raises(WorkflowError, match="未设置入口节点"):
        asyncio.run(graph.run({}))


def test_unknown_target_node_raises_workflow_error():
    async def start(state: dict) -> dict:
        return state

    graph = (
        StateGraph()
        .add_node("start", start)
        .add_edge("start", "ghost")
        .set_entry_point("start")
    )
    with pytest.raises(WorkflowError, match="未知节点"):
        asyncio.run(graph.run({}))


def test_cycle_exceeding_max_steps_raises_workflow_error():
    async def loop(state: dict) -> dict:
        return {**state, "count": state.get("count", 0) + 1}

    graph = (
        StateGraph(max_steps=5)
        .add_node("loop", loop)
        .add_edge("loop", "loop")
        .set_entry_point("loop")
    )
    with pytest.raises(WorkflowError, match="超过最大步数"):
        asyncio.run(graph.run({}, max_steps=3))
