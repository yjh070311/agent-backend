"""面试评分的请求、模型输出与最终结果。"""

from pydantic import BaseModel, ConfigDict, Field


class ScoreDimension(BaseModel):
    model_config = ConfigDict(extra="ignore")

    accuracy: int = Field(ge=0, le=100, description="是否命中关键点")
    completeness: int = Field(ge=0, le=100, description="覆盖了多少关键点")
    depth: int = Field(ge=0, le=100, description="有没有原理、取舍、例子")
    expression: int = Field(ge=0, le=100, description="结构是否清晰")


class ScoreFeedback(BaseModel):
    """模型只输出这些字段；total 由代码算。"""

    model_config = ConfigDict(extra="ignore")

    dimensions: ScoreDimension
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)


class InterviewScoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=2000)
    reference_answer: str = Field(min_length=1, max_length=8000)
    key_points: list[str] = Field(min_length=1, max_length=10)
    user_answer: str = Field(min_length=1, max_length=8000)


class InterviewScoreResult(BaseModel):
    total: int
    dimensions: ScoreDimension
    strengths: list[str]
    weaknesses: list[str]
    suggestions: list[str]