"""Plain text parser."""

import structlog

from core.ingestion.parsers.base import ParsedPage, ParseError

logger = structlog.get_logger(__name__)

WORDS_PER_PAGE = 400


def parse_txt(file_bytes: bytes, filename: str) -> list[ParsedPage]:
    """Extract text from a plain text file with pseudo page numbers.

    Text is split on double newlines into sections, then grouped into
    pages of ~400 words each.

    Args:
        file_bytes: Raw text file content.
        filename: Original filename for error reporting.

    Returns:
        List of ParsedPage objects with text and pseudo page numbers.

    Raises:
        ParseError: If the file cannot be decoded.
    """
    if not file_bytes:
        return []

    try:
        text = file_bytes.decode("utf-8")
    except UnicodeDecodeError:
        try:
            text = file_bytes.decode("latin-1")
        except Exception as exc:
            raise ParseError(filename, f"Cannot decode text file: {exc}") from exc

    text = text.strip()
    if not text:
        return []

    words = text.split()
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

    logger.info(
        "txt_parsed",
        filename=filename,
        total_pages=len(pages),
    )
    return pages
