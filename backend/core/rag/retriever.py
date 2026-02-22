"""Hybrid retriever: dense + sparse search merged via Reciprocal Rank Fusion."""

import asyncio
from collections import defaultdict

import structlog
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from core.ingestion.embedder import embed_texts
from core.rag.bm25_index import BM25Index
from core.vectorstore.base import SearchResult, VectorStoreInterface

logger = structlog.get_logger(__name__)

RRF_K = 60  # Standard RRF constant


def rrf_merge(
    dense_results: list[SearchResult],
    sparse_results: list[SearchResult],
    top_k: int = 20,
) -> list[SearchResult]:
    """Merge dense and sparse results using Reciprocal Rank Fusion.

    RRF score: score(d) = sum(1 / (k + rank_i(d))) for each ranking list i.
    Deduplicates by vector_id — same chunk from both lists gets combined score.
    """
    scores: dict[str, float] = defaultdict(float)
    results_by_id: dict[str, SearchResult] = {}

    for rank, result in enumerate(dense_results):
        scores[result.vector_id] += 1.0 / (RRF_K + rank + 1)
        results_by_id[result.vector_id] = result

    for rank, result in enumerate(sparse_results):
        scores[result.vector_id] += 1.0 / (RRF_K + rank + 1)
        # Keep whichever result we saw first, but update score
        if result.vector_id not in results_by_id:
            results_by_id[result.vector_id] = result

    # Sort by RRF score descending
    sorted_ids = sorted(scores.keys(), key=lambda vid: scores[vid], reverse=True)[:top_k]

    merged: list[SearchResult] = []
    for vid in sorted_ids:
        result = results_by_id[vid]
        merged.append(
            SearchResult(
                text=result.text,
                doc_id=result.doc_id,
                page_number=result.page_number,
                chunk_index=result.chunk_index,
                score=scores[vid],
                vector_id=vid,
            )
        )

    return merged


async def hybrid_search(
    query_text: str,
    tenant_id: str,
    collection_name: str,
    vector_store: VectorStoreInterface,
    session: AsyncSession,
    redis: Redis,
    top_k: int = 20,
) -> list[SearchResult]:
    """Run dense + sparse search concurrently, merge with RRF.

    1. Embed query → dense search via vector store
    2. BM25 sparse search via BM25Index
    3. Merge with RRF, return top-K
    """
    # Embed query for dense search
    embeddings = await embed_texts([query_text])
    query_embedding = embeddings[0]

    # Run dense and sparse concurrently
    bm25_index = BM25Index(redis=redis, session=session)

    dense_task = vector_store.query(
        embedding=query_embedding,
        tenant_id=tenant_id,
        collection_name=collection_name,
        top_k=top_k,
    )
    sparse_task = bm25_index.query(
        query_text=query_text,
        tenant_id=tenant_id,
        collection_name=collection_name,
        top_k=top_k,
    )

    dense_results, sparse_results = await asyncio.gather(dense_task, sparse_task)

    logger.info(
        "hybrid_search",
        tenant_id=tenant_id,
        collection=collection_name,
        dense_count=len(dense_results),
        sparse_count=len(sparse_results),
    )

    merged = rrf_merge(dense_results, sparse_results, top_k=top_k)

    logger.info(
        "hybrid_search_merged",
        tenant_id=tenant_id,
        merged_count=len(merged),
    )
    return merged
