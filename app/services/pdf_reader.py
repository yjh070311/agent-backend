"""PDF 文本提取与清洗。"""

import re
from pathlib import Path

import pdfplumber

from app.utils.errors import BusinessException


class PdfReadError(BusinessException):
    """PDF 读不出可用文本。"""

    def __init__(self, message: str) -> None:
        super().__init__(code=42211, message=message, status_code=422)


def clean_text(raw: str) -> str:
    """去掉重复页眉页脚、连续空行和首尾空白。"""
    lines: list[str] = []
    for line in (item.strip() for item in raw.splitlines()):
        if not line:
            continue
        if lines and lines[-1] == line:   # 重复页眉/页脚只留一次
            continue
        lines.append(line)

    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_text(pdf_path: Path, max_chars: int = 20000) -> str:
    """逐页抽文本并清洗；超过上限截断以保护 token 预算。"""
    pages: list[str] = []
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                content = page.extract_text() or ""
                if content.strip():
                    pages.append(content)
    except Exception as exc:
        raise PdfReadError(f"PDF 解析失败：{exc}") from exc

    text = clean_text("\n".join(pages))
    if not text:
        raise PdfReadError("没有从 PDF 中提取到文本，可能是扫描件")
    return text[:max_chars]