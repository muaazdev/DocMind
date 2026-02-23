"""LLM generator: builds prompt, streams response, extracts citations."""

import re
from collections.abc import AsyncGenerator
from dataclasses import dataclass

import structlog
from openai import AsyncOpenAI

from config import settings
from core.rag.prompts import SYSTEM_PROMPT
from core.vectorstore.base import SearchResult

logger = structlog.get_logger(__name__)

MODEL = "gpt-5.2-mini"
TEMPERATURE = 0.3

CITATION_PATTERN = re.compile(r"\[SOURCE:\s*(.+?),\s*page\s*(\d+)\]")


@dataclass
class Citation:
    """Structured citation extracted from LLM output."""

    filename: str
    page_number: int
    doc_id: str
    chunk_index: int


def build_context_block(results: list[SearchResult], doc_filenames: dict[str, str]) -> str:
    """Build the context block from search results.

    Args:
        results: Reranked search results.
        doc_filenames: Mapping of doc_id → filename for citation labels.
    """
    blocks: list[str] = []
    for r in results:
        filename = doc_filenames.get(r.doc_id, r.doc_id)
        label = f"[SOURCE: {filename}, page {r.page_number}]"
        blocks.append(f"{label}\n{r.text}")
    return "\n\n---\n\n".join(blocks)


def build_history_block(memory: list[dict[str, str]]) -> str:
    """Format conversation history for the prompt."""
    if not memory:
        return "(No previous conversation)"
    lines: list[str] = []
    for msg in memory:
        role = "User" if msg["role"] == "human" else "Assistant"
        lines.append(f"{role}: {msg['content']}")
    return "\n".join(lines)


def extract_citations(
    text: str,
    results: list[SearchResult],
    doc_filenames: dict[str, str],
) -> list[Citation]:
    """Parse [SOURCE: filename, page N] markers from LLM output."""
    citations: list[Citation] = []
    seen: set[tuple[str, int]] = set()

    for match in CITATION_PATTERN.finditer(text):
        filename = match.group(1).strip()
        page = int(match.group(2))

        if (filename, page) in seen:
            continue
        seen.add((filename, page))

        # Find matching result for metadata
        doc_id = ""
        chunk_index = 0
        for r in results:
            r_filename = doc_filenames.get(r.doc_id, r.doc_id)
            if r_filename == filename and r.page_number == page:
                doc_id = r.doc_id
                chunk_index = r.chunk_index
                break

        citations.append(Citation(
            filename=filename,
            page_number=page,
            doc_id=doc_id,
            chunk_index=chunk_index,
        ))

    return citations


async def generate_stream(
    query: str,
    results: list[SearchResult],
    doc_filenames: dict[str, str],
    memory: list[dict[str, str]],
) -> AsyncGenerator[str, None]:
    """Stream LLM response token-by-token.

    Yields string chunks as they arrive from OpenAI.
    """
    context_block = build_context_block(results, doc_filenames)
    history_block = build_history_block(memory)

    system_prompt = SYSTEM_PROMPT.format(
        context_block=context_block,
        history=history_block,
    )

    client = AsyncOpenAI(api_key=settings.openai_api_key)

    try:
        stream = await client.chat.completions.create(
            model=MODEL,
            temperature=TEMPERATURE,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": query},
            ],
            stream=True,
        )

        async for chunk in stream:
            delta = chunk.choices[0].delta
            if delta.content:
                yield delta.content
    finally:
        await client.close()
