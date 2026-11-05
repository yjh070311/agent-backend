"""面试评分：模型给维度分，代码加权算总分。"""

import json
from typing import Any

import httpx2
from pydantic import ValidationError

from app.schemas.interview import (
    InterviewScoreRequest,
    InterviewScoreResult,
    ScoreDimension,
    ScoreFeedback,
)
from app.services.llm_client import chat_once
from app.services.prompts import SCORING_PROMPT
from app.services.resume_parser import strip_code_fences
from app.utils.errors import BusinessException


WEIGHTS: dict[str, float] = {
    "accuracy": 0.40,
    "completeness": 0.30,
    "depth": 0.15,
    "expression": 0.15,
}


class ScoreError(BusinessException):
    def __init__(self, message: str) -> None:
        super().__init__(code=42213, message=message, status_code=422)


def compute_total(dimensions: ScoreDimension) -> int:
    raw = sum(getattr(dimensions, name) * weight for name, weight in WEIGHTS.items())
    return int(round(raw))


def build_scoring_messages(request: InterviewScoreRequest) -> list[dict[str, str]]:
    key_points = "\n".join(f"- {point}" for point in request.key_points)
    return [
        {"role": "system", "content": SCORING_PROMPT},
        {
            "role": "user",
            "content": (
                f"题目：{request.question}\n\n"
                f"参考答案：{request.reference_answer}\n\n"
                f"关键评分点：\n{key_points}\n\n"
                f"候选人回答：{request.user_answer}"
            ),
        },
    ]


async def score_answer(
    http: httpx2.AsyncClient,
    request: InterviewScoreRequest,
    *,
    max_attempts: int = 2,
) -> InterviewScoreResult:
    messages = build_scoring_messages(request)
    last_error = ""

    for attempt in range(1, max_attempts + 1):
        result = await chat_once(http, messages, temperature=0.0, max_tokens=1024)
        raw = result["content"]
        try:
            data: Any = json.loads(strip_code_fences(raw))
            feedback = ScoreFeedback.model_validate(data)
            return InterviewScoreResult(
                total=compute_total(feedback.dimensions),
                dimensions=feedback.dimensions,
                strengths=feedback.strengths,
                weaknesses=feedback.weaknesses,
                suggestions=feedback.suggestions,
            )
        except (json.JSONDecodeError, ValidationError) as exc:
            last_error = str(exc)[:200]
            if attempt >= max_attempts:
                break
            messages = messages + [
                {"role": "assistant", "content": raw},
                {"role": "user", "content": f"上面的输出无法解析：{last_error}。请只输出合法 JSON。"},
            ]

    raise ScoreError(f"评分失败：{last_error}")