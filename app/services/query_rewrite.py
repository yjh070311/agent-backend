"""Query rewrite：把口语化问法扩成题库里的术语。

为什么先做规则版：
    它不需要模型、结果确定、可直接测。用评估集验证它确实提升 recall 后，
    再考虑换成 LLM 改写（接口不变）。
"""

from dataclasses import dataclass


SYNONYM_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("切成小块", "分成小块", "切段", "分块", "长文本"), "chunk 切分"),
    (("登录凭证", "登录状态", "令牌"), "JWT 无状态"),
    (("程序能直接用的数据", "结构化数据", "能解析的数据"), "结构化 JSON 输出"),
    (("相似度排序", "向量相似"), "余弦相似度 top-k"),
)


@dataclass(frozen=True)
class QueryRewriter:
    """规则版改写器：命中同义词就把标准术语追加到查询后面。"""

    def rewrite(self, query: str) -> str:
        added: list[str] = []
        for keywords, expansion in SYNONYM_RULES:
            if any(keyword in query for keyword in keywords) and expansion not in query:
                added.append(expansion)
        if not added:
            return query
        return query + " " + " ".join(added)


    JD_PARSE_PROMPT = """你是岗位 JD 解析器。请把用户提供的 JD 原文解析成结构化 JSON。

只输出 JSON，不要 Markdown 代码块，不要解释文字。结构如下：

{
  "title": "岗位名",
  "seniority": "实习/校招/社招",
  "required_skills": ["必备技能"],
  "bonus_skills": ["加分技能"],
  "responsibilities": ["职责1"]
}

规则：
- 原文没有的信息填空字符串或空数组，不要编造。
- required_skills 只放「明确要求」的技术名词；「熟悉/了解/掌握」都算要求。
- bonus_skills 只放「优先/加分/熟悉者优先」这类。
- responsibilities 用短句，不要照抄整段。
"""
