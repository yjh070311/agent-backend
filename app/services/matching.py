"""岗位匹配编排：技能打分（代码）+ 缺失技能找题（检索）。"""

from app.schemas.job import JobRequirement
from app.services.similarity import skill_match


def analyze_match(
    resume_skills: list[str],
    job: JobRequirement,
    rag_service,
    *,
    top_questions: int = 3,
) -> dict:
    """分数由代码算；题目只根据「缺失技能」检索。"""
    result = skill_match(resume_skills, job.required_skills)

    query = " ".join(result["missing"]) or " ".join(job.required_skills)
    hits = (
        rag_service.search(query, top_k=top_questions)
        if query and top_questions > 0
        else []
    )
    return {
        "score": result["score"],
        "matched": result["matched"],
        "missing": result["missing"],
        "questions": [
            {"id": h["id"], "text": h["text"], "score": h["score"]} for h in hits
        ],
    }