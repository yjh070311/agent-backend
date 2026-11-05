"""状态机接口的请求与响应模型。"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class GraphRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resume_skills: list[str] = Field(default_factory=list)
    job_skills: list[str] = Field(min_length=1)


class GraphRunResult(BaseModel):
    score: int
    matched: list[str]
    missing: list[str]
    history: list[str]
    report: dict[str, Any]
