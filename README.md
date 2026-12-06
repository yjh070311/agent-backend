# AI-Interview (`agent-backend`)

> 基于 **FastAPI + RAG + Function Calling Agent + LangGraph** 的智能模拟面试后端服务。  
> 打通 **简历解析 → JD 解析与岗位匹配 → RAG 题库检索 → AI 维度评分 → Markdown 面试报告** 全链路，支持纯离线 Mock 测试与一键演示。

---

## 核心特性

- **简历结构化解析**：支持纯文本与 PDF 上传（MIME / 大小 / `%PDF` 文件头三重前置校验 + 文本清洗 + 失败自动自修正重试）。
- **岗位匹配与出题**：LLM 解析 JD 必备/加分技能，代码层确定性计算匹配度与缺失技能，基于缺失技能从 RAG 题库定向推荐面试题。
- **RAG 检索与评估**：本地确定性特征哈希向量（`HashingEmbedder`）+ 内存/Chroma 双后端抽象 + 规则式 Query Rewrite + `recall@k` / `MRR` 自动化评估。
- **可解释 AI 评分**：模型仅输出 4 个维度分（准确 40% / 完整 30% / 深度 15% / 表达 15%）与具体评语，总分由代码加权计算，忽略模型擅自生成的 `total`。
- **Markdown 面试报告**：聚合匹配分、能力短板、逐题复盘与分层改进建议，纯代码确定性生成。
- **多步 ReAct Agent 与状态机**：
  - `run_agent`：OpenAI-compatible Function Calling 工具循环，支持 `search_questions` / `match_skills` / `score_answer`，工具异常回填模型自愈，带最大步数保护。
  - `build_interview_graph`：基于 LangGraph `StateGraph` 的条件路由状态机（无缺失技能跳过检索与评分直接出报告），并保留自研轻量 `StateGraph` 教学实现。
- **工程化基础设施**：PBKDF2-SHA256 密码哈希 + HS256 JWT 认证、越权统一 404 防枚举、全局异常与两层错误码、`X-Request-ID` 链路追踪与耗时日志、157 个自动化测试（含 13 个子测试）。

---

## 系统架构概览

完整分层架构、状态机图、ReAct 时序图与 ER 图详见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

### 1. 系统分层架构

```mermaid
flowchart TB
    Client["Client / Swagger UI / Demo Script"]

    subgraph CrossCutting["横切层 (Core & Utils)"]
        MW["Middleware (X-Request-ID + 耗时日志)"]
        ERR["Global Exception Handlers (统一错误码)"]
        AUTH["JWT Auth Dependency (get_current_user)"]
        LIFE["Lifespan (共享 httpx2.AsyncClient 连接池)"]
    end

    subgraph Routers["路由层 (app/routers)"]
        R_SYS["health / auth / chat"]
        R_CONV["conversations / messages"]
        R_LLM["llm (ping / stream)"]
        R_BIZ["resumes / match / rag / interview / agent"]
    end

    subgraph Services["业务编排层 (app/services)"]
        S_PARSE["resume_parser / job_parser / pdf_reader"]
        S_MATCH["similarity / matching"]
        S_RAG["rag / retrieval / vector_store / embedding / query_rewrite / evaluation"]
        S_INT["scoring / report / pipeline"]
        S_AGENT["agent / tools / interview_graph / workflow"]
        S_LLM["llm_client (chat_once / chat_completion / chat_stream)"]
    end

    subgraph Storage["数据与外部依赖"]
        SQLITE[("SQLite (users / conversations / messages)")]
        CHROMA[("Memory / Chroma Vector Store")]
        LLM_API["External OpenAI-Compatible LLM API"]
    end

    Client --> MW --> Routers
    Routers -.-> ERR
    Routers --> AUTH
    Routers --> Services
    LIFE --> S_LLM
    R_CONV --> SQLITE
    R_SYS --> SQLITE
    S_RAG --> CHROMA
    S_PARSE --> S_LLM
    S_INT --> S_LLM
    S_AGENT --> S_LLM
    S_LLM --> LLM_API
```

