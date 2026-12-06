# API 接口文档

本文档基于 `app/routers/` 与 `app/schemas/` 自动梳理，覆盖 `agent-backend`（v0.5.0）全部 HTTP 与 SSE 接口。

- **Base URL**：`http://127.0.0.1:8000`
- **交互式文档**：`GET /docs`（Swagger UI）、`GET /openapi.json`
- **链路追踪**：所有 HTTP 响应均自动附加响应头 `X-Request-ID`（8 位随机十六进制串）。

---

## 1. 统一响应与鉴权规范

### 1.1 统一响应外壳（`ApiResponse[T]`）

除 `/`, `/health`, `/chat`, `/llm/stream`（SSE）与 `204 No Content` 删除接口外，其余业务接口均返回统一 JSON 外壳：

```json
{
  "code": 0,
  "message": "success",
  "data": {}
}
```

分页接口 `data` 遵循 `PaginatedData[T]` 结构：

```json
{
  "items": [],
  "total": 12,
  "limit": 20,
  "offset": 0
}
```

### 1.2 认证方式

需鉴权的接口必须在请求头携带 JWT：

```http
Authorization: Bearer <access_token>
```

令牌通过 `POST /auth/login` 获取，算法 `HS256`，默认有效期 `7200` 秒（120 分钟）。

### 1.3 全局业务错误码表

| 业务码 (`code`) | HTTP 状态码 | 触发场景 |
| --- | --- | --- |
| `0` | `200` / `201` | 请求成功 |
| `40003` | `400` | 密码长度不足 8 位 |
| `40004` | `400` | `PATCH /conversation/{id}` 未传入任何可更新字段 |
| `40005` | `400` | 岗位技能列表清洗后为空 |
| `40006` | `400` | 上传简历 MIME 类型非 PDF（仅支持 `application/pdf`、`application/x-pdf`） |
| `40007` | `413` | 上传 PDF 体积超过 `5MB` |
| `40008` | `400` | 上传文件头不是 `%PDF` |
| `40101` | `401` | 缺少 Token、格式错误、Token 过期/非法、用户名或密码错误、用户不存在 |
| `40400` | `404` | 路由不存在（`StarletteHTTPException`） |
| `40402` | `404` | 资源不存在或跨用户越权访问（统一 404 防资源枚举） |
| `40500` | `405` | HTTP 方法不支持 |
| `40901` | `409` | 用户名已被注册 |
| `42200` | `422` | Pydantic 请求参数校验失败 |
| `42210` | `422` | 简历结构化解析失败（重试后仍无法解析为合法 JSON/Schema） |
| `42211` | `422` | PDF 文本提取失败或扫描件无可选中文本 |
| `42212` | `422` | 岗位 JD 结构化解析失败 |
| `42213` | `422` | 面试回答评分失败（模型输出无法解析或维度越界） |
| `42901` | `429` | 上游 LLM 服务触发限流 |
| `50000` | `500` | 服务器未处理异常（请携带响应头 `X-Request-ID` 排查） |
| `50002` | `500` | 服务端未配置 `LLM_API_KEY` |
| `50003` | `502` | 上游 LLM API Key 无效（上游返回 401） |
| `50004` | `502` | Agent 循环超过最大步数仍未产出最终答案 |
| `50201` | `502` | 上游 LLM 返回 4xx/5xx、网络故障或响应结构异常 |
| `50401` | `504` | 上游 LLM 请求超时（`LLMTimeoutError`） |

---

## 2. 接口总览

