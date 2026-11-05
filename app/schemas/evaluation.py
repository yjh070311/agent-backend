from pydantic import BaseModel, Field


class EvalCaseResult(BaseModel):
    query: str
    expected: list[str]
    retrieved: list[str]
    rank: int | None = Field(default=None, description="首次命中的位置，1-based")
    hit: bool


class EvaluationResult(BaseModel):
    top_k: int
    recall_at_k: float
    mrr: float
    cases: list[EvalCaseResult]