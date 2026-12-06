"""将内置面试题库导入 Chroma 持久化向量库。

用法：.\.venv\Scripts\python.exe scripts\import_questions.py
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.services.embedding import HashingEmbedder  # noqa: E402
from app.services.knowledge_base import QUESTIONS, build_documents  # noqa: E402
from app.services.vector_store import ChromaRetriever  # noqa: E402


def main() -> None:
    settings = get_settings()
    retriever = ChromaRetriever(path=settings.chroma_path)
    retriever.add_many(build_documents(HashingEmbedder(dim=256)))
    print(f"导入完成：{len(QUESTIONS)} 条，当前共 {retriever.count()} 条")


if __name__ == "__main__":
    main()
