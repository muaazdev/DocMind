"""RAG engine: orchestrates the full retrieval-augmented generation pipeline."""

import time
import uuid
from collections.abc import AsyncGenerator

import structlog
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.rag.generator import Citation, extract_citations, generate_stream
from core.rag.memory import create_conversation, get_memory, save_turn
from core.rag.reranker import rerank
from core.rag.retriever import hybrid_search
from core.vectorstore.base import SearchResult, VectorStoreInterface
from models.analytics import QueryLog
from models.document import Document

logger = structlog.get_logger(__name__)


async def _get_doc_filenames(
    session: AsyncSession, doc_ids: set[str]
) -> dict[str, str]:
    """Look up filenames for a set of document IDs."""
    if not doc_ids:
        return {}
    uuid_ids = [uuid.UUID(d) for d in doc_ids]
    stmt = select(Document.id, Document.filename).where(Document.id.in_(uuid_ids))
    result = await session.execute(stmt)
    return {str(row.id): row.filename for row in result}


async def rag_query(
    query_text: str,
    tenant_id: str,
    collection_name: str,
    conversation_id: str | None,
    vector_store: VectorStoreInterface,
    session: AsyncSession,
    redis: Redis,
) -> AsyncGenerator[dict, None]:
    """Full RAG pipeline as an async generator of SSE events.

    Flow:
        query → hybrid search → rerank → build prompt → stream LLM
        → extract citations → save memory → log query

    Yields dicts with "type" key: "token", "citations", "done".
    """
    start_time = time.monotonic()

    # 1. Create or load conversation
    if not conversation_id:
        conversation_id = await create_conversation(redis, tenant_id)

    memory = await get_memory(redis, tenant_id, conversation_id)

    # 2. Hybrid search (dense + sparse → RRF)
    search_results = await hybrid_search(
        query_text=query_text,
        tenant_id=tenant_id,
        collection_name=collection_name,
        vector_store=vector_store,
        session=session,
        redis=redis,
        top_k=20,
    )

    # 3. Cohere rerank → top 5
    reranked = await rerank(
        query=query_text,
        results=search_results,
        redis=redis,
        top_n=5,
    )

    # 4. Look up filenames for citations
    doc_ids = {r.doc_id for r in reranked}
    doc_filenames = await _get_doc_filenames(session, doc_ids)

    # 5. Stream LLM response
    full_response = ""
    token_count = 0
    async for token in generate_stream(
        query=query_text,
        results=reranked,
        doc_filenames=doc_filenames,
        memory=memory,
    ):
        full_response += token
        token_count += len(token.split())
        yield {"type": "token", "content": token}

    # 6. Extract citations
    citations = extract_citations(full_response, reranked, doc_filenames)
    citation_dicts = [
        {
            "doc": c.filename,
            "page": c.page_number,
            "excerpt": _get_excerpt(reranked, c, doc_filenames),
            "doc_id": c.doc_id,
            "chunk_index": c.chunk_index,
        }
        for c in citations
    ]
    yield {"type": "citations", "citations": citation_dicts}

    # 7. Save to conversation memory
    await save_turn(redis, tenant_id, conversation_id, query_text, full_response)

    # 8. Log query
    elapsed_ms = int((time.monotonic() - start_time) * 1000)
    retrieved_ids = [uuid.UUID(r.doc_id) for r in reranked if r.doc_id]
    query_log = QueryLog(
        tenant_id=uuid.UUID(tenant_id),
        query_text=query_text,
        retrieved_doc_ids=retrieved_ids,
        tokens_used=token_count,
        latency_ms=elapsed_ms,
    )
    session.add(query_log)
    await session.commit()

    yield {
        "type": "done",
        "conversation_id": conversation_id,
        "tokens_used": token_count,
        "latency_ms": elapsed_ms,
    }


def _get_excerpt(
    results: list[SearchResult], citation: Citation, doc_filenames: dict[str, str]
) -> str:
    """Get a short excerpt from the matching search result."""
    for r in results:
        filename = doc_filenames.get(r.doc_id, r.doc_id)
        if filename == citation.filename and r.page_number == citation.page_number:
            return r.text[:200]
    return ""