### 2. 核心业务链路

```mermaid
flowchart LR
    A["简历文本 / PDF 上传"] --> B["pdf_reader + resume_parser"]
    C["岗位 JD 文本"] --> D["job_parser"]
    B --> E["skill_match (代码算分)"]
    D --> E
    E -->|"存在缺失技能"| F["RAG 题库检索 (Query Rewrite + Vector)"]
    E -->|"全部命中"| H["report (Markdown 报告)"]
    F --> G["scoring (LLM 维度分 + 代码加权)"]
    G --> H
```

---

## 技术栈

| 类别 | 技术 / 库 | 说明 |
| --- | --- | --- |
| Web 框架 | Python 3.13 / FastAPI 0.141 / Uvicorn | 异步 REST API 与 SSE 流式响应 |
| 数据校验与配置 | Pydantic 2 / pydantic-settings | 请求/响应强类型校验与 `.env` 配置加载 |
| 数据库与 ORM | SQLAlchemy 2.1 / SQLite | `User` / `Conversation` / `Message` 三表与级联删除 |
| 认证与安全 | PyJWT / `hashlib.pbkdf2_hmac` | 无状态 JWT（HS256）与加盐 PBKDF2-SHA256 |
| LLM 通信 | `httpx2.AsyncClient` | 共享连接池、OpenAI-compatible 非流式/工具调用/SSE |
| RAG 与向量库 | `HashingEmbedder` / ChromaDB | 内存与持久化双检索后端，支持 `where` 过滤 |
| 工作流编排 | LangGraph 1.2 + 自研 `StateGraph` | 条件路由状态机与递归保护 |
| 文档处理 | `pdfplumber` | PDF 逐页文本提取与去重清洗 |
| 自动化测试 | `pytest` + `httpx2.MockTransport` | 157 个用例 + 13 个子测试，完全离线可复现 |

---

## 快速开始

### 1. 环境准备

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### 2. 配置环境变量

```powershell
Copy-Item .env.example .env
```

按需在 `.env` 中配置以下变量：

| 变量名 | 默认值 | 说明 |
| --- | --- | --- |
| `LLM_API_KEY` | `""` | OpenAI-compatible 模型 API Key（调用真实模型必填） |
| `LLM_BASE_URL` | `https://api.deepseek.com` | 模型服务基地址 |
| `LLM_MODEL` | `deepseek-chat` | 默认模型名称 |
| `LLM_TIMEOUT_SECONDS` | `90.0` | 上游 LLM 请求超时（秒） |
| `JWT_SECRET` | `dev-only-secret-change-me` | JWT 签名密钥（生产环境务必替换为随机 32+ 字节密钥） |
| `VECTOR_BACKEND` | `memory` | 向量检索后端：`memory` 或 `chroma` |
| `CHROMA_PATH` | `data/chroma` | Chroma 持久化目录 |
| `QUERY_REWRITE` | `True` | 是否启用规则式 Query Rewrite |

### 3. 初始化数据库与启动服务

```powershell
.\.venv\Scripts\python.exe init_db.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

服务启动后可访问：
- Swagger 交互文档：`http://127.0.0.1:8000/docs`
- 健康检查：`http://127.0.0.1:8000/health`

### 4. 一键离线全链路演示（不消耗 API 额度）

```powershell
.\.venv\Scripts\python.exe scripts\demo_pipeline.py
```

演示脚本使用 `httpx2.MockTransport` 模拟大模型输出，运行后会在 `reports/demo-report.md` 生成完整面试报告。

---

## 测试指南

项目采用 `pytest` + `httpx2.MockTransport` + 临时 SQLite 数据库实现 100% 离线确定性测试，集中式 Mock 数据位于 `tests/mock_data.py`。

