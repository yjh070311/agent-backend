"""最小状态机：节点 + 边 + 条件边 + 最大步数。"""

from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

State = dict[str, Any]
Node = Callable[[State], Awaitable[State]]
Router = Callable[[State], str]

END = "__end__"


class WorkflowError(Exception):
    """状态机配置或执行错误。"""


@dataclass
class StateGraph:
    entry: str | None = None
    max_steps: int = 20
    _nodes: dict[str, Node] = field(default_factory=dict)
    _edges: dict[str, str] = field(default_factory=dict)
    _routers: dict[str, Router] = field(default_factory=dict)

    def add_node(self, name: str, node: Node) -> "StateGraph":
        if name in self._nodes:
            raise WorkflowError(f"节点重复：{name}")
        self._nodes[name] = node
        return self

    def add_edge(self, source: str, target: str) -> "StateGraph":
        self._edges[source] = target
        return self

    def add_conditional_edges(self, source: str, router: Router) -> "StateGraph":
        self._routers[source] = router
        return self

    def set_entry_point(self, name: str) -> "StateGraph":
        self.entry = name
        return self

    async def run(self, state: State | None = None, *, max_steps: int | None = None) -> State:
        if self.entry is None:
            raise WorkflowError("未设置入口节点")

        current = self.entry
        result: State = dict(state or {})
        history: list[str] = []
        limit = max_steps or self.max_steps

        for _ in range(limit):
            if current == END:
                break
            if current not in self._nodes:
                raise WorkflowError(f"未知节点：{current}")

            result = await self._nodes[current](result)
            history.append(current)

            if current in self._routers:
                current = self._routers[current](result)
            else:
                current = self._edges.get(current, END)
        else:
            raise WorkflowError(f"超过最大步数 {limit}，可能存在环")

        result["_history"] = history
        return result
