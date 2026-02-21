"""Unit tests for document parsers."""

from pathlib import Path

import pytest

from core.ingestion.parsers.base import ParsedPage, ParseError
from core.ingestion.parsers.csv import parse_csv
from core.ingestion.parsers.docx import parse_docx
from core.ingestion.parsers.pdf import parse_pdf
from core.ingestion.parsers.txt import parse_txt

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"


# ── Fixtures ──────────────────────────────────────────────────────────


@pytest.fixture
def sample_pdf_bytes() -> bytes:
    return (FIXTURES_DIR / "sample.pdf").read_bytes()


@pytest.fixture
def sample_docx_bytes() -> bytes:
    return (FIXTURES_DIR / "sample.docx").read_bytes()


@pytest.fixture
def sample_txt_bytes() -> bytes:
    return (FIXTURES_DIR / "sample.txt").read_bytes()


@pytest.fixture
def sample_csv_bytes() -> bytes:
    return (FIXTURES_DIR / "sample.csv").read_bytes()


# ── PDF Parser Tests ─────────────────────────────────────────────────


class TestPdfParser:
    def test_extracts_all_pages(self, sample_pdf_bytes: bytes) -> None:
        pages = parse_pdf(sample_pdf_bytes, "sample.pdf")
        assert len(pages) == 10

    def test_returns_parsed_page_objects(self, sample_pdf_bytes: bytes) -> None:
        pages = parse_pdf(sample_pdf_bytes, "sample.pdf")
        for page in pages:
            assert isinstance(page, ParsedPage)

    def test_page_numbers_are_sequential(self, sample_pdf_bytes: bytes) -> None:
        pages = parse_pdf(sample_pdf_bytes, "sample.pdf")
        for i, page in enumerate(pages):
            assert page.page_number == i + 1

    def test_text_is_not_garbled(self, sample_pdf_bytes: bytes) -> None:
        pages = parse_pdf(sample_pdf_bytes, "sample.pdf")
        assert "DocMind" in pages[0].text
        assert "multi-tenant" in pages[0].text.lower()

    def test_word_count_is_positive(self, sample_pdf_bytes: bytes) -> None:
        pages = parse_pdf(sample_pdf_bytes, "sample.pdf")
        for page in pages:
            assert page.word_count > 0

    def test_empty_bytes_returns_empty_list(self) -> None:
        pages = parse_pdf(b"", "empty.pdf")
        assert pages == []

    def test_malformed_file_raises_parse_error(self) -> None:
        with pytest.raises(ParseError, match="Cannot open PDF"):
            parse_pdf(b"this is not a pdf", "bad.pdf")

    def test_parse_error_contains_filename(self) -> None:
        with pytest.raises(ParseError) as exc_info:
            parse_pdf(b"not a pdf", "report.pdf")
        assert exc_info.value.filename == "report.pdf"


# ── DOCX Parser Tests ────────────────────────────────────────────────


class TestDocxParser:
    def test_extracts_paragraphs(self, sample_docx_bytes: bytes) -> None:
        pages = parse_docx(sample_docx_bytes, "sample.docx")
        assert len(pages) >= 1

    def test_returns_parsed_page_objects(self, sample_docx_bytes: bytes) -> None:
        pages = parse_docx(sample_docx_bytes, "sample.docx")
        for page in pages:
            assert isinstance(page, ParsedPage)

    def test_page_numbers_start_at_one(self, sample_docx_bytes: bytes) -> None:
        pages = parse_docx(sample_docx_bytes, "sample.docx")
        assert pages[0].page_number == 1

    def test_contains_expected_content(self, sample_docx_bytes: bytes) -> None:
        pages = parse_docx(sample_docx_bytes, "sample.docx")
        all_text = " ".join(p.text for p in pages)
        assert "DocMind" in all_text
        assert "architecture" in all_text.lower()

    def test_word_count_matches_text(self, sample_docx_bytes: bytes) -> None:
        pages = parse_docx(sample_docx_bytes, "sample.docx")
        for page in pages:
            assert page.word_count == len(page.text.split())

    def test_pseudo_pages_respect_word_limit(self, sample_docx_bytes: bytes) -> None:
        pages = parse_docx(sample_docx_bytes, "sample.docx")
        for page in pages:
            assert page.word_count <= 400

    def test_empty_bytes_returns_empty_list(self) -> None:
        pages = parse_docx(b"", "empty.docx")
        assert pages == []

    def test_malformed_file_raises_parse_error(self) -> None:
        with pytest.raises(ParseError, match="Cannot open DOCX"):
            parse_docx(b"this is not a docx", "bad.docx")


# ── TXT Parser Tests ─────────────────────────────────────────────────