```powershell
# 运行全量测试
.\.venv\Scripts\python.exe -m pytest -q

# 运行详细模式
.\.venv\Scripts\python.exe -m pytest -v

# 按模块运行
.\.venv\Scripts\python.exe -m pytest tests/test_api_endpoints.py tests/test_edge_cases.py -v
```

### 测试覆盖总览

| 测试文件 | 覆盖模块 |
| --- | --- |
| `tests/mock_data.py` | 集中式简历/JD/评分/报告/PDF/LLM/SSE/ToolCall Mock 工厂 |
| `tests/test_core_and_utils.py` | `security`、`deps`、`response`、`errors`、`middleware`、`logging_config`、`health` |
| `tests/test_auth_api.py` | 注册、登录、防用户名枚举、无效 Token |
| `tests/test_conversation_api.py` | 会话 CRUD、分页总数、跨用户越权 404 隔离 |
| `tests/test_chat_api.py` | 多轮对话校验、数值强转、13 组非法参数边界 |
| `tests/test_database.py` | ORM 关联、按角色查询、SQLite 外键级联删除 |
| `tests/test_api_endpoints.py` | `messages` / `llm` / `resumes` / `match` / `rag` / `interview` / `agent` 全路由 HTTP 集成测试 |
| `tests/test_llm_client.py` / `test_llm_stream.py` | `chat_once` / `chat_stream` 正常响应与 401/429/超时/断流处理 |
| `tests/test_resume_parser.py` / `test_pdf_reader.py` | 简历 JSON 解析、代码块清洗、重试、PDF 提取清洗 |
| `tests/test_job_match.py` / `test_similarity.py` | JD 解析、技能规范化打分、缺失技能出题 |
| `tests/test_rag.py` / `test_retrieval.py` / `test_chroma_retriever.py` / `test_query_rewrite.py` / `test_evaluation.py` | 向量化、内存与 Chroma 检索、查询改写、recall@k 与 MRR 评估 |
| `tests/test_scoring.py` / `test_report.py` / `test_pipeline.py` | 加权评分、Markdown 报告生成、五步全链路编排 |
| `tests/test_agent.py` / `test_workflow.py` / `test_custom_workflow.py` | ReAct Agent 工具调用、LangGraph 状态机、自研 `StateGraph` |
| `tests/test_edge_cases.py` | 全服务层边界条件与异常分支回归用例 |

---

## 目录结构

```text
agent-backend/
├── app/
│   ├── core/              # 配置(config)、日志(logging_config)、中间件(middleware)、生命周期(lifespan)
│   ├── models/            # SQLAlchemy ORM：user / conversation / message
│   ├── schemas/           # Pydantic 请求与响应模型
│   ├── routers/           # HTTP 路由：health / auth / chat / conversations / messages / llm / resumes / match / rag / interview / agent
│   ├── services/          # 业务服务：解析、匹配、RAG、评分、报告、Agent、LangGraph、LLM 客户端
│   ├── utils/             # 统一响应(response)、异常(errors)、鉴权依赖(deps)、安全(security)
│   ├── database.py        # SQLite 引擎、外键开启、Session 工厂
│   └── main.py            # FastAPI 应用装配入口
├── docs/
│   ├── API.md             # 完整 REST API 与 SSE 接口文档
│   └── ARCHITECTURE.md    # 系统架构、业务链路、状态机、时序与 ER 图
├── scripts/               # demo_pipeline.py 一键离线演示脚本
├── tests/                 # 157 个自动化测试 + 集中式 mock_data.py
├── init_db.py             # SQLite 建表脚本
├── pytest.ini             # pytest 配置
├── requirements.txt       # Python 依赖清单
├── .env.example           # 环境变量示例
└── README.md              # 项目总览
```

---

## 文档导航

- **接口文档**：[docs/API.md](docs/API.md) — 统一响应格式、完整业务错误码表、全部接口参数与示例。
- **架构设计**：[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — 分层架构图、端到端数据流、LangGraph 状态机、ReAct Agent 时序图、数据库 ER 图与关键设计决策。
