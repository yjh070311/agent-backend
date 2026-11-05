"""全链路编排：简历 → 岗位 → 匹配 → 出题 → 评分 → 报告。"""

from app.schemas.interview import InterviewScoreRequest
from app.schemas.report import ReportRequest, ScoredAnswer
from app.services.job_parser import parse_job_text
from app.services.knowledge_base import QUESTION_DETAILS
from app.services.matching import analyze_match
from app.services.report import build_report
from app.services.resume_parser import parse_resume_text
from app.services.scoring import score_answer


async def run_pipeline(
    *,
    resume_text: str,
    job_text: str,
    answers: dict[str, str],
    http,
    rag_service,
    max_questions: int = 3,
) -> dict:
    """按业务顺序跑完整链路，返回每一步的结构化结果。"""
    profile = await parse_resume_text(http, resume_text)
    job = await parse_job_text(http, job_text)
    match = analyze_match(
        profile.skills,
        job,
        rag_service,
        top_questions=max_questions,
    )

    scored: list[dict] = []
    for question in match["questions"]:
        detail = QUESTION_DETAILS.get(
            question["id"],
            {
                "reference_answer": "请给出定义、原理与例子。",
                "key_points": [question["text"]],
            },
        )
        result = await score_answer(
            http,
            InterviewScoreRequest(
                question=question["text"],
                reference_answer=detail["reference_answer"],
                key_points=detail["key_points"],
                user_answer=answers.get(question["id"], "（未作答）"),
            ),
        )
        scored.append(
            {
                "question": question["text"],
                "score": result.total,
                "strengths": result.strengths,
                "weaknesses": result.weaknesses,
            }
        )

    report = build_report(
        ReportRequest(
            candidate_name=profile.name or "候选人",
            job_title=job.title or "目标岗位",
            match_score=match["score"],
            missing_skills=match["missing"],
            answers=[ScoredAnswer(**item) for item in scored],
        )
    )

    return {
        "profile": profile,
        "job": job,
        "match": match,
        "scored": scored,
        "report": report,
    }
