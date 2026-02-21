"""PDF parser using PyMuPDF (fitz)."""

import structlog

from core.ingestion.parsers.base import ParsedPage, ParseError

logger = structlog.get_logger(__name__)


def parse_pdf(file_bytes: bytes, filename: str) -> list[ParsedPage]:
    """Extract text from a PDF file, one ParsedPage per page.

    Args:
        file_bytes: Raw PDF file content.
        filename: Original filename for error reporting.

    Returns:
        List of ParsedPage objects with text and page numbers.

    Raises:
        ParseError: If the file is not a valid PDF or cannot be read.
    """
    try:
        import fitz  # PyMuPDF
    except ImportError as exc:
        raise ParseError(filename, "PyMuPDF (fitz) is not installed") from exc

    if not file_bytes:
        return []

    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        raise ParseError(filename, f"Cannot open PDF: {exc}") from exc

    pages: list[ParsedPage] = []
    try:
        for page_num in range(len(doc)):
            page = doc[page_num]
            text = page.get_text("text")
            if text.strip():
                word_count = len(text.split())
                pages.append(
                    ParsedPage(
                        text=text.strip(),
                        page_number=page_num + 1,
                        word_count=word_count,
                    )
                )
    finally:
        doc.close()

    logger.info(
        "pdf_parsed",
        filename=filename,
        total_pages=len(pages),
    )
    return pages
