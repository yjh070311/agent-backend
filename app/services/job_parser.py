"""岗位 JD -> 结构化要求。"""

import json
from typing import Any

import httpx2
from pydantic import ValidationError

from app.schemas.job import JobRequirement
from app.services.llm_client import chat_once
from app.services.prompts import JD_PARSE_PROMPT
from app.services.resume_parser import strip_code_fences
from app.utils.errors import BusinessException


class JobParseError(BusinessException):
    def __init__(self, message: str) -> None:
        super().__init__(code=42212, message=message, status_code=422)


async def parse_job_text(
    http: httpx2.AsyncClient,
    text: str,
    *,
    max_attempts: int = 2,
) -> JobRequirement:
    if not text.strip():
        raise JobParseError("岗位描述为空")

    messages: list[dict[str, str]] = [
        {"role": "system", "content": JD_PARSE_PROMPT},
        {"role": "user", "content": text[:8000]},
    ]
    last_error = ""

    for attempt in range(1, max_attempts + 1):
        result = await chat_once(http, messages, temperature=0.0, max_tokens=1024)
        raw = result["content"]

        try:
            data: Any = json.loads(strip_code_fences(raw))
            return JobRequirement.model_validate(data)
        except (json.JSONDecodeError, ValidationError) as exc:
            last_error = str(exc)[:200]
            if attempt >= max_attempts:
                break
            messages = messages + [
                {"role": "assistant", "content": raw},
                {"role": "user", "content": f"上面的输出无法解析：{last_error}。请只输出合法 JSON。"},
            ]

    raise JobParseError(f"JD 解析失败：{last_error}")