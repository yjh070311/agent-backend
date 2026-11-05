"""最小题库：W2 先用 8 道题验证检索，W3 再扩成可导入的题库表。"""

from app.services.embedding import Embedder
from app.services.retrieval import Document, InMemoryRetriever

QUESTIONS: list[dict[str, str]] = [
    {"id": "q01", "text": "什么是 RAG？检索增强生成如何工作？", "skill": "RAG"},
    {"id": "q02", "text": "chunk 切分太大或太小分别会有什么问题？", "skill": "RAG"},
    {"id": "q03", "text": "向量检索的 top-k 应该怎么选？", "skill": "RAG"},
    {"id": "q04", "text": "FastAPI 的依赖注入解决了什么问题？", "skill": "FastAPI"},
    {"id": "q05", "text": "JWT 为什么是无状态的？它有什么缺点？", "skill": "认证"},
    {"id": "q06", "text": "SQLAlchemy 的 Session 什么时候关闭？", "skill": "数据库"},
    {"id": "q07", "text": "怎么保证模型输出可以被程序解析？", "skill": "LLM"},
    {"id": "q08", "text": "Docker Compose 怎么一键启动多个服务？", "skill": "工程化"},
]

# 题库的参考答案与评分点：评分环节要用
QUESTION_DETAILS: dict[str, dict] = {
    "q01": {
        "reference_answer": "RAG 先检索相关知识，再把检索结果与问题一起交给模型生成答案。",
        "key_points": ["先检索", "再生成", "解决知识时效与私有数据问题"],
    },
    "q02": {
        "reference_answer": "chunk 太大导致检索不精准，太小导致上下文断裂；通常需要重叠。",
        "key_points": ["太大精度下降", "太小上下文断裂", "需要重叠"],
    },
    "q03": {
        "reference_answer": "top-k 控制候选数量：太小漏召回，太大引入噪声，应结合阈值与评估集调。",
        "key_points": ["召回与噪声权衡", "配合阈值", "用评估集调参"],
    },
    "q04": {
        "reference_answer": "依赖注入把依赖声明在函数签名里，由框架注入，便于替换实现和测试。",
        "key_points": ["声明式依赖", "可替换实现", "便于测试"],
    },
    "q05": {
        "reference_answer": "JWT 把用户信息签名后交给客户端，服务端不保存会话，因此是无状态的。",
        "key_points": ["签名不是加密", "无状态", "难以主动失效"],
    },
    "q06": {
        "reference_answer": "Session 通常按请求创建、用完关闭；提交后仍应及时关闭以释放连接。",
        "key_points": ["请求级生命周期", "及时关闭", "事务边界"],
    },
    "q07": {
        "reference_answer": "用 JSON Schema 约束输出，Pydantic 校验结构与类型，失败时反馈错误并重试。",
        "key_points": ["约束输出格式", "校验类型", "失败重试"],
    },
    "q08": {
        "reference_answer": "Docker Compose 用声明式文件描述多服务及依赖，一条命令启动并组网。",
        "key_points": ["声明式服务", "网络互通", "一键启动"],
    },
}


def build_retriever(embedder: Embedder) -> InMemoryRetriever:
    """把题库灌进内存检索器。"""
    retriever = InMemoryRetriever()
    vectors = embedder.embed([item["text"] for item in QUESTIONS])
    for item, vector in zip(QUESTIONS, vectors):
        retriever.add(
            Document(
                id=item["id"],
                text=item["text"],
                vector=vector,
                metadata={"skill": item["skill"]},
            )
        )
    return retriever

def build_documents(embedder: Embedder) -> list[Document]:
    """把题库变成带向量的 Document 列表（内存和 Chroma 共用）。"""
    vectors = embedder.embed([item["text"] for item in QUESTIONS])
    return [
        Document(
            id=item["id"],
            text=item["text"],
            vector=vector,
            metadata={"skill": item["skill"]},
        )
        for item, vector in zip(QUESTIONS, vectors)
    ]


def build_retriever(embedder: Embedder) -> InMemoryRetriever:
    """把题库灌进内存检索器。"""
    retriever = InMemoryRetriever()
    for doc in build_documents(embedder):
        retriever.add(doc)
    return retriever
