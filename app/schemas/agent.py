"""Agent 请求、工具调用记录与结果模型。"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AgentAskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=2000)


class ToolCallRecord(BaseModel):
    step: int
    tool: str
    arguments: dict[str, Any]
    result: dict[str, Any]


class AgentResult(BaseModel):
    answer: str
    steps: int
    trace: list[ToolCallRecord]
