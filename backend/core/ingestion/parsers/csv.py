"""CSV parser using pandas."""

import structlog

from core.ingestion.parsers.base import ParsedPage, ParseError

logger = structlog.get_logger(__name__)


def parse_csv(file_bytes: bytes, filename: str) -> list[ParsedPage]:
    """Extract text from a CSV file, converting each row to readable text.

    Each row becomes: "Column1: val1 | Column2: val2 | ...".
    Each row is treated as a separate page.

    Args:
        file_bytes: Raw CSV file content.
        filename: Original filename for error reporting.

    Returns:
        List of ParsedPage objects, one per row.

    Raises:
        ParseError: If the file is not a valid CSV or cannot be read.
    """
    if not file_bytes:
        return []

    try:
        import io

        import pandas as pd
    except ImportError as exc:
        raise ParseError(filename, "pandas is not installed") from exc

    try:
        df = pd.read_csv(io.BytesIO(file_bytes), on_bad_lines="error")
    except Exception as exc:
        raise ParseError(filename, f"Cannot parse CSV: {exc}") from exc

    if df.empty:
        return []

    pages: list[ParsedPage] = []
    columns = list(df.columns)

    for row_idx, row in df.iterrows():
        parts = []
        for col in columns:
            val = row[col]
            if pd.notna(val):
                parts.append(f"{col}: {val}")
        if parts:
            text = " | ".join(parts)
            word_count = len(text.split())
            pages.append(
                ParsedPage(
                    text=text,
                    page_number=int(row_idx) + 1,  # type: ignore[arg-type]
                    word_count=word_count,
                )
            )

    logger.info(
        "csv_parsed",
        filename=filename,
        total_rows=len(pages),
        columns=columns,
    )
    return pages
