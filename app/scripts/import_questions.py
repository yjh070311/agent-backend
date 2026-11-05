from app.core.config import get_settings
from app.services.embedding import HashingEmbedder
from app.services.knowledge_base import QUESTIONS, build_documents
from app.services.vector_store import ChromaRetriever


def main() -> None:
    settings = get_settings()
    retriever = ChromaRetriever(path=settings.chroma_path)
    retriever.add_many(build_documents(HashingEmbedder(dim=256)))
    print(f"导入完成：{len(QUESTIONS)} 条，当前共 {retriever.count()} 条")


if __name__ == "__main__":
    main()