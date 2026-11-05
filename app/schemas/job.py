"""岗位 JD 与匹配分析的模型。"""

from pydantic import BaseModel, ConfigDict, Field


class JobRequirement(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str = Field(default="")
    seniority: str = Field(default="", description="实习/校招/社招")
    required_skills: list[str] = Field(default_factory=list)
    bonus_skills: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)


class MatchAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_text: str = Field(min_length=10, max_length=10000)
    resume_skills: list[str] = Field(default_factory=list)
    top_questions: int = Field(default=3, ge=0, le=5)


class QuestionHit(BaseModel):
    id: str
    text: str
    score: float


class MatchAnalyzeResult(BaseModel):
    job: JobRequirement
    score: int
    matched: list[str]
    missing: list[str]
    questions: list[QuestionHit]