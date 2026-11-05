"""最小 Agent 循环：模型提议工具 → 代码执行 → 结果回填 → 再问模型。"""

import json

from app.services.llm_client import chat_completion
from app.utils.errors import BusinessException


class AgentError(BusinessException):
    def __init__(self, message: str) -> None:
        super().__init__(code=50004, message=message, status_code=502)


async def run_agent(
    http,
    messages: list[dict],
    tool_schemas: list[dict],
    *,
    rag_service,
    max_steps: int = 4,
) -> dict:
    """最多 max_steps 轮；模型不再请求工具时返回最终答案。"""
    trace: list[dict] = []
    conversation = list(messages)

    for step in range(1, max_steps + 1):
        message = await chat_completion(http, conversation, tools=tool_schemas)
        tool_calls = message.get("tool_calls") or []

        if not tool_calls:
            return {
                "answer": message.get("content") or "",
                "steps": step,
                "trace": trace,
            }

        conversation.append(
            {
                "role": "assistant",
                "content": message.get("content"),
                "tool_calls": tool_calls,
            }
        )

        for call in tool_calls:
            function = call.get("function") or {}
            name = function.get("name", "")
            raw_arguments = function.get("arguments") or "{}"
            try:
                arguments = json.loads(raw_arguments)
            except json.JSONDecodeError:
                arguments = {}

            try:
                from app.services.tools import execute_tool

                result = await execute_tool(name, arguments, rag_service, http)
            except Exception as exc:  # 工具失败要回填给模型，不能中断循环
                result = {"error": f"{type(exc).__name__}: {exc}"}

            trace.append(
                {
                    "step": step,
                    "tool": name,
                    "arguments": arguments,
                    "result": result,
                }
            )
            conversation.append(
                {
                    "role": "tool",
                    "tool_call_id": call.get("id", ""),
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )

    raise AgentError(f"超过最大步数 {max_steps}，模型仍未给出最终答案")
