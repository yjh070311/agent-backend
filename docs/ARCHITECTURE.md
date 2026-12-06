# 系统架构设计（ARCHITECTURE）

本文档用 Mermaid 图表完整呈现 `agent-backend` 的分层架构、核心业务数据流、LangGraph 状态机、ReAct Agent 工具调用时序以及数据库 ER 模型。

---

## 1. 系统分层架构图

依赖方向严格自上而下：`routers -> services -> schemas / models -> database`。横切关注点通过中间件、依赖注入和全局异常处理器解耦。

```mermaid
flowchart TB
    subgraph Entry["接入与横切层"]
        CLIENT["HTTP Client / Swagger UI"]
        MW["app/core/middleware.py\n(X-Request-ID + 耗时统计)"]
        ERR["app/utils/errors.py\n(BusinessException / 422 / HTTP / 500)"]
        DEPS["app/utils/deps.py\n(Bearer JWT 解析与用户加载)"]
        LIFE["app/core/lifespan.py\n(共享 httpx2.AsyncClient)"]
    end

    subgraph Routers["路由层 (app/routers)"]
        R_AUTH["auth.py\n/auth/register, /login"]
        R_CONV["conversations.py & messages.py\n/conversation/*"]
        R_CHAT["chat.py & health.py\n/chat, /health"]
        R_LLM["llm.py\n/llm/ping, /stream"]
        R_RES["resumes.py\n/resume/parse, /upload"]
        R_MAT["match.py\n/match/skills, /analyze"]
        R_RAG["rag.py\n/rag/search, /evaluate"]
        R_INT["interview.py\n/interview/score, /report, /graph"]
        R_AGT["agent.py\n/agent/ask"]
    end

    subgraph Services["业务服务层 (app/services)"]
        S_PDF["pdf_reader.py\nPDF 抽取与清洗"]
        S_PARSE["resume_parser.py & job_parser.py\n结构化抽取 + 自修正重试"]
        S_SIM["similarity.py & matching.py\n技能集合打分 + 缺口推题"]
        S_RAG["rag.py + rag_runtime.py\nquery_rewrite + embedding + retrieval/vector_store"]
        S_EVAL["evaluation.py\nrecall@k & MRR 评估"]
        S_SCORE["scoring.py & report.py\n维度评分 + 加权总分 + Markdown 报告"]
        S_PIPE["pipeline.py\n五步全链路编排"]
        S_WF["interview_graph.py & workflow.py\nLangGraph / 自研 StateGraph"]
        S_AGT["agent.py & tools.py\nReAct 工具调用循环"]
        S_LLM["llm_client.py\nchat_once / chat_completion / chat_stream"]
    end

    subgraph Infra["持久化与外部服务"]
        DB[("SQLite\napp/database.py + models/")]
        VS[("InMemoryRetriever /\nChromaRetriever")]
        LLM["OpenAI-Compatible\nLLM Provider"]
    end

    CLIENT --> MW
    MW --> Routers
    Routers -.异常捕获.-> ERR
    Routers --> DEPS
    LIFE -.挂载 app.state.llm_http.-> S_LLM

    R_AUTH --> DB
    R_CONV --> DB
    R_LLM --> S_LLM
    R_RES --> S_PDF --> S_PARSE --> S_LLM
    R_MAT --> S_PARSE
    R_MAT --> S_SIM --> S_RAG
    R_RAG --> S_RAG --> VS
    R_RAG --> S_EVAL --> S_RAG
    R_INT --> S_SCORE --> S_LLM
    R_INT --> S_WF --> S_RAG
    R_AGT --> S_AGT --> S_LLM
    S_AGT --> S_RAG
    S_AGT --> S_SIM
    S_AGT --> S_SCORE
    S_PIPE --> S_PARSE
    S_PIPE --> S_SIM
    S_PIPE --> S_SCORE
    S_LLM --> LLM
```

---

## 2. 端到端面试业务流（`pipeline.py`）

```mermaid
flowchart LR
    U1["简历文本 / PDF"] --> P1["extract_text + clean_text\n(pdf_reader)"]
    P1 --> P2["parse_resume_text\n(LLM JSON + 重试)"]
    U2["岗位 JD 文本"] --> P3["parse_job_text\n(LLM JSON + 重试)"]

    P2 --> M1["skill_match\nscore = 命中数 / 必备数 * 100"]
    P3 --> M1

    M1 -->|"按缺失技能检索\n(无缺失则按必备技能)"| R1["QueryRewriter\n同义词术语扩展"]
    R1 --> R2["HashingEmbedder\n256 维 L2 归一化向量"]
    R2 --> R3["InMemory / Chroma\nTop-K 余弦检索"]

    R3 --> S1["score_answer\nLLM 给 4 维度分"]
    S1 --> S2["compute_total\n0.4/0.3/0.15/0.15 加权"]
    S2 --> RP["build_report\nMarkdown 面试报告"]
```

