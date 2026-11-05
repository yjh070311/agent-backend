# AI-Interview：基于 RAG 与 Agent 的智能模拟面试系统

> 面向求职场景的 AI 模拟面试后端：**简历解析 → 岗位匹配 → RAG 出题 → AI 评分 → 面试报告**，全链路可运行、可测试、可演示。

## 一句话定位

它不是"调个模型聊两句"的 Demo，而是一条完整的业务链路：结构化数据在每一步之间流转，关键判断（匹配分、总分）由代码计算，模型负责抽取与生成。

---

## 功能

- **简历解析**：纯文本 / PDF 上传 → 清洗 → 结构化候选人画像
- **岗位匹配**：JD 解析 → 技能逐项比对 → 匹配分 + 缺失项 + 推荐题目
- **题库 RAG**：Embedding 检索、Chroma 持久化、query rewrite、recall/MRR 评估
- **AI 评分**：模型给维度分（准确/完整/深度/表达），代码按权重算总分
- **面试报告**：匹配结果 + 逐题复盘 → Markdown 报告
- **Agent**：Function Calling + 多步 ReAct（上一步结果决定下一步）
- **工作流**：LangGraph 状态机（条件路由 + 递归保护）
- **工程化**：JWT 认证、统一响应、业务错误码、request_id 日志、98 个自动化测试

---

## 架构

```mermaid
flowchart LR
    A[简历文本/PDF] --> B[简历解析]
    C[JD 文本] --> D[JD 解析]
    B --> E[岗位匹配]
    D --> E
    E -->|缺失技能| F[RAG 检索题库]
    E -->|无缺失| H[面试报告]
    F --> G[AI 评分]
    G --> H
    H --> I[Markdown 报告]
```

分层：

```text
HTTP 请求
  ↓
routers/     接参数、调服务、返回统一外壳
  ↓
services/    业务编排：解析、匹配、检索、评分、报告、Agent
  ↓
schemas/     Pydantic 校验输入、定义输出
  ↓
models/      SQLAlchemy 数据模型
  ↓
database     会话管理

横切：core/middleware（request_id + 耗时）
      utils/errors（统一异常与错误码）
      utils/deps（当前登录用户）
```

依赖方向只能从上往下，`models` 不 import `routers`。

---

## 技术栈

| 技术 | 用途 |
| --- | --- |
| Python 3.13 / FastAPI 0.141 | 异步 Web 服务 |
| Pydantic 2 / pydantic-settings | 请求校验 + 配置管理 |
| SQLAlchemy 2.1 / SQLite | ORM 与本地持久化 |
| PyJWT / PBKDF2 | 登录认证与密码哈希 |
| httpx2 | 异步 LLM HTTP 客户端 |
| LangGraph 1.2 | 状态机编排 |
| Chroma | 向量检索（可切换 memory） |
| pdfplumber | PDF 文本提取 |
| pytest | 98 个测试，覆盖核心链路与异常分支 |

---

## 快速开始

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

Copy-Item .env.example .env      # 填入 LLM_API_KEY / JWT_SECRET
python init_db.py                # 建表
python -m uvicorn app.main:app --reload
```

打开 http://127.0.0.1:8000/docs 。

### 跑测试

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

### 一键演示（不花钱）

```powershell
.\.venv\Scripts\python.exe scripts\demo_pipeline.py
```

输出：

```text
① 简历画像： 张三 ['Python', 'FastAPI', 'SQLAlchemy']
② 岗位要求： AI Agent 应用开发实习 ['Python', 'FastAPI', 'RAG']
③ 匹配结果： 67 缺失 ['RAG']
④ 评分题目数： 3
⑤ 报告已写入： reports\demo-report.md
```

演示用 `MockTransport` 模拟模型，结果可复现、不消耗额度。

---

## 接口

| 方法 | 路径 | 说明 | 认证 |
| --- | --- | --- | --- |
| POST | `/auth/register` | 注册 | 否 |
| POST | `/auth/login` | 登录换 token | 否 |
| POST | `/resume/parse` | 简历文本 → 结构化画像 | 是 |
| POST | `/resume/upload` | PDF 上传 → 画像 | 是 |
| POST | `/match/skills` | 技能集合打分 | 是 |
| POST | `/match/analyze` | JD 解析 + 匹配 + 推荐题 | 是 |
| POST | `/rag/search` | 题库检索（带引用） | 是 |
| GET | `/rag/evaluate` | recall@k / MRR | 是 |
| POST | `/llm/ping` | 模型连通性检查 | 是 |
| POST | `/llm/stream` | SSE 流式输出 | 是 |
| POST | `/interview/score` | 单题评分 | 是 |
| POST | `/interview/report` | 生成 Markdown 报告 | 是 |
| POST | `/interview/graph` | LangGraph 状态机执行 | 是 |
| POST | `/agent/ask` | 工具调用 Agent | 是 |
| GET | `/conversation` | 会话列表（分页） | 是 |
| GET | `/health` | 健康检查 | 否 |

---

## 五个关键设计

1. **匹配分由代码算**：模型只做逐项判断，`score = 命中数 / 必备技能数 × 100`，可复现、可解释。
2. **评分总分由代码加权**：模型给四个维度分，代码按 0.4/0.3/0.15/0.15 计算；模型擅自给 total 会被忽略。
3. **错误码分两层**：HTTP 状态码表达传输语义，业务码表达原因（40402 不存在 / 42200 校验 / 42901 限流 / 50201 上游）。
4. **越权返回 404**：避免通过 403 泄露"资源是否存在"。
5. **可复现演示**：demo 用 MockTransport，同一输入永远同一份报告。

---

## 目录

```text
agent-backend/
├── app/
│   ├── core/          # 配置、日志、中间件、lifespan
│   ├── models/        # user / conversation / message
│   ├── schemas/       # 请求与响应模型
│   ├── routers/       # auth / resume / match / rag / interview / agent
│   ├── services/      # 解析、匹配、检索、评分、报告、Agent、状态机
│   └── utils/         # 统一响应、异常、依赖、安全
├── tests/             # 98 个测试
├── scripts/           # demo_pipeline.py / import_questions.py
├── reports/           # 生成的报告
├── docs/              # 每日学习记录
├── .env.example
├── requirements.txt
└── README.md
```

---

## 已知限制

- 数据库为 SQLite，未做并发写优化；生产可迁移 PostgreSQL。
- 简历目前支持文本与 PDF，扫描件返回 422，不做 OCR。
- RAG 用特征哈希向量做 v0，语义能力有限；可替换为真实 Embedding 服务。
- 暂无 refresh token、权限角色与限流中间件。
- 报告只输出 Markdown，未做 HTML/PDF 导出。

## 后续计划

- Docker Compose 一键启动
- 接入真实 Embedding 与重排序模型
- 面试会话落库、历史报告对比
- GitHub Actions 持续集成
