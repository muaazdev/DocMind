"""BM25 sparse retrieval index with Redis caching."""

import json
import pickle

import structlog
from rank_bm25 import BM25Okapi
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.vectorstore.base import SearchResult
from models.document import Chunk

logger = structlog.get_logger(__name__)

CACHE_TTL_SECONDS = 3600  # 1 hour


def _cache_key(tenant_id: str, collection_name: str) -> str:
    return f"bm25:{tenant_id}:{collection_name}"


class BM25Index:
    """BM25 sparse retrieval index backed by PostgreSQL chunks and cached in Redis."""

    def __init__(self, redis: Redis, session: AsyncSession) -> None:
        self._redis = redis
        self._session = session

    async def query(
        self,
        query_text: str,
        tenant_id: str,
        collection_name: str,
        top_k: int = 20,
    ) -> list[SearchResult]:
        """Run a BM25 query over the tenant's chunks.

        Loads or builds the index, then scores the query against all chunks.
        """
        index_data = await self._load_or_build(tenant_id, collection_name)
        if index_data is None:
            return []

        bm25, chunk_metas = index_data
        tokenized_query = query_text.lower().split()
        scores = bm25.get_scores(tokenized_query)

        # Rank by score descending, take top_k
        scored_indices = sorted(
            range(len(scores)), key=lambda i: scores[i], reverse=True
        )[:top_k]

        results: list[SearchResult] = []
        for idx in scored_indices:
            if scores[idx] <= 0:
                continue
            meta = chunk_metas[idx]
            results.append(
                SearchResult(
                    text=meta["text"],
                    doc_id=meta["doc_id"],
                    page_number=meta["page_number"],
                    chunk_index=meta["chunk_index"],
                    score=float(scores[idx]),
                    vector_id=meta["vector_id"],
                )
            )

        logger.info(
            "bm25_query",
            tenant_id=tenant_id,
            collection=collection_name,
            results_count=len(results),
        )
        return results

    async def _load_or_build(
        self, tenant_id: str, collection_name: str
    ) -> tuple[BM25Okapi, list[dict]] | None:
        """Load index from Redis cache, or build from DB and cache it."""
        key = _cache_key(tenant_id, collection_name)

        # Try cache
        cached = await self._redis.get(key)
        if cached is not None:
            logger.debug("bm25_cache_hit", tenant_id=tenant_id, collection=collection_name)
            data = pickle.loads(cached)
            return data["bm25"], data["metas"]

        # Build from DB
        logger.info("bm25_cache_miss_building", tenant_id=tenant_id, collection=collection_name)
        chunks = await self._load_chunks(tenant_id, collection_name)
        if not chunks:
            return None

        tokenized_corpus = [c["text"].lower().split() for c in chunks]
        bm25 = BM25Okapi(tokenized_corpus)

        # Cache it
        cache_data = pickle.dumps({"bm25": bm25, "metas": chunks})
        await self._redis.set(key, cache_data, ex=CACHE_TTL_SECONDS)

        return bm25, chunks

    async def _load_chunks(
        self, tenant_id: str, collection_name: str
    ) -> list[dict]:
        """Load chunk metadata from PostgreSQL for the given tenant+collection."""
        from models.document import Document

        stmt = (
            select(Chunk)
            .join(Document, Chunk.document_id == Document.id)
            .where(
                Chunk.tenant_id == tenant_id,
                Document.collection_name == collection_name,
                Document.status == "ready",
            )
            .order_by(Chunk.chunk_index)
        )
        result = await self._session.execute(stmt)
        db_chunks = result.scalars().all()

        return [
            {
                "text": c.text,
                "doc_id": str(c.document_id),
                "page_number": c.page_number or 0,
                "chunk_index": c.chunk_index,
                "vector_id": c.vector_id,
            }
            for c in db_chunks
        ]

    @staticmethod
    async def invalidate_cache(
        redis: Redis, tenant_id: str, collection_name: str
    ) -> None:
        """Invalidate the BM25 cache for a tenant+collection."""
        key = _cache_key(tenant_id, collection_name)
        await redis.delete(key)
        logger.info(
            "bm25_cache_invalidated",
            tenant_id=tenant_id,
            collection=collection_name,
        )
