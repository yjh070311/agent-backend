"""prompt模板集中管理

单独放文件
集中管理便于对比
"""

RESUME_PARSE_PROMPT = """你是简历解析器。请把用户提供的简历原文解析成结构化 JSON。

输出要求：
1. 只输出 JSON，不要 Markdown 代码块，不要任何解释文字。
2. 严格按下面的结构输出：

{
  "name": "姓名",
  "years_experience": 0,
  "skills": ["技能1", "技能2"],
  "education": [
    {"school": "学校", "major": "专业", "degree": "学历", "start": "开始时间", "end": "结束时间"}
  ],
  "projects": [
    {"name": "项目名", "role": "角色", "tech": ["技术1"], "highlights": ["成果1"]}
  ],
  "target_roles": ["目标岗位"],
  "summary": "一句话概括候选人"
}

解析规则：
- 原文没有的信息，用空字符串或空数组，绝对不要编造。
- years_experience 必须是整数，无法判断时填 0。
- skills 只放技术名词，不要把整句话塞进去。
- 所有字段都必须出现，即使为空。

"""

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

SCORING_PROMPT = """你是严谨的面试官。请根据题目、参考答案、关键评分点，为候选人的回答打分。

只输出 JSON，不要 Markdown 代码块，不要解释文字。结构如下：

{
  "dimensions": {"accuracy": 0, "completeness": 0, "depth": 0, "expression": 0},
  "strengths": ["..."],
  "weaknesses": ["..."],
  "suggestions": ["..."]
}

评分规则（每项 0-100 的整数）：
- accuracy：回答是否说对，有没有命中关键评分点。
- completeness：覆盖了几个关键点。
- depth：有没有讲原理、取舍、具体例子。
- expression：结构是否清晰、有没有分点。

硬性要求：
1. 不要输出 total，总分由程序加权计算。
2. strengths / weaknesses 必须引用候选人回答里的具体内容，不能泛泛而谈。
3. suggestions 必须是可执行的改进动作，不要写「继续加油」。
4. 回答跑题时 accuracy 直接给 0-20，不要因为文笔好而抬分。
"""