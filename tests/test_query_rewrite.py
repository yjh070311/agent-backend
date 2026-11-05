"""Query rewrite 测试：纯规则，不联网。"""

from app.services.query_rewrite import QueryRewriter
from app.core.config import Settings
from app.services.rag import build_rag_service


def test_chunk_paraphrase_gets_canonical_terms():
    rewritten = QueryRewriter().rewrite("怎么把长文本切成小块")
    assert "chunk 切分" in rewritten


def test_login_paraphrase_gets_jwt_terms():
    rewritten = QueryRewriter().rewrite("登录凭证为什么不用存在服务端")
    assert "JWT 无状态" in rewritten


def test_unrelated_query_is_unchanged():
    query = "Docker Compose 启动服务"
    assert QueryRewriter().rewrite(query) == query


def test_rewrite_is_idempotent():
    rewriter = QueryRewriter()
    once = rewriter.rewrite("怎么把长文本切成小块")
    twice = rewriter.rewrite(once)
    assert twice == once
    assert twice.count("chunk 切分") == 1


def test_build_rag_service_memory_mode_is_usable():
    """回归测试：工厂的 memory 分支必须真的能搜。

    之前这里写成了 build_rag_service 里直接用未赋值的 retriever，
    只测 rewrite 抓不到——必须测工厂本身。
    """
    service = build_rag_service(Settings(vector_backend="memory", query_rewrite=True))
    hits = service.search("RAG 检索", top_k=2)
    assert hits
    assert hits[0]["id"] == "q01"
