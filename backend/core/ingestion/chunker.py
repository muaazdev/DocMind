"""Adaptive chunker that selects strategy based on document type heuristics."""

import re
from dataclasses import dataclass

import structlog

from core.ingestion.parsers.base import ParsedPage

logger = structlog.get_logger(__name__)

CHUNK_STRATEGIES = {
    "faq": {"size": 256, "overlap": 32},
    "report": {"size": 512, "overlap": 64},
    "legal": {"size": 1024, "overlap": 128},
    "default": {"size": 512, "overlap": 64},
}


@dataclass
class Chunk:
    """A text segment ready for embedding."""

    text: str
    page_number: int
    chunk_index: int
    document_id: str
    tenant_id: str
    token_count: int


def detect_doc_type(pages: list[ParsedPage]) -> str:
    """Detect document type using simple heuristics.

    - legal: avg sentence length > 25 words AND page count > 10
    - faq: avg sentence length < 10 words OR "Q:" appears frequently
    - report/default: everything else
    """
    if not pages:
        return "default"

    full_text = " ".join(p.text for p in pages)
    sentences = re.split(r"[.!?]+", full_text)
    sentences = [s.strip() for s in sentences if s.strip()]

    if not sentences:
        return "default"

    avg_sentence_len = sum(len(s.split()) for s in sentences) / len(sentences)
    page_count = len(pages)

    # Count Q: occurrences for FAQ detection
    q_count = full_text.count("Q:")

    if avg_sentence_len < 10 or q_count >= 5:
        return "faq"

    if avg_sentence_len > 25 and page_count > 10:
        return "legal"

    return "report"


def _estimate_tokens(text: str) -> int:
    """Estimate token count as roughly words * 1.3."""
    return max(1, int(len(text.split()) * 1.3))


def chunk_pages(
    pages: list[ParsedPage],
    document_id: str,
    tenant_id: str,
    strategy: str | None = None,
) -> list[Chunk]:
    """Split ParsedPage objects into Chunk objects using adaptive strategy.

    Args:
        pages: Parsed pages from a document parser.
        document_id: UUID of the document.
        tenant_id: UUID of the tenant.
        strategy: Force a specific strategy. If None, auto-detect.

    Returns:
        List of Chunk objects with sequential chunk_index.
    """
    if not pages:
        return []

    if strategy is None:
        strategy = detect_doc_type(pages)

    config = CHUNK_STRATEGIES.get(strategy, CHUNK_STRATEGIES["default"])
    chunk_size = config["size"]
    overlap = config["overlap"]

    logger.info(
        "chunking_started",
        strategy=strategy,
        chunk_size=chunk_size,
        overlap=overlap,
        page_count=len(pages),
        document_id=document_id,
    )

    chunks: list[Chunk] = []
    chunk_index = 0

    # Build a list of (word, page_number) pairs to track source pages
    word_page_pairs: list[tuple[str, int]] = []
    for page in pages:
        words = page.text.split()
        for word in words:
            word_page_pairs.append((word, page.page_number))

    if not word_page_pairs:
        return []

    # Convert token-based sizes to approximate word counts (tokens ≈ words * 1.3)
    words_per_chunk = max(1, int(chunk_size / 1.3))
    words_overlap = max(0, int(overlap / 1.3))

    i = 0
    while i < len(word_page_pairs):
        end = min(i + words_per_chunk, len(word_page_pairs))
        chunk_pairs = word_page_pairs[i:end]

        text = " ".join(w for w, _ in chunk_pairs)
        # Use the page number of the first word in the chunk
        page_number = chunk_pairs[0][1]
        token_count = _estimate_tokens(text)

        chunks.append(
            Chunk(
                text=text,
                page_number=page_number,
                chunk_index=chunk_index,
                document_id=document_id,
                tenant_id=tenant_id,
                token_count=token_count,
            )
        )
        chunk_index += 1

        # Advance by (chunk_size - overlap) words
        step = max(1, words_per_chunk - words_overlap)
        i += step

    logger.info(
        "chunking_completed",
        strategy=strategy,
        total_chunks=len(chunks),
        document_id=document_id,
    )
    return chunks
