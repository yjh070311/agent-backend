"""全路由 HTTP 接口集成与边界测试：messages / conversations / llm / resumes / match / rag / interview / agent。"""

from __future__ import annotations

import json
from pathlib import Path

import httpx2
import pytest

from app.core.config import get_settings
from app.database import get_db
from app.main import app
from app.models import Message
from app.routers import resumes as resumes_router_module
from app.services.llm_client import get_llm_http
from app.services.pdf_reader import PdfReadError
from tests.mock_data import (
    INVALID_PDF_BYTES,
    MOCK_JD_TEXT,
    MOCK_JOB_REQUIREMENT,
    MOCK_REPORT_PAYLOAD,
    MOCK_RESUME_PROFILE,
    MOCK_RESUME_TEXT,
    MOCK_SCORE_FEEDBACK,
    MOCK_SCORE_REQUEST,
    VALID_PDF_HEADER_BYTES,
    make_chat_response,
    make_json_chat_response,
    make_mock_client,
    make_sse_body,
    make_tool_call_response,
)


@pytest.fixture(autouse=True)
def fake_llm_settings(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://fake.local")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _override_llm(handler):
    mock_http = make_mock_client(handler)
    app.dependency_overrides[get_llm_http] = lambda: mock_http
    return mock_http


# ---------------------------------------------------------------------------
# 1. Conversations 补充边界 & Messages 分页路由
# ---------------------------------------------------------------------------


def test_conversation_default_title_and_empty_patch_error(client, auth_headers):
    created = client.post("/conversation", json={}, headers=auth_headers)
    assert created.status_code == 201
    conv_id = created.json()["data"]["id"]
    assert created.json()["data"]["title"] == "新对话"

    empty_patch = client.patch(f"/conversation/{conv_id}", json={}, headers=auth_headers)
    assert empty_patch.status_code == 400
    assert empty_patch.json()["code"] == 40004


def test_conversation_cross_user_patch_and_delete_return_404(
    client, auth_headers, second_user_headers
):
    conv_id = client.post(
        "/conversation", json={"title": "私有会话"}, headers=auth_headers
    ).json()["data"]["id"]

    patch_resp = client.patch(
        f"/conversation/{conv_id}",
        json={"title": "篡改"},
        headers=second_user_headers,
    )
    assert patch_resp.status_code == 404
    assert patch_resp.json()["code"] == 40402

    del_resp = client.delete(f"/conversation/{conv_id}", headers=second_user_headers)
    assert del_resp.status_code == 404
    assert del_resp.json()["code"] == 40402


def test_messages_list_pagination_and_validation(client, auth_headers, second_user_headers):
    conv_id = client.post(
        "/conversation", json={"title": "消息测试"}, headers=auth_headers
    ).json()["data"]["id"]

    # 未登录 -> 401
    assert client.get(f"/conversation/{conv_id}/messages").status_code == 401

    # 跨用户越权访问他人会话消息 -> 404 (40402)
    cross_resp = client.get(f"/conversation/{conv_id}/messages", headers=second_user_headers)
    assert cross_resp.status_code == 404
    assert cross_resp.json()["code"] == 40402

    # 直接写入 3 条消息到测试数据库
    db_gen = app.dependency_overrides[get_db]()
    db = next(db_gen)
    try:
        db.add_all(
            [
                Message(conversation_id=conv_id, role="user", content="第一条"),
                Message(conversation_id=conv_id, role="assistant", content="第二条"),
                Message(conversation_id=conv_id, role="user", content="第三条"),
            ]
        )
        db.commit()
    finally:
        db_gen.close()

    resp = client.get(f"/conversation/{conv_id}/messages?limit=2&offset=1", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["total"] == 3
    assert data["limit"] == 2
    assert data["offset"] == 1
    assert [item["content"] for item in data["items"]] == ["第二条", "第三条"]

    # 不存在的会话返回 404
    missing_resp = client.get("/conversation/99999/messages", headers=auth_headers)
    assert missing_resp.status_code == 404
    assert missing_resp.json()["code"] == 40402

    # 分页参数越界返回 422
    assert (
        client.get(f"/conversation/{conv_id}/messages?limit=0", headers=auth_headers).status_code
        == 422
    )
    assert (
        client.get(f"/conversation/{conv_id}/messages?limit=101", headers=auth_headers).status_code
        == 422
    )
    assert (
        client.get(f"/conversation/{conv_id}/messages?offset=-1", headers=auth_headers).status_code
        == 422
    )


# ---------------------------------------------------------------------------
# 2. LLM 路由：/llm/ping & /llm/stream
# ---------------------------------------------------------------------------


def test_llm_ping_success_and_error_mapping(client, auth_headers):
    # 未登录 -> 401
    assert client.post("/llm/ping", json={"prompt": "hi"}).status_code == 401

    # 正常响应
    _override_llm(lambda req: make_chat_response("pong", prompt_tokens=2, completion_tokens=4))
    resp = client.post("/llm/ping", json={"prompt": "ping"}, headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 0
    assert body["data"]["content"] == "pong"
    assert body["data"]["usage"]["total_tokens"] == 6

    # 上游 429 -> 42901
    _override_llm(lambda req: httpx2.Response(429, json={"error": "rate limit"}))
    resp_429 = client.post("/llm/ping", json={"prompt": "ping"}, headers=auth_headers)
    assert resp_429.status_code == 429
    assert resp_429.json()["code"] == 42901

    # 上游超时 -> HTTP 504 / code 50401
    def timeout_handler(req: httpx2.Request):
        raise httpx2.ReadTimeout("timeout", request=req)

    _override_llm(timeout_handler)
    resp_504 = client.post("/llm/ping", json={"prompt": "ping"}, headers=auth_headers)
    assert resp_504.status_code == 504
    assert resp_504.json()["code"] == 50401

    # 参数校验失败（空 prompt / 多余字段）
    assert client.post("/llm/ping", json={"prompt": ""}, headers=auth_headers).status_code == 422
    assert (
        client.post("/llm/ping", json={"prompt": "hi", "extra": 1}, headers=auth_headers).status_code
        == 422
    )


def test_llm_stream_success_and_sse_error_event(client, auth_headers):
    def ok_handler(req: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200,
            content=make_sse_body("你", "好"),
            headers={"content-type": "text/event-stream"},
        )

    _override_llm(ok_handler)
    resp = client.post("/llm/stream", json={"prompt": "打招呼"}, headers=auth_headers)
    assert resp.status_code == 200
    assert "text/event-stream" in resp.headers["content-type"]
    lines = [line for line in resp.text.splitlines() if line.startswith("data:")]
    assert json.loads(lines[0][5:].strip()) == {"delta": "你"}
    assert json.loads(lines[1][5:].strip()) == {"delta": "好"}
    assert lines[-1] == "data: [DONE]"

    # 流式调用上游 401 时，仍返回 200 SSE 并输出错误事件 + [DONE]
    _override_llm(lambda req: httpx2.Response(401, json={"error": "bad key"}))
    err_resp = client.post("/llm/stream", json={"prompt": "打招呼"}, headers=auth_headers)
    assert err_resp.status_code == 200
    err_lines = [line for line in err_resp.text.splitlines() if line.startswith("data:")]
    err_event = json.loads(err_lines[0][5:].strip())
    assert err_event["code"] == 50003
    assert err_lines[-1] == "data: [DONE]"


# ---------------------------------------------------------------------------
# 3. Resumes 路由：/resume/parse & /resume/upload
# ---------------------------------------------------------------------------


def test_resume_parse_endpoint(client, auth_headers):
    _override_llm(lambda req: make_json_chat_response(MOCK_RESUME_PROFILE))
    resp = client.post(
        "/resume/parse",
        json={"text": MOCK_RESUME_TEXT},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["name"] == "张三"

    # 短文本 < 10 字符返回 422
    short_resp = client.post("/resume/parse", json={"text": "太短了"}, headers=auth_headers)
    assert short_resp.status_code == 422
    assert short_resp.json()["code"] == 42200


def test_resume_upload_validation_and_success(client, auth_headers, monkeypatch, tmp_path):
    monkeypatch.setattr(resumes_router_module, "UPLOAD_DIR", tmp_path / "uploads")

    # 1) 非 PDF Content-Type -> 400 (40006)
    resp_type = client.post(
        "/resume/upload",
        files={"file": ("resume.txt", b"hello", "text/plain")},
        headers=auth_headers,
    )
    assert resp_type.status_code == 400
    assert resp_type.json()["code"] == 40006

    # 2) 文件超过 5MB -> 413 (40007)
    oversized = b"%PDF" + b"0" * (resumes_router_module.MAX_PDF_BYTES + 1)
    resp_size = client.post(
        "/resume/upload",
        files={"file": ("big.pdf", oversized, "application/pdf")},
        headers=auth_headers,
    )
    assert resp_size.status_code == 413
    assert resp_size.json()["code"] == 40007

    # 3) 文件头不是 %PDF -> 400 (40008)
    resp_magic = client.post(
        "/resume/upload",
        files={"file": ("fake.pdf", INVALID_PDF_BYTES, "application/pdf")},
        headers=auth_headers,
    )
    assert resp_magic.status_code == 400
    assert resp_magic.json()["code"] == 40008

    # 4) 扫描件 PDF 提取失败 -> 422 (42211)
    def raise_scan(_path: Path) -> str:
        raise PdfReadError("没有从 PDF 中提取到文本，可能是扫描件")

    monkeypatch.setattr(resumes_router_module, "extract_text", raise_scan)
    resp_scan = client.post(
        "/resume/upload",
        files={"file": ("scan.pdf", VALID_PDF_HEADER_BYTES, "application/pdf")},
        headers=auth_headers,
    )
    assert resp_scan.status_code == 422
    assert resp_scan.json()["code"] == 42211

    # 5) 合法 PDF + Mock LLM -> 200
    monkeypatch.setattr(resumes_router_module, "extract_text", lambda _path: MOCK_RESUME_TEXT)
    _override_llm(lambda req: make_json_chat_response(MOCK_RESUME_PROFILE))
    resp_ok = client.post(
        "/resume/upload",
        files={"file": ("cv.pdf", VALID_PDF_HEADER_BYTES, "application/pdf")},
        headers=auth_headers,
    )
    assert resp_ok.status_code == 200
    data = resp_ok.json()["data"]
    assert data["filename"] == "cv.pdf"
    assert data["char_count"] == len(MOCK_RESUME_TEXT)
    assert data["profile"]["name"] == "张三"


# ---------------------------------------------------------------------------
# 4. Match 路由：/match/skills & /match/analyze
# ---------------------------------------------------------------------------


def test_match_skills_and_analyze_endpoints(client, auth_headers):
    ok = client.post(
        "/match/skills",
        json={"resume_skills": ["python", "FastAPI"], "job_skills": ["Python", "RAG"]},
        headers=auth_headers,
    )
    assert ok.status_code == 200
    assert ok.json()["data"] == {"score": 50, "matched": ["Python"], "missing": ["RAG"]}

    # 仅空白技能 -> 400 (40005)
    blank = client.post(
        "/match/skills",
        json={"resume_skills": ["Python"], "job_skills": ["   "]},
        headers=auth_headers,
    )
    assert blank.status_code == 400
    assert blank.json()["code"] == 40005

    # /match/analyze
    _override_llm(lambda req: make_json_chat_response(MOCK_JOB_REQUIREMENT))
    analyze_resp = client.post(
        "/match/analyze",
        json={
            "job_text": MOCK_JD_TEXT,
            "resume_skills": ["Python", "FastAPI"],
            "top_questions": 2,
        },
        headers=auth_headers,
    )
    assert analyze_resp.status_code == 200
    data = analyze_resp.json()["data"]
    assert data["score"] == 67
    assert data["missing"] == ["RAG"]
    assert len(data["questions"]) == 2

    # top_questions=0 不推荐题目
    zero_q = client.post(
        "/match/analyze",
        json={"job_text": MOCK_JD_TEXT, "resume_skills": ["Python"], "top_questions": 0},
        headers=auth_headers,
    )
    assert zero_q.status_code == 200
    assert zero_q.json()["data"]["questions"] == []


# ---------------------------------------------------------------------------
# 5. RAG 路由：/rag/search & /rag/evaluate
# ---------------------------------------------------------------------------


def test_rag_search_and_evaluate_endpoints(client, auth_headers):
    search_resp = client.post(
        "/rag/search",
        json={"query": "什么是 RAG 检索增强生成", "top_k": 3, "min_score": 0.0},
        headers=auth_headers,
    )
    assert search_resp.status_code == 200
    hits = search_resp.json()["data"]["hits"]
    assert 1 <= len(hits) <= 3
    assert hits[0]["id"] == "q01"

    # top_k 越界 -> 422
    assert (
        client.post("/rag/search", json={"query": "RAG", "top_k": 11}, headers=auth_headers).status_code
        == 422
    )

    eval_resp = client.get("/rag/evaluate?top_k=3", headers=auth_headers)
    assert eval_resp.status_code == 200
    metrics = eval_resp.json()["data"]
    assert metrics["top_k"] == 3
    assert 0.0 <= metrics["recall_at_k"] <= 1.0
    assert 0.0 <= metrics["mrr"] <= 1.0
    assert len(metrics["cases"]) == 8

    assert client.get("/rag/evaluate?top_k=0", headers=auth_headers).status_code == 422


# ---------------------------------------------------------------------------
# 6. Interview 路由：/interview/score, /interview/report, /interview/graph
# ---------------------------------------------------------------------------


def test_interview_score_report_and_graph_endpoints(client, auth_headers):
    _override_llm(lambda req: make_json_chat_response(MOCK_SCORE_FEEDBACK))
    score_resp = client.post("/interview/score", json=MOCK_SCORE_REQUEST, headers=auth_headers)
    assert score_resp.status_code == 200
    assert score_resp.json()["data"]["total"] == 80

    report_resp = client.post("/interview/report", json=MOCK_REPORT_PAYLOAD, headers=auth_headers)
    assert report_resp.status_code == 200
    report_data = report_resp.json()["data"]
    assert report_data["answered"] == 2
    assert report_data["average_score"] == 68.5
    assert "# 面试报告：张三" in report_data["markdown"]

    # match_score 超出 0-100 -> 422
    bad_report = {**MOCK_REPORT_PAYLOAD, "match_score": 105}
    assert client.post("/interview/report", json=bad_report, headers=auth_headers).status_code == 422

    # /interview/graph：缺失技能走 search -> score -> report
    graph_missing = client.post(
        "/interview/graph",
        json={"resume_skills": ["Python"], "job_skills": ["Python", "RAG"]},
        headers=auth_headers,
    )
    assert graph_missing.status_code == 200
    g_data = graph_missing.json()["data"]
    assert g_data["history"] == ["match", "search", "score", "report"]
    assert g_data["missing"] == ["RAG"]

    # /interview/graph：全命中跳过检索直接出报告
    graph_full = client.post(
        "/interview/graph",
        json={"resume_skills": ["Python", "RAG"], "job_skills": ["Python", "RAG"]},
        headers=auth_headers,
    )
    assert graph_full.status_code == 200
    assert graph_full.json()["data"]["history"] == ["match", "report"]


# ---------------------------------------------------------------------------
# 7. Agent 路由（主应用已注册 /agent/ask）
# ---------------------------------------------------------------------------


def test_agent_router_ask_success_and_max_steps_error(client, auth_headers):
    # 未登录 -> 401
    assert client.post("/agent/ask", json={"question": "推荐 RAG 题"}).status_code == 401

    calls = {"n": 0}

    def ok_handler(req: httpx2.Request) -> httpx2.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return make_tool_call_response(
                [{"name": "search_questions", "arguments": {"query": "RAG", "top_k": 2}}]
            )
        return make_chat_response("推荐复习 q01 与 q02。")

    _override_llm(ok_handler)
    resp = client.post(
        "/agent/ask",
        json={"question": "给我推荐两道 RAG 题"},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["steps"] == 2
    assert data["trace"][0]["tool"] == "search_questions"
    assert "q01" in data["answer"]

    # 空 question / 多余字段 -> 422
    assert client.post("/agent/ask", json={"question": ""}, headers=auth_headers).status_code == 422
    assert (
        client.post(
            "/agent/ask",
            json={"question": "hi", "extra": 1},
            headers=auth_headers,
        ).status_code
        == 422
    )

    # 一直请求工具导致超过 max_steps -> 502 (50004)
    _override_llm(
        lambda req: make_tool_call_response(
            [{"name": "search_questions", "arguments": {"query": "RAG"}}]
        )
    )
    loop_resp = client.post("/agent/ask", json={"question": "死循环"}, headers=auth_headers)
    assert loop_resp.status_code == 502
    assert loop_resp.json()["code"] == 50004