| 分组 | 方法 | 路径 | 认证 | 说明 |
| --- | --- | --- | --- | --- |
| 基础 | `GET` | `/` | 否 | 服务欢迎信息 |
| 健康检查 | `GET` | `/health` | 否 | 服务存活探针 |
| 认证 | `POST` | `/auth/register` | 否 | 用户注册（返回 `201`） |
| 认证 | `POST` | `/auth/login` | 否 | 登录换取 JWT |
| 对话 | `POST` | `/chat` | 否 | 多轮消息校验与 Echo 演示接口 |
| 会话 | `GET` | `/conversation` | 是 | 当前用户会话列表（分页） |
| 会话 | `POST` | `/conversation` | 是 | 创建会话（返回 `201`） |
| 会话 | `GET` | `/conversation/{conversation_id}` | 是 | 会话详情（越权 404） |
| 会话 | `PATCH` | `/conversation/{conversation_id}` | 是 | 局部更新会话标题 |
| 会话 | `DELETE` | `/conversation/{conversation_id}` | 是 | 删除会话并级联删除消息（返回 `204`） |
| 消息 | `GET` | `/conversation/{conversation_id}/messages` | 是 | 当前用户会话内消息升序分页查询（越权 404） |
| LLM | `POST` | `/llm/ping` | 是 | 上游 LLM 连通性测试 |
| LLM | `POST` | `/llm/stream` | 是 | SSE 流式对话输出 |
| 简历 | `POST` | `/resume/parse` | 是 | 纯文本简历解析为结构化画像 |
| 简历 | `POST` | `/resume/upload` | 是 | PDF 上传、抽取文本并解析画像 |
| 岗位匹配 | `POST` | `/match/skills` | 是 | 技能集合确定性打分 |
| 岗位匹配 | `POST` | `/match/analyze` | 是 | JD 解析 + 技能匹配 + 缺失技能推题 |
| RAG | `POST` | `/rag/search` | 是 | 面试题库向量检索（含 Query Rewrite） |
| RAG | `GET` | `/rag/evaluate` | 是 | 在内置评估集上计算 `recall@k` 与 `MRR` |
| 面试 | `POST` | `/interview/score` | 是 | 单题 AI 维度评分 + 代码加权算总分 |
| 面试 | `POST` | `/interview/report` | 是 | 聚合匹配结果与逐题评分生成 Markdown 报告 |
| 面试 | `POST` | `/interview/graph` | 是 | 执行 LangGraph 条件路由状态机 |
| Agent | `POST` | `/agent/ask` | 是 | ReAct 工具调用 Agent |

---

## 3. 分模块接口详情

### 3.1 基础与健康检查

#### `GET /health`
- **认证**：否
- **响应 `200`**：
```json
{
  "status": "ok",
  "service": "agent-backend"
}
```

---

### 3.2 认证模块（`/auth`）

#### `POST /auth/register`
- **认证**：否
- **请求体（`RegisterRequest`，`extra="forbid"`）**：
  - `username`: `string`，长度 `3..50`，唯一
  - `password`: `string`，长度 `8..128`
- **响应 `201`（`ApiResponse[UserOut]`，永不返回 `password_hash`）**：
```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 1,
    "username": "alice",
    "created_at": "2026-12-06T00:00:00Z"
  }
}
```
- **错误**：重名返回 `409`（`code: 40901`），密码过短返回 `422`（`code: 42200`）。

#### `POST /auth/login`
- **认证**：否
- **请求体（`LoginRequest`，`extra="forbid"`）**：
  - `username`: `string`（`1..50`）
  - `password`: `string`（`1..128`）
- **响应 `200`（`ApiResponse[TokenResponse]`）**：
```json
{
  "code": 0,
  "message": "success",
  "data": {
    "access_token": "eyJhbGciOiJIUzI1NiIs...",
    "token_type": "bearer",
    "expires_in": 7200
  }
}
```
- **安全说明**：用户不存在与密码错误统一返回 `401`（`code: 40101`，`"用户名或密码错误"`），防止用户名枚举。

---

### 3.3 对话校验演示模块（`/chat`）

#### `POST /chat`
- **认证**：否
- **请求体（`ChatRequest`，`extra="forbid"`）**：
  - `messages`: `list[Message]`（`1..50` 条，至少包含 1 条 `role="user"`；每条 `role` 仅允许 `system | user | assistant`，`content` 长度 `1..10000` 且不可纯空白）
  - `temperature`: `float`（默认 `0.7`，范围 `0.0..2.0`）
  - `max_tokens`: `int`（默认 `2048`，范围 `1..8192`）
- **响应 `200`（`ChatResponse`）**：
```json
{
  "reply": "收到 1 条消息，最后一条是：你好",
  "model": "echo-model",
  "usage": {
    "prompt_tokens": 2,
    "completion_tokens": 17,
    "total_tokens": 19
  },
  "created_at": "2026-12-06T00:00:00Z"
}
```

---

### 3.4 会话与消息模块（`/conversation`）

#### `GET /conversation`
- **认证**：是
- **查询参数**：`limit`（默认 `20`，`1..100`）、`offset`（默认 `0`，`>=0`）
- **响应 `200`**：`ApiResponse[PaginatedData[ConversationOut]]`，按 `created_at` 降序返回当前用户的会话，`total` 为该用户总会话数。

#### `POST /conversation`
- **认证**：是
- **请求体（`ConversationCreate`）**：`{"title": "后端一面准备"}`（可选，默认 `"新对话"`，长度 `1..100`）
- **响应 `201`**：`ApiResponse[ConversationOut]`

