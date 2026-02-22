"""Cohere cross-encoder reranker with Redis caching."""

import hashlib

import cohere
import structlog
from redis.asyncio import Redis

from config import settings
from core.vectorstore.base import SearchResult

logger = structlog.get_logger(__name__)

RERANK_MODEL = "rerank-english-v3.0"
RERANK_TOP_N = 5
CACHE_TTL_SECONDS = 1800  # 30 minutes


def _cache_key(query: str, chunk_ids: list[str]) -> str:
    """Build a deterministic cache key from query + chunk IDs."""
    raw = query + "|" + ",".join(chunk_ids)
    digest = hashlib.sha256(raw.encode()).hexdigest()
    return f"rerank:{digest}"


async def rerank(
    query: str,
    results: list[SearchResult],
    redis: Redis,
    top_n: int = RERANK_TOP_N,
) -> list[SearchResult]:
    """Rerank search results using Cohere cross-encoder.

    Takes hybrid search results (typically top-20) and returns the best
    top_n results re-scored by Cohere's relevance model.
    """
    if not results:
        return []

    if len(results) <= top_n:
        top_n = len(results)

    # Check cache
    chunk_ids = [r.vector_id for r in results]
    key = _cache_key(query, chunk_ids)
    cached = await redis.get(key)
    if cached is not None:
        import json

        logger.debug("rerank_cache_hit", query=query[:50])
        cached_data = json.loads(cached)
        return [SearchResult(**item) for item in cached_data]

    # Call Cohere
    documents = [r.text for r in results]
    client = cohere.AsyncClientV2(api_key=settings.cohere_api_key)

    try:
        response = await client.rerank(
            model=RERANK_MODEL,
            query=query,
            documents=documents,
            top_n=top_n,
        )
    finally:
        await client.close()

    # Build reranked results
    reranked: list[SearchResult] = []
    for item in response.results:
        original = results[item.index]
        reranked.append(
            SearchResult(
                text=original.text,
                doc_id=original.doc_id,
                page_number=original.page_number,
                chunk_index=original.chunk_index,
                score=item.relevance_score,
                vector_id=original.vector_id,
            )
        )

    # Cache result
    import json

    cache_data = json.dumps([
        {
            "text": r.text,
            "doc_id": r.doc_id,
            "page_number": r.page_number,
            "chunk_index": r.chunk_index,
            "score": r.score,
            "vector_id": r.vector_id,
        }
        for r in reranked
    ])
    await redis.set(key, cache_data, ex=CACHE_TTL_SECONDS)

    logger.info(
        "rerank_complete",
        query=query[:50],
        input_count=len(results),
        output_count=len(reranked),
    )
    return reranked
