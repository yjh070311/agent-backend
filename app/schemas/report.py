"""面试报告的请求与结果模型。"""

from pydantic import BaseModel, ConfigDict, Field


class ScoredAnswer(BaseModel):
    model_config = ConfigDict(extra="ignore")

    question: str = Field(min_length=1, max_length=2000)
    score: int = Field(ge=0, le=100)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)


class ReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_name: str = Field(default="候选人", max_length=50)
    job_title: str = Field(default="目标岗位", max_length=100)
    match_score: int = Field(ge=0, le=100)
    missing_skills: list[str] = Field(default_factory=list)
    answers: list[ScoredAnswer] = Field(default_factory=list)


class ReportResult(BaseModel):
    average_score: float
    answered: int
    best_question: str | None = None
    worst_question: str | None = None
    markdown: str