#### `GET /conversation/{conversation_id}`
- **认证**：是
- **响应 `200`**：`ApiResponse[ConversationOut]`；不存在或属于他人统一返回 `404`（`code: 40402`）。

#### `PATCH /conversation/{conversation_id}`
- **认证**：是
- **请求体（`ConversationUpdate`）**：`{"title": "新标题"}`；若传入 `{}` 返回 `400`（`code: 40004`）。
- **响应 `200`**：`ApiResponse[ConversationOut]`

#### `DELETE /conversation/{conversation_id}`
- **认证**：是
- **响应 `204`**：无响应体；通过 SQLite `ON DELETE CASCADE` 级联删除该会话下的所有 `messages`。

#### `GET /conversation/{conversation_id}/messages`
- **认证**：是
- **查询参数**：`limit`（默认 `20`，`1..100`）、`offset`（默认 `0`，`>=0`）
- **响应 `200`**：`ApiResponse[PaginatedData[MessageOut]]`，按 `created_at` 升序返回当前用户会话的消息；会话不存在或越权返回 `404`（`code: 40402`）。

---

### 3.5 LLM 诊断与流式输出（`/llm`）

#### `POST /llm/ping`
- **认证**：是
- **请求体（`PingRequest`，`extra="forbid"`）**：`{"prompt": "你好"}`（长度 `1..2000`）
- **响应 `200`（`ApiResponse[PingResponse]`）**：
```json
{
  "code": 0,
  "message": "success",
  "data": {
    "content": "你好！",
    "model": "deepseek-chat",
    "usage": {
      "prompt_tokens": 5,
      "completion_tokens": 3,
      "total_tokens": 8
    }
  }
}
```

#### `POST /llm/stream`
- **认证**：是
- **请求体（`PingRequest`）**：`{"prompt": "用三句话介绍 RAG"}`
- **响应 `200`（`text/event-stream`）**：
```text
data: {"delta": "RAG "}

data: {"delta": "是检索增强生成。"}

data: [DONE]
```
- **流内错误协议**：若在流式阶段发生 `BusinessException`，服务端输出错误事件后仍以 `[DONE]` 收尾：
```text
data: {"error": "LLM 限流，请稍后重试", "code": 42901}

data: [DONE]
```

---

### 3.6 简历解析模块（`/resume`）

#### `POST /resume/parse`
- **认证**：是
- **请求体（`ParseTextRequest`，`extra="forbid"`）**：`{"text": "简历原文（10..20000 字符）"}`
- **响应 `200`（`ApiResponse[ResumeProfile]`）**：
```json
{
  "code": 0,
  "message": "success",
  "data": {
    "name": "张三",
    "years_experience": 1,
    "skills": ["Python", "FastAPI", "SQLAlchemy"],
    "education": [
      {
        "school": "杭州电子科技大学",
        "major": "智能科学与技术",
        "degree": "本科",
        "start": "2025",
        "end": "2029"
      }
    ],
    "projects": [
      {
        "name": "AI-Interview",
        "role": "后端",
        "tech": ["FastAPI", "RAG"],
        "highlights": ["完成全链路闭环"]
      }
    ],
    "target_roles": ["AI Agent 开发实习"],
    "summary": "有 LLM 应用开发经验的在校学生"
  }
}
```

#### `POST /resume/upload`
- **认证**：是
- **请求体**：`multipart/form-data`，字段 `file`（仅允许 `application/pdf` 或 `application/x-pdf`，最大 `5MB`，文件头必须为 `%PDF`）
- **响应 `200`（`ApiResponse[ResumeUploadResult]`）**：
```json
{
  "code": 0,
  "message": "success",
  "data": {
    "filename": "resume.pdf",
    "char_count": 640,
    "profile": { "...": "ResumeProfile" }
  }
}
```

---

### 3.7 岗位匹配模块（`/match`）

#### `POST /match/skills`
- **认证**：是
- **请求体（`SkillMatchRequest`，`extra="forbid"`）**：
```json
{
  "resume_skills": ["python", "FastAPI"],
  "job_skills": ["Python", "FastAPI", "RAG"]
}
```
- **响应 `200`（`ApiResponse[SkillMatchResult]`）**：
```json
{
  "code": 0,
  "message": "success",
  "data": {
    "score": 67,
    "matched": ["Python", "FastAPI"],
    "missing": ["RAG"]
  }
}
```

