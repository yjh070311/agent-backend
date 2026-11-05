"""把匹配结果与逐题评分聚合成一份 Markdown 报告。"""

from app.schemas.report import ReportRequest, ReportResult


def _join(items: list[str], fallback: str = "暂无") -> str:
    return "；".join(items) if items else fallback


def build_report(request: ReportRequest) -> ReportResult:
    answers = request.answers
    scores = [answer.score for answer in answers]
    average = round(sum(scores) / len(scores), 1) if scores else 0.0
    best = max(answers, key=lambda item: item.score) if answers else None
    worst = min(answers, key=lambda item: item.score) if answers else None

    lines: list[str] = [
        f"# 面试报告：{request.candidate_name}",
        "",
        f"- 目标岗位：{request.job_title}",
        f"- 岗位匹配度：{request.match_score}%",
        f"- 已答题数：{len(answers)}",
        f"- 平均得分：{average}",
    ]
    if best is not None:
        lines.append(f"- 表现最好：{best.question}（{best.score} 分）")
    if worst is not None:
        lines.append(f"- 最需补强：{worst.question}（{worst.score} 分）")

    lines += ["", "## 能力短板"]
    if request.missing_skills:
        lines += [f"- {skill}" for skill in request.missing_skills]
    else:
        lines.append("- 暂无明显缺口")

    lines += ["", "## 逐题复盘"]
    if not answers:
        lines.append("暂无答题记录。")
    for index, answer in enumerate(answers, start=1):
        lines += [
            "",
            f"### {index}. {answer.question}",
            f"- 得分：{answer.score}",
            f"- 优点：{_join(answer.strengths)}",
            f"- 不足：{_join(answer.weaknesses)}",
        ]

    lines += ["", "## 下一步建议"]
    if not answers:
        lines.append("- 先完成至少一道题，报告才有可分析的数据。")
    else:
        if request.missing_skills:
            lines.append(
                f"- 优先补齐：{request.missing_skills[0]}，并准备一个可讲 5 分钟的项目案例。"
            )
        if worst is not None and worst.score < 60:
            lines.append(f"- 重练「{worst.question}」：先讲结论，再讲原理，最后给例子。")
        if average >= 80:
            lines.append("- 整体表现不错，下一步把回答压缩到 2 分钟内并补充量化结果。")

    markdown = "\n".join(lines).strip() + "\n"
    return ReportResult(
        average_score=average,
        answered=len(answers),
        best_question=best.question if best else None,
        worst_question=worst.question if worst else None,
        markdown=markdown,
    )
