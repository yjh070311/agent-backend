
"""FastAPI 应用入口。

启动方式（必须在项目根目录执行）：
    .\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --reload
"""

from fastapi import FastAPI

from app.core.lifespan import lifespan
from app.core.logging_config import setup_logging
from app.core.middleware import register_middleware
from app.routers import (
    agent,
    auth,
    chat,
    conversations,
    health,
    llm,
    match,
    messages,
    rag,
    resumes,
    interview,
)
from app.utils.errors import register_exception_handler

setup_logging()

app = FastAPI(
    title="Agent Backend",
    description="AI Agent 后端服务骨架",
    version="0.5.0",
    lifespan=lifespan,
)

register_middleware(app)
register_exception_handler(app)

for router in (
    health.router,
    auth.router,
    chat.router,
    conversations.router,
    messages.router,
    llm.router,
    resumes.router,
    match.router,
    rag.router,
    interview.router,
    agent.router,
):
    app.include_router(router)


@app.get("/")
async def root() -> dict[str, str]:
    return {"message": "Agent Backend 已启动，访问 /docs 查看接口文档"}


@app.get("/boom")
async def boom() -> dict[str, str]:
    """临时接口：验证 500 兜底处理器。验证完请删掉。"""
    raise RuntimeError("这是用于验证 500 兜底处理器的故意异常")