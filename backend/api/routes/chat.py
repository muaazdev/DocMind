"""Chat API route with Server-Sent Events streaming."""

import json

import structlog
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import get_current_tenant
from config import settings
from core.rag.engine import rag_query
from core.vectorstore.chroma import ChromaVectorStore
from database import get_session
from models.tenant import Tenant
from schemas.chat import ChatRequest

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/v1/chat", tags=["chat"])


async def _get_redis() -> Redis:
    return Redis.from_url(settings.redis_url, decode_responses=False)


@router.post("/query")
async def chat_query(
    request: ChatRequest,
    tenant: Tenant = Depends(get_current_tenant),
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    """Stream a RAG-powered chat response via SSE."""
    redis = await _get_redis()
    vector_store = ChromaVectorStore()

    async def event_stream():
        try:
            async for event in rag_query(
                query_text=request.query,
                tenant_id=str(tenant.id),
                collection_name=request.collection_name,
                conversation_id=request.conversation_id,
                vector_store=vector_store,
                session=session,
                redis=redis,
            ):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
        except Exception:
            logger.exception("chat_query_error", tenant_id=str(tenant.id))
            error_event = {"type": "error", "message": "An error occurred processing your query."}
            yield f"data: {json.dumps(error_event, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
        finally:
            await redis.aclose()

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
