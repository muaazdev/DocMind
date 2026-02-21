"""Base types for document parsers."""

from dataclasses import dataclass


class ParseError(Exception):
    """Raised when a document cannot be parsed."""

    def __init__(self, filename: str, reason: str) -> None:
        self.filename = filename
        self.reason = reason
        super().__init__(f"Failed to parse '{filename}': {reason}")


@dataclass
class ParsedPage:
    """A single page of extracted text from a document."""

    text: str
    page_number: int
    word_count: int