class TestTxtParser:
    def test_extracts_text(self, sample_txt_bytes: bytes) -> None:
        pages = parse_txt(sample_txt_bytes, "sample.txt")
        assert len(pages) >= 1

    def test_returns_parsed_page_objects(self, sample_txt_bytes: bytes) -> None:
        pages = parse_txt(sample_txt_bytes, "sample.txt")
        for page in pages:
            assert isinstance(page, ParsedPage)

    def test_page_numbers_are_sequential(self, sample_txt_bytes: bytes) -> None:
        pages = parse_txt(sample_txt_bytes, "sample.txt")
        for i, page in enumerate(pages):
            assert page.page_number == i + 1

    def test_contains_expected_content(self, sample_txt_bytes: bytes) -> None:
        pages = parse_txt(sample_txt_bytes, "sample.txt")
        all_text = " ".join(p.text for p in pages)
        assert "Machine" in all_text
        assert "learning" in all_text.lower()

    def test_word_count_matches_text(self, sample_txt_bytes: bytes) -> None:
        pages = parse_txt(sample_txt_bytes, "sample.txt")
        for page in pages:
            assert page.word_count == len(page.text.split())

    def test_pseudo_pages_respect_word_limit(self, sample_txt_bytes: bytes) -> None:
        pages = parse_txt(sample_txt_bytes, "sample.txt")
        for page in pages:
            assert page.word_count <= 400

    def test_empty_bytes_returns_empty_list(self) -> None:
        pages = parse_txt(b"", "empty.txt")
        assert pages == []

    def test_whitespace_only_returns_empty_list(self) -> None:
        pages = parse_txt(b"   \n\n   ", "whitespace.txt")
        assert pages == []

    def test_short_text_is_single_page(self) -> None:
        pages = parse_txt(b"Hello world.", "short.txt")
        assert len(pages) == 1
        assert pages[0].page_number == 1
        assert pages[0].word_count == 2

    def test_latin1_encoding_fallback(self) -> None:
        latin1_text = "Stra\xdfe in M\xfcnchen".encode("latin-1")
        pages = parse_txt(latin1_text, "german.txt")
        assert len(pages) == 1
        assert "Stra" in pages[0].text


# ── CSV Parser Tests ─────────────────────────────────────────────────


class TestCsvParser:
    def test_extracts_all_rows(self, sample_csv_bytes: bytes) -> None:
        pages = parse_csv(sample_csv_bytes, "sample.csv")
        assert len(pages) == 10

    def test_returns_parsed_page_objects(self, sample_csv_bytes: bytes) -> None:
        pages = parse_csv(sample_csv_bytes, "sample.csv")
        for page in pages:
            assert isinstance(page, ParsedPage)

    def test_row_format_includes_column_names(self, sample_csv_bytes: bytes) -> None:
        pages = parse_csv(sample_csv_bytes, "sample.csv")
        first_row = pages[0].text
        assert "Name:" in first_row
        assert "Department:" in first_row
        assert "Role:" in first_row

    def test_row_format_uses_pipe_separator(self, sample_csv_bytes: bytes) -> None:
        pages = parse_csv(sample_csv_bytes, "sample.csv")
        assert " | " in pages[0].text

    def test_page_numbers_match_row_index(self, sample_csv_bytes: bytes) -> None:
        pages = parse_csv(sample_csv_bytes, "sample.csv")
        for i, page in enumerate(pages):
            assert page.page_number == i + 1

    def test_contains_expected_data(self, sample_csv_bytes: bytes) -> None:
        pages = parse_csv(sample_csv_bytes, "sample.csv")
        all_text = " ".join(p.text for p in pages)
        assert "Alice Johnson" in all_text
        assert "Engineering" in all_text

    def test_word_count_is_positive(self, sample_csv_bytes: bytes) -> None:
        pages = parse_csv(sample_csv_bytes, "sample.csv")
        for page in pages:
            assert page.word_count > 0

    def test_empty_bytes_returns_empty_list(self) -> None:
        pages = parse_csv(b"", "empty.csv")
        assert pages == []

    def test_malformed_csv_raises_parse_error(self) -> None:
        # Non-UTF-8 binary that pandas cannot decode
        with pytest.raises(ParseError, match="Cannot parse CSV"):
            parse_csv(b"\xff\xfe\x00\x01", "bad.csv")

    def test_headers_only_returns_empty_list(self) -> None:
        csv_data = b"Name,Age,City\n"
        pages = parse_csv(csv_data, "headers_only.csv")
        assert pages == []

    def test_handles_missing_values(self) -> None:
        csv_data = b"Name,Age\nAlice,30\nBob,\n"
        pages = parse_csv(csv_data, "missing.csv")
        assert len(pages) == 2
        # Bob's row should only have Name (Age is NaN, skipped)
        assert "Age:" not in pages[1].text
