"""RAG 服务单例：进程内只创建一次。"""

from functools import lru_cache

from app.core.config import get_settings
from app.services.rag import RagService, build_rag_service


@lru_cache
def get_rag_service() -> RagService:
    return build_rag_service(get_settings())
