"""Unit tests for adaptive chunker."""

import pytest

from core.ingestion.chunker import Chunk, chunk_pages, detect_doc_type
from core.ingestion.parsers.base import ParsedPage


# ── Helpers ───────────────────────────────────────────────────────────


def _make_pages(word_count: int, page_count: int = 1) -> list[ParsedPage]:
    """Create ParsedPage objects with the given total word count spread across pages.

    Words are globally numbered (word0, word1, ...) across all pages so overlap
    checks work correctly.
    """
    words_per_page = max(1, word_count // page_count)
    pages = []
    remaining = word_count
    global_idx = 0
    for i in range(page_count):
        n = min(words_per_page, remaining)
        text = " ".join(f"word{global_idx + j}" for j in range(n))
        pages.append(ParsedPage(text=text, page_number=i + 1, word_count=n))
        global_idx += n
        remaining -= n
    return pages


def _make_faq_pages() -> list[ParsedPage]:
    """Create pages that should be detected as FAQ (short sentences, Q: markers)."""
    text = "Q: What is RAG? A: Retrieval Augmented Generation. Q: How? A: Hybrid search. Q: Why? A: Better answers. Q: When? A: Now. Q: Where? A: Everywhere."
    return [ParsedPage(text=text, page_number=1, word_count=len(text.split()))]


def _make_legal_pages() -> list[ParsedPage]:
    """Create pages that should be detected as legal (long sentences, many pages)."""
    long_sentence = (
        "Notwithstanding any provision to the contrary contained herein the parties "
        "hereby agree and acknowledge that all representations warranties covenants "
        "and obligations set forth in this agreement shall survive the closing date "
        "and shall remain in full force and effect for a period of not less than "
        "twenty-four months following the effective date of this agreement."
    )
    pages = []
    for i in range(15):
        pages.append(
            ParsedPage(
                text=f"{long_sentence} {long_sentence} {long_sentence}",
                page_number=i + 1,
                word_count=len(long_sentence.split()) * 3,
            )
        )
    return pages


def _make_report_pages() -> list[ParsedPage]:
    """Create pages that should be detected as report (medium-length sentences)."""
    text = (
        "Machine learning models process data in batches and produce predictions "
        "that are validated against held-out test sets for accuracy measurement. "
        "The results are stored in a relational database for later analysis and "
        "reporting by the engineering and data science teams across the organization. "
        "Performance metrics include model accuracy, inference latency, throughput "
        "measurements, and resource utilization across different deployment targets."
    )
    return [
        ParsedPage(text=text, page_number=i + 1, word_count=len(text.split()))
        for i in range(5)
    ]


# ── Detection Tests ───────────────────────────────────────────────────


class TestDetectDocType:
    def test_empty_pages_returns_default(self) -> None:
        assert detect_doc_type([]) == "default"

    def test_faq_detected_by_q_markers(self) -> None:
        assert detect_doc_type(_make_faq_pages()) == "faq"

    def test_legal_detected_by_long_sentences_and_many_pages(self) -> None:
        assert detect_doc_type(_make_legal_pages()) == "legal"

    def test_report_detected_for_normal_text(self) -> None:
        assert detect_doc_type(_make_report_pages()) == "report"

    def test_faq_detected_by_short_sentences(self) -> None:
        short = [ParsedPage(text="Yes. No. Maybe. Ok. Sure.", page_number=1, word_count=5)]
        assert detect_doc_type(short) == "faq"


# ── Chunking Tests ────────────────────────────────────────────────────


class TestChunkPages:
    def test_empty_pages_returns_empty(self) -> None:
        assert chunk_pages([], "doc1", "tenant1") == []

    def test_returns_chunk_objects(self) -> None:
        pages = _make_pages(100)
        chunks = chunk_pages(pages, "doc1", "tenant1", strategy="report")
        assert all(isinstance(c, Chunk) for c in chunks)

    def test_chunk_index_is_sequential(self) -> None:
        pages = _make_pages(1000, page_count=5)
        chunks = chunk_pages(pages, "doc1", "tenant1", strategy="report")
        for i, chunk in enumerate(chunks):
            assert chunk.chunk_index == i

    def test_no_empty_chunks(self) -> None:
        pages = _make_pages(500, page_count=3)
        chunks = chunk_pages(pages, "doc1", "tenant1", strategy="report")
        for chunk in chunks:
            assert chunk.text.strip() != ""
            assert chunk.token_count > 0

    def test_document_id_and_tenant_id_set(self) -> None:
        pages = _make_pages(100)
        chunks = chunk_pages(pages, "doc-abc", "tenant-xyz", strategy="default")
        for chunk in chunks:
            assert chunk.document_id == "doc-abc"
            assert chunk.tenant_id == "tenant-xyz"

    def test_page_numbers_preserved(self) -> None:
        pages = [
            ParsedPage(text="hello world " * 50, page_number=3, word_count=100),
            ParsedPage(text="foo bar " * 50, page_number=7, word_count=100),
        ]
        chunks = chunk_pages(pages, "doc1", "tenant1", strategy="faq")
        page_numbers = {c.page_number for c in chunks}
        # Chunks should reference pages from the source
        assert page_numbers.issubset({3, 7})

    def test_small_doc_single_chunk(self) -> None:
        pages = [ParsedPage(text="Short text here.", page_number=1, word_count=3)]
        chunks = chunk_pages(pages, "doc1", "tenant1", strategy="report")
        assert len(chunks) == 1
        assert chunks[0].chunk_index == 0


# ── Strategy-Specific Tests ───────────────────────────────────────────


class TestChunkStrategies:
    def test_legal_produces_larger_chunks_than_faq(self) -> None:
        pages = _make_pages(2000, page_count=15)

        legal_chunks = chunk_pages(pages, "doc1", "t1", strategy="legal")
        faq_chunks = chunk_pages(pages, "doc1", "t1", strategy="faq")

        avg_legal = sum(c.token_count for c in legal_chunks) / len(legal_chunks)
        avg_faq = sum(c.token_count for c in faq_chunks) / len(faq_chunks)

        assert avg_legal > avg_faq

    def test_faq_chunks_are_small(self) -> None:
        pages = _make_pages(1000, page_count=3)
        chunks = chunk_pages(pages, "doc1", "t1", strategy="faq")
        # FAQ strategy: 256 tokens ≈ 197 words, each chunk should be ≤ ~256 tokens
        for chunk in chunks:
            assert chunk.token_count <= 300  # Allow some tolerance

    def test_legal_chunks_are_large(self) -> None:
        pages = _make_pages(3000, page_count=15)
        chunks = chunk_pages(pages, "doc1", "t1", strategy="legal")
        # Legal strategy: 1024 tokens, most chunks should be near that
        # Only the last chunk may be smaller
        for chunk in chunks[:-1]:
            assert chunk.token_count >= 500

    def test_overlap_exists_between_consecutive_chunks(self) -> None:
        pages = _make_pages(1000, page_count=3)
        chunks = chunk_pages(pages, "doc1", "t1", strategy="report")

        if len(chunks) < 2:
            pytest.skip("Not enough chunks to test overlap")

        # report overlap = 64 tokens ≈ 49 words
        overlap_words_count = max(1, int(64 / 1.3))

        for i in range(len(chunks) - 1):
            words_current = chunks[i].text.split()
            words_next = chunks[i + 1].text.split()
            tail = words_current[-overlap_words_count:]
            head = words_next[:overlap_words_count]
            assert tail == head

    def test_auto_detection_selects_strategy(self) -> None:
        faq_pages = _make_faq_pages()
        chunks = chunk_pages(faq_pages, "doc1", "t1")
        # FAQ auto-detected, should produce small chunks
        for chunk in chunks:
            assert chunk.token_count <= 300
