"""Batch embedding via OpenAI text-embedding-3-small with retry/backoff."""

import asyncio

import structlog
from openai import AsyncOpenAI, RateLimitError

from config import settings

logger = structlog.get_logger(__name__)

EMBEDDING_MODEL = "text-embedding-3-small"
MAX_BATCH_SIZE = 100
MAX_RETRIES = 3
BASE_DELAY = 1.0  # seconds


async def embed_texts(
    texts: list[str],
    client: AsyncOpenAI | None = None,
) -> list[list[float]]:
    """Embed a list of texts using OpenAI, batching at most 100 per request.

    Args:
        texts: The texts to embed.
        client: Optional AsyncOpenAI client (for dependency injection in tests).

    Returns:
        List of embedding vectors, one per input text.
    """
    if not texts:
        return []

    if client is None:
        client = AsyncOpenAI(api_key=settings.openai_api_key)

    all_embeddings: list[list[float]] = []

    for i in range(0, len(texts), MAX_BATCH_SIZE):
        batch = texts[i : i + MAX_BATCH_SIZE]
        embeddings = await _embed_batch_with_retry(client, batch)
        all_embeddings.extend(embeddings)

    logger.info(
        "embedding_completed",
        total_texts=len(texts),
        total_batches=(len(texts) + MAX_BATCH_SIZE - 1) // MAX_BATCH_SIZE,
    )
    return all_embeddings


async def _embed_batch_with_retry(
    client: AsyncOpenAI,
    texts: list[str],
) -> list[list[float]]:
    """Embed a single batch with exponential backoff on rate limit errors."""
    for attempt in range(MAX_RETRIES):
        try:
            response = await client.embeddings.create(
                model=EMBEDDING_MODEL,
                input=texts,
            )
            return [item.embedding for item in response.data]
        except RateLimitError:
            if attempt == MAX_RETRIES - 1:
                raise
            delay = BASE_DELAY * (2**attempt)
            logger.warning(
                "openai_rate_limit",
                attempt=attempt + 1,
                retry_delay=delay,
            )
            await asyncio.sleep(delay)

    # Unreachable, but satisfies type checker
    raise RuntimeError("Exhausted retries")  # pragma: no cover