#### `POST /match/analyze`
- **认证**：是
- **请求体（`MatchAnalyzeRequest`，`extra="forbid"`）**：
  - `job_text`: `string`（`10..10000`）
  - `resume_skills`: `list[str]`（默认 `[]`）
  - `top_questions`: `int`（默认 `3`，范围 `0..5`）
- **响应 `200`（`ApiResponse[MatchAnalyzeResult]`）**：包含 `job`（`JobRequirement`）、`score`、`matched`、`missing`、`questions`（`list[QuestionHit]`）。

---

### 3.8 RAG 检索与评估模块（`/rag`）

#### `POST /rag/search`
- **认证**：是
- **请求体（`RagSearchRequest`，`extra="forbid"`）**：
  - `query`: `string`（`1..2000`）
  - `top_k`: `int`（默认 `3`，`1..10`）
  - `min_score`: `float`（默认 `0.0`，`-1.0..1.0`）
- **响应 `200`（`ApiResponse[RagSearchResult]`）**：
```json
{
  "code": 0,
  "message": "success",
  "data": {
    "query": "什么是 RAG",
    "hits": [
      {
        "id": "q01",
        "text": "什么是 RAG？检索增强生成如何工作？",
        "score": 0.6124,
        "metadata": {"skill": "RAG"}
      }
    ]
  }
}
```

#### `GET /rag/evaluate`
- **认证**：是
- **查询参数**：`top_k`（默认 `3`，`1..10`）
- **响应 `200`（`ApiResponse[EvaluationResult]`）**：返回 `top_k`、`recall_at_k`、`mrr` 及 8 条标准评测用例的逐条命中详情 `cases`。

---

### 3.9 面试评分、报告与状态机（`/interview`）

#### `POST /interview/score`
- **认证**：是
- **请求体（`InterviewScoreRequest`，`extra="forbid"`）**：
  - `question`: `string`（`1..2000`）
  - `reference_answer`: `string`（`1..8000`）
  - `key_points`: `list[str]`（`1..10` 条）
  - `user_answer`: `string`（`1..8000`）
- **响应 `200`（`ApiResponse[InterviewScoreResult]`）**：
  - 总分权重公式：`round(0.40 * accuracy + 0.30 * completeness + 0.15 * depth + 0.15 * expression)`
```json
{
  "code": 0,
  "message": "success",
  "data": {
    "total": 80,
    "dimensions": {
      "accuracy": 90,
      "completeness": 80,
      "depth": 70,
      "expression": 60
    },
    "strengths": ["准确说明了先检索后生成"],
    "weaknesses": ["未展开私有数据场景"],
    "suggestions": ["补充具体项目指标"]
  }
}
```

#### `POST /interview/report`
- **认证**：是
- **请求体（`ReportRequest`，`extra="forbid"`）**：
  - `candidate_name`: `string`（默认 `"候选人"`，最大 50）
  - `job_title`: `string`（默认 `"目标岗位"`，最大 100）
  - `match_score`: `int`（`0..100`）
  - `missing_skills`: `list[str]`
  - `answers`: `list[ScoredAnswer]`
- **响应 `200`（`ApiResponse[ReportResult]`）**：返回 `average_score`、`answered`、`best_question`、`worst_question`、`markdown`。

#### `POST /interview/graph`
- **认证**：是
- **请求体（`GraphRunRequest`，`extra="forbid"`）**：
  - `resume_skills`: `list[str]`
  - `job_skills`: `list[str]`（至少 1 项）
- **响应 `200`（`ApiResponse[GraphRunResult]`）**：返回 `score`、`matched`、`missing`、`history`（节点轨迹）与 `report`。

---

### 3.10 Agent 工具调用模块（`/agent`）

#### `POST /agent/ask`
- **认证**：是
- **请求体（`AgentAskRequest`，`extra="forbid"`）**：`{"question": "我只会 Python，离 AI Agent 岗位还差什么？推荐两道题"}`
- **响应 `200`（`ApiResponse[AgentResult]`）**：
```json
{
  "code": 0,
  "message": "success",
  "data": {
    "answer": "你目前缺少 RAG 技能，建议优先复习以下两道高频题...",
    "steps": 3,
    "trace": [
      {
        "step": 1,
        "tool": "match_skills",
        "arguments": {"resume_skills": ["Python"], "job_skills": ["Python", "RAG"]},
        "result": {"score": 50, "matched": ["Python"], "missing": ["RAG"]}
      },
      {
        "step": 2,
        "tool": "search_questions",
        "arguments": {"query": "RAG", "top_k": 2},
        "result": {"count": 2, "hits": ["..."]}
      }
    ]
  }
}
```