---

## 3. LangGraph 状态机流转图（`interview_graph.py`）

通过条件路由实现“有技能缺口才出题评分，全命中直接生成报告”，并配置 `recursion_limit=10` 防止死循环。

```mermaid
stateDiagram-v2
    [*] --> match
    match --> search : missing 非空
    match --> report : missing 为空 (跳过检索与评分)
    search --> score
    score --> report
    report --> [*]

    note right of match
        调用 skill_match 计算 score / matched / missing
        记录 history += ["match"]
    end note

    note right of search
        用 missing 技能检索 Top-3 题目
        记录 history += ["search"]
    end note

    note right of score
        若注入 score_fn 则异步评分
        否则返回空列表
    end note
```

---

## 4. ReAct Agent 多步工具调用时序图（`agent.py` + `tools.py`）

展示 `run_agent` 在最多 `max_steps`（默认 4）轮内如何完成“模型提议工具 → 代码执行 → 结果/异常回填 → 下一轮推理”。

```mermaid
sequenceDiagram
    autonumber
    actor User as 调用方
    participant Router as agent.py (/agent/ask)
    participant Loop as run_agent (最多 4 步)
    participant LLM as llm_client.chat_completion
    participant Tools as tools.execute_tool
    participant Sub as RAG / skill_match / score_answer

    User->>Router: POST /agent/ask (question)
    Router->>Loop: run_agent(http, messages, TOOL_SCHEMAS)

    loop step = 1 .. max_steps
        Loop->>LLM: 发送 conversation + tools (tool_choice="auto")
        LLM-->>Loop: assistant message (content / tool_calls)

        alt 无 tool_calls
            Loop-->>Router: 返回 {answer, steps, trace}
            Router-->>User: 200 ApiResponse[AgentResult]
        else 包含 tool_calls
            Loop->>Loop: 将 assistant(tool_calls) 追加到 conversation
            loop 遍历每个 tool_call
                Loop->>Tools: execute_tool(name, arguments, rag_service, http)
                alt 执行成功
                    Tools->>Sub: 调用对应业务服务
                    Sub-->>Tools: 结构化结果 dict
                    Tools-->>Loop: 返回结果
                else 工具参数错误或未知工具
                    Tools-->>Loop: 抛出异常，捕获并包装为 {"error": "..."}
                end
                Loop->>Loop: 记录 trace 并追加 role="tool" 消息
            end
        end
    end

    Loop-->>Router: 超过 max_steps 抛出 AgentError (502 / code=50004)
    Router-->>User: 502 ApiResponse.error(50004)
```

---

## 5. 数据模型 ER 图（`app/models/`）

SQLite 在每次建连时通过事件钩子强制开启 `PRAGMA foreign_keys=ON`，保证 `ON DELETE CASCADE` 在 ORM 删除和 SQL 直接删除下均生效。

```mermaid
erDiagram
    USERS ||--o{ CONVERSATIONS : "owns (CASCADE)"
    CONVERSATIONS ||--o{ MESSAGES : "contains (CASCADE)"

    USERS {
        int id PK
        string username UK "长度<=50, 唯一索引"
        string password_hash "PBKDF2-SHA256 加盐哈希"
        datetime created_at "UTC 时区"
    }

    CONVERSATIONS {
        int id PK
        int user_id FK "ON DELETE CASCADE, 索引"
        string title "默认 新对话, 长度<=100"
        datetime created_at "UTC 时区"
    }

    MESSAGES {
        int id PK
        int conversation_id FK "ON DELETE CASCADE, 索引"
        string role "system / user / assistant"
        text content "消息正文"
        datetime created_at "UTC 时区"
    }
```

---

## 6. 关键工程与架构决策

1. **确定性逻辑下沉到代码层**：岗位匹配分（`similarity.py`）和面试总分（`scoring.py`）全部由确定性代码计算，大模型只负责非结构化抽取、维度打分与文本生成，确保结果可复现、可审计。
2. **结构化输出自修正闭环**：`resume_parser`、`job_parser`、`scoring` 均内置代码块剥离（`strip_code_fences`）+ Pydantic 严格校验 + 错误反馈重试机制，失败统一收敛为 `4221x` 业务异常。
3. **安全防枚举设计**：登录时“用户不存在”与“密码错误”文案完全一致；会话访问越权与资源不存在均返回 `404`（`code: 40402`），避免泄露他人资源 ID。
4. **可插拔外部依赖与离线可测性**：LLM HTTP 客户端通过 FastAPI `Depends(get_llm_http)` 注入，RAG 检索器遵循 `Retriever` Protocol，全部 157 个测试均可基于 `MockTransport` 与临时 SQLite 零成本离线执行。
