"""DOCX parser using python-docx."""

import structlog

from core.ingestion.parsers.base import ParsedPage, ParseError

logger = structlog.get_logger(__name__)

WORDS_PER_PAGE = 400


def parse_docx(file_bytes: bytes, filename: str) -> list[ParsedPage]:
    """Extract text from a DOCX file with pseudo page numbers.

    Paragraphs are concatenated and split into pages every 400 words.

    Args:
        file_bytes: Raw DOCX file content.
        filename: Original filename for error reporting.

    Returns:
        List of ParsedPage objects with text and pseudo page numbers.

    Raises:
        ParseError: If the file is not a valid DOCX or cannot be read.
    """
    if not file_bytes:
        return []

    try:
        import io

        from docx import Document
    except ImportError as exc:
        raise ParseError(filename, "python-docx is not installed") from exc

    try:
        doc = Document(io.BytesIO(file_bytes))
    except Exception as exc:
        raise ParseError(filename, f"Cannot open DOCX: {exc}") from exc

    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    if not paragraphs:
        return []

    full_text = "\n\n".join(paragraphs)
    pages = _split_into_pages(full_text)

    logger.info(
        "docx_parsed",
        filename=filename,
        total_pages=len(pages),
        total_paragraphs=len(paragraphs),
    )
    return pages


def _split_into_pages(text: str) -> list[ParsedPage]:
    """Split text into pseudo pages of ~400 words each."""
    words = text.split()
    if not words:
        return []

    pages: list[ParsedPage] = []
    page_number = 1

    for i in range(0, len(words), WORDS_PER_PAGE):
        page_words = words[i : i + WORDS_PER_PAGE]
        page_text = " ".join(page_words)
        pages.append(
            ParsedPage(
                text=page_text,
                page_number=page_number,
                word_count=len(page_words),
            )
        )
        page_number += 1

    return pages
