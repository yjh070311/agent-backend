"""简历接口"""

import httpx2
from fastapi import APIRouter, Depends

from app.models import User
from app.schemas.resume import ParseTextRequest, ResumeProfile
from app.services.llm_client import get_llm_http
from app.services.resume_parser import parse_resume_text
from app.utils.deps import get_current_user
from app.utils.response import ApiResponse

router = APIRouter(prefix="/resume", tags=["简历"])


@router.post("/parse", response_model=ApiResponse[ResumeProfile])
async def parse_resume(
    payload: ParseTextRequest,
    http: httpx2.AsyncClient = Depends(get_llm_http),
    user: User = Depends(get_current_user),
) -> ApiResponse[ResumeProfile]:
    """把简历纯文本解析成结构化画像。

    v1 先只收文本：把「解析质量」这件事单独验证清楚，
    PDF/Word 上传放到下一步，避免一开始就被文件格式淹没。
    """
    profile = await parse_resume_text(http, payload.text)
    return ApiResponse.success(data=profile)


import uuid
from pathlib import Path

from fastapi import File, UploadFile

from app.schemas.resume import ResumeUploadResult
from app.services.pdf_reader import extract_text
from app.utils.errors import BusinessException

MAX_PDF_BYTES = 5 * 1024 * 1024
UPLOAD_DIR = Path("data/uploads")


@router.post("/upload", response_model=ApiResponse[ResumeUploadResult])
async def upload_resume(
    file: UploadFile = File(...),
    http: httpx2.AsyncClient = Depends(get_llm_http),
    user: User = Depends(get_current_user),
) -> ApiResponse[ResumeUploadResult]:
    """上传 PDF → 抽文本 → 结构化画像。

    三道前置校验都在调模型之前：类型、大小、文件头。
    校验不过就不该花钱。
    """
    if file.content_type not in {"application/pdf", "application/x-pdf"}:
        raise BusinessException(code=40006, message="只支持 PDF 文件", status_code=400)

    data = await file.read()
    if len(data) > MAX_PDF_BYTES:
        raise BusinessException(code=40007, message="文件不能超过 5MB", status_code=413)
    if not data.startswith(b"%PDF"):
        raise BusinessException(code=40008, message="文件不是有效的 PDF", status_code=400)

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    pdf_path = UPLOAD_DIR / f"{uuid.uuid4().hex}.pdf"
    pdf_path.write_bytes(data)

    text = extract_text(pdf_path)
    profile = await parse_resume_text(http, text)
    return ApiResponse.success(
        data=ResumeUploadResult(
            filename=file.filename or "resume.pdf",
            char_count=len(text),
            profile=profile,
        )
    )