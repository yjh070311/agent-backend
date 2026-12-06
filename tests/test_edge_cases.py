"""各服务模块边界条件与异常分支补充测试。"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from unittest.mock import MagicMock

import httpx2
import pytest

from app.core.config import get_settings
from app.schemas.interview import InterviewScoreRequest, ScoreDimension
from app.schemas.report import ReportRequest, ScoredAnswer
from app.services import pdf_reader
from app.services.agent import run_agent
from app.services.embedding import HashingEmbedder
from app.services.job_parser import JobParseError, parse_job_text
from app.services.llm_client import (
    LLMServiceError,
    LLMTimeoutError,
    chat_completion,
    chat_once,
    chat_stream,
)
from app.services.pipeline import run_pipeline
from app.services.query_rewrite import QueryRewriter
from app.services.rag import RagService
from app.services.report import build_report
from app.services.resume_parser import ResumeParseError, parse_resume_text, strip_code_fences
from app.services.retrieval import Document, InMemoryRetriever, cosine
from app.services.scoring import ScoreError, build_scoring_messages, compute_total, score_answer
from app.services.similarity import skill_match
from app.services.tools import TOOL_SCHEMAS, execute_tool
from app.utils.errors import BusinessException
from tests.mock_data import (
    MOCK_JOB_REQUIREMENT,
    MOCK_RESUME_PROFILE,
    MOCK_SCORE_FEEDBACK,
    MOCK_SCORE_REQUEST,
    make_chat_response,
    make_json_chat_response,
    make_mock_client,
    make_sse_body,
    make_tool_call_response,
)


@pytest.fixture(autouse=True)
def fake_settings(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://fake.local")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# 1. embedding.py 边界条件
# ---------------------------------------------------------------------------


def test_hashing_embedder_edge_cases():
    with pytest.raises(ValueError):
        HashingEmbedder(dim=0)
    with pytest.raises(ValueError):
        HashingEmbedder(dim=-8)

    embedder = HashingEmbedder(dim=32)
    assert embedder.embed([]) == []
    # 空字符串和纯标点返回零向量
    assert embedder.embed_one("") == [0.0] * 32
    assert embedder.embed_one("!!! ??? ...") == [0.0] * 32
    # 单汉字不丢失 token
    single_cn = embedder.embed_one("中")
    assert any(v != 0.0 for v in single_cn)


# ---------------------------------------------------------------------------
# 2. retrieval.py 边界条件
# ---------------------------------------------------------------------------


def test_retrieval_dimension_and_length_edges():
    with pytest.raises(ValueError):
        cosine([1.0, 0.0], [1.0])

    r = InMemoryRetriever()
    assert len(r) == 0
    r.add(Document("d1", "hello", [1.0, 0.0]))
    assert len(r) == 1

    with pytest.raises(ValueError):
        r.add(Document("d2", "bad dim", [1.0, 0.0, 0.0]))

    # min_score 过高返回空
    assert r.search([1.0, 0.0], top_k=5, min_score=1.5) == []
    # top_k 大于文档总数时返回全部命中
    assert len(r.search([1.0, 0.0], top_k=100)) == 1


# ---------------------------------------------------------------------------
# 3. pdf_reader.py 边界条件
# ---------------------------------------------------------------------------


def test_pdf_reader_extract_text_truncation_empty_and_exception(monkeypatch, tmp_path):
    assert pdf_reader.clean_text("") == ""
    assert pdf_reader.clean_text("   \n\t\n  ") == ""

    fake_pdf = tmp_path / "sample.pdf"
    fake_pdf.write_bytes(b"%PDF-1.4")

    # 正常多页 + 截断
    page1 = MagicMock()
    page1.extract_text.return_value = "页眉\n第一页内容"
    page2 = MagicMock()
    page2.extract_text.return_value = "页眉\n第二页内容"
    ctx = MagicMock()
    ctx.__enter__.return_value = MagicMock(pages=[page1, page2])
    monkeypatch.setattr(pdf_reader.pdfplumber, "open", lambda _p: ctx)

    extracted = pdf_reader.extract_text(fake_pdf, max_chars=8)
    assert len(extracted) == 8

    # 空页面（扫描件）-> PdfReadError(42211)
    empty_page = MagicMock()
    empty_page.extract_text.return_value = "   "
    empty_ctx = MagicMock()
    empty_ctx.__enter__.return_value = MagicMock(pages=[empty_page])
    monkeypatch.setattr(pdf_reader.pdfplumber, "open", lambda _p: empty_ctx)

    with pytest.raises(pdf_reader.PdfReadError) as exc_empty:
        pdf_reader.extract_text(fake_pdf)
    assert exc_empty.value.code == 42211

    # 文件损坏异常 -> PdfReadError(42211)
    def broken_open(_p):
        raise RuntimeError("corrupt pdf")

    monkeypatch.setattr(pdf_reader.pdfplumber, "open", broken_open)
    with pytest.raises(pdf_reader.PdfReadError) as exc_broken:
        pdf_reader.extract_text(fake_pdf)
    assert exc_broken.value.code == 42211


# ---------------------------------------------------------------------------
# 4. llm_client.py 边界条件（无 API KEY / 500 / RequestError / chat_completion / chat_stream）
# ---------------------------------------------------------------------------


def test_llm_client_missing_api_key_raises_50002(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    get_settings.cache_clear()

    async def run_all():
        async with make_mock_client(lambda req: make_chat_response("hi")) as http:
            with pytest.raises(BusinessException) as e1:
                await chat_once(http, [{"role": "user", "content": "hi"}])
            assert e1.value.code == 50002

            with pytest.raises(BusinessException) as e2:
                await chat_completion(http, [{"role": "user", "content": "hi"}])
            assert e2.value.code == 50002

            with pytest.raises(BusinessException) as e3:
                async for _ in chat_stream(http, [{"role": "user", "content": "hi"}]):
                    pass
            assert e3.value.code == 50002

    asyncio.run(run_all())


def test_chat_once_500_network_error_and_usage_fallback():
    async def run_cases():
        # 500 -> LLMServiceError(50201)
        async with make_mock_client(lambda req: httpx2.Response(500, text="boom")) as http:
            with pytest.raises(LLMServiceError) as exc_500:
                await chat_once(http, [{"role": "user", "content": "hi"}])
            assert exc_500.value.code == 50201

        # RequestError -> LLMServiceError
        def net_err(req: httpx2.Request):
            raise httpx2.ConnectError("dns failed", request=req)

        async with make_mock_client(net_err) as http:
            with pytest.raises(LLMServiceError):
                await chat_once(http, [{"role": "user", "content": "hi"}])

        # 缺失 usage 和 model 时优雅兜底
        async with make_mock_client(
            lambda req: httpx2.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
        ) as http:
            res = await chat_once(http, [{"role": "user", "content": "hi"}])
            assert res["model"] == "test-model"
            assert res["usage"] == {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    asyncio.run(run_cases())


def test_chat_completion_tools_and_error_branches():
    captured = {}

    def ok_handler(req: httpx2.Request) -> httpx2.Response:
        captured["body"] = json.loads(req.content)
        return make_chat_response("done")

    async def run_cases():
        async with make_mock_client(ok_handler) as http:
            msg = await chat_completion(http, [{"role": "user", "content": "hi"}], tools=TOOL_SCHEMAS)
            assert msg["content"] == "done"
            assert captured["body"]["tool_choice"] == "auto"

        # message 不是 dict -> LLMServiceError
        async with make_mock_client(
            lambda req: httpx2.Response(200, json={"choices": [{"message": "not-a-dict"}]})
        ) as http:
            with pytest.raises(LLMServiceError):
                await chat_completion(http, [{"role": "user", "content": "hi"}])

        # 429 & timeout
        async with make_mock_client(lambda req: httpx2.Response(429, text="slow")) as http:
            with pytest.raises(BusinessException) as exc_429:
                await chat_completion(http, [{"role": "user", "content": "hi"}])
            assert exc_429.value.code == 42901

        def raise_timeout(req: httpx2.Request):
            raise httpx2.ReadTimeout("timeout", request=req)

        async with make_mock_client(raise_timeout) as http:
            with pytest.raises(LLMTimeoutError):
                await chat_completion(http, [{"role": "user", "content": "hi"}])

    asyncio.run(run_cases())


def test_chat_stream_429_500_empty_choices_and_timeout():
    async def run_cases():
        async with make_mock_client(lambda req: httpx2.Response(429, text="limit")) as http:
            with pytest.raises(BusinessException) as e429:
                async for _ in chat_stream(http, [{"role": "user", "content": "hi"}]):
                    pass
            assert e429.value.code == 42901

        async with make_mock_client(lambda req: httpx2.Response(503, text="down")) as http:
            with pytest.raises(LLMServiceError):
                async for _ in chat_stream(http, [{"role": "user", "content": "hi"}]):
                    pass

        # 空 choices 与无 content 的 delta 应安全跳过
        body = (
            b'data: {"choices": []}\n\n'
            b'data: {"choices": [{"delta": {"role": "assistant"}}]}\n\n'
            + make_sse_body("OK")
        )
        async with make_mock_client(lambda req: httpx2.Response(200, content=body)) as http:
            chunks = [c async for c in chat_stream(http, [{"role": "user", "content": "hi"}])]
            assert chunks == ["OK"]

        def raise_timeout(req: httpx2.Request):
            raise httpx2.ReadTimeout("timeout", request=req)

        async with make_mock_client(raise_timeout) as http:
            with pytest.raises(LLMTimeoutError):
                async for _ in chat_stream(http, [{"role": "user", "content": "hi"}]):
                    pass

    asyncio.run(run_cases())


# ---------------------------------------------------------------------------
# 5. resume_parser / job_parser / scoring 边界条件
# ---------------------------------------------------------------------------


def test_strip_code_fences_variants():
    assert strip_code_fences('```JSON\n{"a": 1}\n```') == '{"a": 1}'
    assert strip_code_fences('```\n{"a": 1}\n```') == '{"a": 1}'
    assert strip_code_fences("  plain  ") == "plain"


def test_resume_parser_truncates_long_text_and_retries_validation_error():
    sent_lengths: list[int] = []
    calls = {"n": 0}

    def handler(req: httpx2.Request) -> httpx2.Response:
        calls["n"] += 1
        msgs = json.loads(req.content)["messages"]
        if calls["n"] == 1:
            sent_lengths.append(len(msgs[1]["content"]))
            # years_experience=-5 触发 Pydantic ValidationError
            return make_json_chat_response({"name": "张三", "years_experience": -5})
        return make_json_chat_response(MOCK_RESUME_PROFILE)

    async def go():
        async with make_mock_client(handler) as http:
            return await parse_resume_text(http, "A" * 15000)

    profile = asyncio.run(go())
    assert sent_lengths == [12000]
    assert calls["n"] == 2
    assert profile.name == "张三"


def test_job_parser_empty_text_and_code_fenced_response():
    async def go():
        async with make_mock_client(
            lambda req: make_json_chat_response(MOCK_JOB_REQUIREMENT, fenced=True)
        ) as http:
            with pytest.raises(JobParseError) as exc_empty:
                await parse_job_text(http, "   \n  ")
            assert exc_empty.value.code == 42212

            job = await parse_job_text(http, "招聘 Python 实习生，熟悉 FastAPI 和 RAG")
            assert job.title == MOCK_JOB_REQUIREMENT["title"]

    asyncio.run(go())


def test_scoring_boundaries_and_validation_retry():
    assert compute_total(ScoreDimension(accuracy=0, completeness=0, depth=0, expression=0)) == 0
    assert compute_total(ScoreDimension(accuracy=100, completeness=100, depth=100, expression=100)) == 100

    req_model = InterviewScoreRequest(**MOCK_SCORE_REQUEST)
    msgs = build_scoring_messages(req_model)
    assert len(msgs) == 2
    assert "先检索" in msgs[1]["content"]

    # 维度分超出 100 触发校验失败，连续两次抛 ScoreError(42213)
    bad_feedback = {
        "dimensions": {"accuracy": 120, "completeness": 80, "depth": 70, "expression": 60}
    }

    async def go():
        async with make_mock_client(lambda req: make_json_chat_response(bad_feedback)) as http:
            await score_answer(http, req_model)

    with pytest.raises(ScoreError) as exc_info:
        asyncio.run(go())
    assert exc_info.value.code == 42213


# ---------------------------------------------------------------------------
# 6. report.py / similarity.py / query_rewrite.py 边界条件
# ---------------------------------------------------------------------------


def test_report_branches_no_missing_high_avg_and_empty_strengths():
    # 高分且无缺失技能 + 空 strengths/weaknesses
    req = ReportRequest(
        candidate_name="李四",
        job_title="后端开发",
        match_score=100,
        missing_skills=[],
        answers=[ScoredAnswer(question="Q1", score=92, strengths=[], weaknesses=[])],
    )
    res = build_report(req)
    assert res.best_question == "Q1"
    assert res.worst_question == "Q1"
    assert "暂无明显缺口" in res.markdown
    assert "优点：暂无" in res.markdown
    assert "不足：暂无" in res.markdown
    assert "2 分钟内" in res.markdown

    # 低分（<60）且有缺失技能
    low_req = ReportRequest(
        candidate_name="王五",
        job_title="AI 实习",
        match_score=33,
        missing_skills=["RAG"],
        answers=[ScoredAnswer(question="Q2", score=45)],
    )
    low_res = build_report(low_req)
    assert "优先补齐：RAG" in low_res.markdown
    assert "重练「Q2」" in low_res.markdown


def test_similarity_whitespace_and_duplicates():
    with pytest.raises(BusinessException) as exc_info:
        skill_match(["Python"], [" ", ""])
    assert exc_info.value.code == 40005

    res = skill_match(["python", "PYTHON", " "], ["Python", "RAG"])
    assert res["score"] == 50


def test_query_rewrite_multiple_rules_in_one_query():
    rewritten = QueryRewriter().rewrite("长文本怎么切段，另外登录凭证和结构化数据怎么处理？")
    assert "chunk 切分" in rewritten
    assert "JWT 无状态" in rewritten
    assert "结构化 JSON 输出" in rewritten


# ---------------------------------------------------------------------------
# 7. agent.py / tools.py / pipeline.py 边界条件
# ---------------------------------------------------------------------------


def test_agent_direct_answer_and_malformed_tool_arguments():
    embedder = HashingEmbedder(dim=128)
    from app.services.knowledge_base import build_retriever

    rag = RagService(build_retriever(embedder), embedder)

    # 第一步直接回答（不调用工具）
    async def run_direct():
        async with make_mock_client(lambda req: make_chat_response("直接回答")) as http:
            return await run_agent(
                http,
                [{"role": "user", "content": "你好"}],
                TOOL_SCHEMAS,
                rag_service=rag,
            )

    direct = asyncio.run(run_direct())
    assert direct["steps"] == 1
    assert direct["trace"] == []
    assert direct["answer"] == "直接回答"

    # 工具参数是坏 JSON 字符串 -> 回填空参数触发工具 ValueError -> 写回 error 给模型
    calls = {"n": 0}

    def bad_args_handler(req: httpx2.Request) -> httpx2.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return make_tool_call_response([{"name": "search_questions", "arguments": "{broken"}])
        return make_chat_response("参数有误，已兜底回答")

    async def run_bad_args():
        async with make_mock_client(bad_args_handler) as http:
            return await run_agent(
                http,
                [{"role": "user", "content": "搜题"}],
                TOOL_SCHEMAS,
                rag_service=rag,
            )

    res = asyncio.run(run_bad_args())
    assert res["trace"][0]["arguments"] == {}
    assert "error" in res["trace"][0]["result"]
    assert res["answer"] == "参数有误，已兜底回答"


def test_execute_tool_validation_errors():
    embedder = HashingEmbedder(dim=64)
    from app.services.knowledge_base import build_retriever

    rag = RagService(build_retriever(embedder), embedder)

    with pytest.raises(ValueError, match="query 不能为空"):
        asyncio.run(execute_tool("search_questions", {"query": "   "}, rag))

    with pytest.raises(ValueError, match="未知工具"):
        asyncio.run(execute_tool("not_exist", {}, rag))


def test_pipeline_zero_questions_and_unknown_question_fallback():
    class CustomRag:
        def search(self, query: str, top_k: int = 3, min_score: float = 0.0):
            return [{"id": "custom_99", "text": "自定义题干", "score": 0.88}]

    def handler(req: httpx2.Request) -> httpx2.Response:
        system = json.loads(req.content)["messages"][0]["content"]
        if "简历解析器" in system:
            return make_json_chat_response({"name": "", "skills": ["Python"]})
        if "JD 解析器" in system:
            return make_json_chat_response({"title": "", "required_skills": ["Python", "RAG"]})
        # 验证未作答时自动填充「（未作答）」
        user_msg = json.loads(req.content)["messages"][1]["content"]
        assert "（未作答）" in user_msg
        return make_json_chat_response(MOCK_SCORE_FEEDBACK)

    async def go():
        async with make_mock_client(handler) as http:
            r1 = await run_pipeline(
                resume_text="简历文本足够长用于测试",
                job_text="岗位描述足够长用于测试",
                answers={},
                http=http,
                rag_service=CustomRag(),
                max_questions=1,
            )
            r0 = await run_pipeline(
                resume_text="简历文本足够长用于测试",
                job_text="岗位描述足够长用于测试",
                answers={},
                http=http,
                rag_service=CustomRag(),
                max_questions=0,
            )
            return r1, r0

    r1, r0 = asyncio.run(go())
    assert len(r1["scored"]) == 1
    assert "面试报告：候选人" in r1["report"].markdown
    assert r0["scored"] == []
    assert r0["report"].answered == 0


def test_chroma_retriever_empty_add_and_min_score_filter(tmp_path):
    pytest.importorskip("chromadb")
    from app.services.vector_store import ChromaRetriever

    store = ChromaRetriever(path=str(tmp_path / "chroma_edge"))
    store.add_many([])
    assert store.count() == 0

    emb = HashingEmbedder(dim=64)
    doc = Document("id1", "FastAPI 依赖注入", emb.embed_one("FastAPI 依赖注入"), {"skill": "FastAPI"})
    store.add_many([doc])
    # 重复 upsert 同一 id 不会增加条数
    store.add_many([doc])
    assert store.count() == 1

    # min_score=1.1 过滤全部结果
    assert store.search(emb.embed_one("FastAPI"), top_k=3, min_score=1.1) == []


def test_build_rag_service_chroma_backend_returns_chroma_retriever(tmp_path):
    """回归测试：VECTOR_BACKEND=chroma 必须真正返回使用 ChromaRetriever 的 RagService。"""
    pytest.importorskip("chromadb")
    from app.core.config import Settings
    from app.services.rag import build_rag_service
    from app.services.vector_store import ChromaRetriever

    service = build_rag_service(
        Settings(
            vector_backend="chroma",
            chroma_path=str(tmp_path / "rag_chroma"),
            query_rewrite=True,
        )
    )
    assert isinstance(service._retriever, ChromaRetriever)
    assert service._retriever.count() == 8
    hits = service.search("RAG 检索", top_k=2)
    assert hits
    assert hits[0]["id"] == "q01"
