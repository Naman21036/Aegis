"""Safe document text extraction for PDF, DOCX, TXT, and Markdown (Phase 7)."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader

from app.core.exceptions import AppError

_ALLOWED_EXTENSIONS: dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/markdown",
}


@dataclass(frozen=True, slots=True)
class ExtractedDocument:
    text: str
    mime_type: str
    safe_filename: str
    page_count: int | None = None


def sanitize_filename(filename: str) -> str:
    """Strip directory components and dangerous characters (path traversal guard)."""
    base = Path(filename.replace("\\", "/")).name
    cleaned = re.sub(r"[^A-Za-z0-9._\-]", "_", base).strip("._")
    return cleaned[:200] if cleaned else "document"


def extract_document_text(
    data: bytes,
    *,
    filename: str,
    max_bytes: int = 10 * 1024 * 1024,
) -> ExtractedDocument:
    """Validate format/size and safely extract plain text from supported documents."""
    if not data:
        raise AppError(
            code="empty_document",
            message="Uploaded document is empty.",
            status_code=422,
        )
    if len(data) > max_bytes:
        raise AppError(
            code="document_too_large",
            message="Uploaded document exceeds maximum allowed size.",
            status_code=413,
        )

    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    expected_mime = _ALLOWED_EXTENSIONS.get(ext)
    if expected_mime is None:
        raise AppError(
            code="unsupported_document_format",
            message="Supported formats are PDF, DOCX, TXT, and Markdown.",
            status_code=422,
        )

    if ext == ".pdf":
        if not data.startswith(b"%PDF-"):
            raise AppError(
                code="invalid_document_format",
                message="File content does not match a valid PDF header.",
                status_code=422,
            )
        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise AppError(
                    code="encrypted_document",
                    message="Encrypted PDF documents cannot be inspected safely.",
                    status_code=422,
                )
            pages = [page.extract_text() or "" for page in reader.pages]
            text = "\n\n".join(pages).strip()
            return ExtractedDocument(
                text=text,
                mime_type=expected_mime,
                safe_filename=safe_name,
                page_count=len(pages),
            )
        except AppError:
            raise
        except Exception as exc:
            raise AppError(
                code="document_parse_failed",
                message="Failed to parse PDF document safely.",
                status_code=422,
            ) from exc

    if ext == ".docx":
        if not data.startswith(b"PK\x03\x04"):
            raise AppError(
                code="invalid_document_format",
                message="File content does not match a valid DOCX archive.",
                status_code=422,
            )
        try:
            doc = DocxDocument(io.BytesIO(data))
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            text = "\n\n".join(paragraphs).strip()
            return ExtractedDocument(
                text=text,
                mime_type=expected_mime,
                safe_filename=safe_name,
                page_count=None,
            )
        except Exception as exc:
            raise AppError(
                code="document_parse_failed",
                message="Failed to parse DOCX document safely.",
                status_code=422,
            ) from exc

    # TXT / Markdown
    try:
        text = data.decode("utf-8").strip()
    except UnicodeDecodeError as exc:
        raise AppError(
            code="invalid_text_encoding",
            message="Text and Markdown documents must be valid UTF-8.",
            status_code=422,
        ) from exc
    return ExtractedDocument(
        text=text,
        mime_type=expected_mime,
        safe_filename=safe_name,
        page_count=None,
    )
