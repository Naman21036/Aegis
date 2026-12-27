"""Privacy-aware chunking operating strictly on already-sanitized text."""

from __future__ import annotations

import re
from dataclasses import dataclass

_TOKEN_BOUNDARY_RE = re.compile(r"([A-Z]+_\d{3}|\[REDACTED\]|\[[A-Z_]+\])")


@dataclass(frozen=True, slots=True)
class TextChunk:
    chunk_index: int
    text: str
    section_ref: str | None = None
    page_number: int | None = None
    token_count: int = 0


def chunk_sanitized_text(
    text: str,
    *,
    max_chars: int = 600,
    overlap_chars: int = 80,
) -> list[TextChunk]:
    """Split sanitized text on paragraph/word boundaries without slicing privacy tokens."""
    cleaned = text.strip()
    if not cleaned:
        return []

    paragraphs = [p.strip() for p in re.split(r"\n{2,}", cleaned) if p.strip()]
    chunks: list[TextChunk] = []
    current_parts: list[str] = []
    current_len = 0
    current_section: str | None = None

    def _flush() -> None:
        nonlocal current_parts, current_len
        if not current_parts:
            return
        body = "\n\n".join(current_parts).strip()
        if body:
            chunks.append(
                TextChunk(
                    chunk_index=len(chunks),
                    text=body,
                    section_ref=current_section,
                    token_count=len(body.split()),
                )
            )
        if overlap_chars > 0 and body:
            tail = body[-overlap_chars:]
            # Avoid starting overlap in the middle of a token marker
            space_idx = tail.find(" ")
            overlap = tail[space_idx + 1 :].strip() if space_idx != -1 else ""
            current_parts = [overlap] if overlap else []
            current_len = len(overlap)
        else:
            current_parts = []
            current_len = 0

    for para in paragraphs:
        if para.startswith("#"):
            current_section = para.lstrip("#").strip()[:200]
        if len(para) > max_chars:
            if current_parts:
                _flush()
            # Split oversized paragraph safely on whitespace boundaries
            words = para.split()
            buf: list[str] = []
            buf_len = 0
            for word in words:
                # Preserve intact privacy tokens
                add_len = len(word) + (1 if buf else 0)
                if buf and buf_len + add_len > max_chars:
                    chunk_str = " ".join(buf)
                    chunks.append(
                        TextChunk(
                            chunk_index=len(chunks),
                            text=chunk_str,
                            section_ref=current_section,
                            token_count=len(buf),
                        )
                    )
                    buf = []
                    buf_len = 0
                buf.append(word)
                buf_len += len(word) + (1 if len(buf) > 1 else 0)
            if buf:
                chunk_str = " ".join(buf)
                chunks.append(
                    TextChunk(
                        chunk_index=len(chunks),
                        text=chunk_str,
                        section_ref=current_section,
                        token_count=len(buf),
                    )
                )
            continue

        projected = current_len + len(para) + (2 if current_parts else 0)
        if current_parts and projected > max_chars:
            _flush()
        current_parts.append(para)
        current_len += len(para) + (2 if len(current_parts) > 1 else 0)

    if current_parts:
        body = "\n\n".join(current_parts).strip()
        if body and (not chunks or body != chunks[-1].text):
            chunks.append(
                TextChunk(
                    chunk_index=len(chunks),
                    text=body,
                    section_ref=current_section,
                    token_count=len(body.split()),
                )
            )
    return chunks
