from app.schemas.report import ReportRequest, ScoredAnswer
from app.services.report import build_report


def make_request(**overrides) -> ReportRequest:
    data = {
        "candidate_name": "张三",
        "job_title": "AI Agent 实习",
        "match_score": 67,
        "missing_skills": ["RAG"],
        "answers": [
            ScoredAnswer(
                question="什么是 RAG？",
                score=80,
                strengths=["讲清了检索与生成的关系"],
                weaknesses=["没提评估方式"],
            ),
            ScoredAnswer(
                question="召回和排序有什么区别？",
                score=55,
                strengths=["区分了两个阶段"],
                weaknesses=["没提 top-k 的边界"],
            ),
        ],
    }
    data.update(overrides)
    return ReportRequest(**data)


def test_report_contains_overview():
    report = build_report(make_request())
    assert "# 面试报告：张三" in report.markdown
    assert "岗位匹配度：67%" in report.markdown
    assert "平均得分：67.5" in report.markdown
    assert report.answered == 2


def test_report_lists_missing_skills():
    report = build_report(make_request(missing_skills=["RAG", "Docker"]))
    assert "- RAG" in report.markdown
    assert "- Docker" in report.markdown


def test_report_marks_best_and_worst():
    report = build_report(make_request())
    assert report.best_question == "什么是 RAG？"
    assert report.worst_question == "召回和排序有什么区别？"
    assert "最需补强" in report.markdown


def test_empty_answers_reports_zero_average():
    report = build_report(make_request(answers=[]))
    assert report.average_score == 0.0
    assert "暂无答题记录" in report.markdown
