"""Analytics API routes."""

import uuid
from datetime import datetime, timedelta, timezone

import structlog
from fastapi import APIRouter, Depends, Query
from sqlalchemy import cast, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import get_current_tenant
from database import get_session
from models.analytics import QueryLog
from models.document import Document
from models.tenant import Tenant
from schemas.analytics import DailyCount, TopDocument, UsageResponse

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/v1/analytics", tags=["analytics"])


@router.get("/usage", response_model=UsageResponse)
async def get_usage(
    days: int = Query(default=30, ge=1, le=365),
    tenant: Tenant = Depends(get_current_tenant),
    session: AsyncSession = Depends(get_session),
) -> UsageResponse:
    """Return per-tenant usage analytics for the last N days."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    tenant_id = tenant.id

    # ── Aggregate metrics ──────────────────────────────────────────────
    agg_result = await session.execute(
        text("""
            SELECT
                COUNT(*)            AS total_queries,
                COALESCE(AVG(latency_ms), 0)  AS avg_latency_ms,
                COALESCE(SUM(tokens_used), 0) AS total_tokens_used
            FROM querylog
            WHERE tenant_id = :tenant_id
              AND created_at >= :cutoff
        """),
        {"tenant_id": str(tenant_id), "cutoff": cutoff},
    )
    agg = agg_result.mappings().one()
    total_queries = int(agg["total_queries"])
    avg_latency_ms = float(agg["avg_latency_ms"])
    total_tokens_used = int(agg["total_tokens_used"])

    # ── Queries per day ────────────────────────────────────────────────
    daily_result = await session.execute(
        text("""
            SELECT
                DATE(created_at AT TIME ZONE 'UTC') AS date,
                COUNT(*) AS count
            FROM querylog
            WHERE tenant_id = :tenant_id
              AND created_at >= :cutoff
            GROUP BY DATE(created_at AT TIME ZONE 'UTC')
            ORDER BY date ASC
        """),
        {"tenant_id": str(tenant_id), "cutoff": cutoff},
    )
    queries_per_day = [
        DailyCount(date=str(row["date"]), count=int(row["count"]))
        for row in daily_result.mappings().all()
    ]

    # ── Top documents by retrieval frequency ──────────────────────────
    top_docs_result = await session.execute(
        text("""
            SELECT
                d.id::text  AS doc_id,
                d.filename,
                COUNT(*)    AS retrieval_count
            FROM querylog q
            CROSS JOIN UNNEST(q.retrieved_doc_ids) AS doc_id
            JOIN document d ON d.id = doc_id
            WHERE q.tenant_id = :tenant_id
              AND q.created_at >= :cutoff
            GROUP BY d.id, d.filename
            ORDER BY retrieval_count DESC
            LIMIT 5
        """),
        {"tenant_id": str(tenant_id), "cutoff": cutoff},
    )
    top_documents = [
        TopDocument(
            doc_id=str(row["doc_id"]),
            filename=row["filename"],
            retrieval_count=int(row["retrieval_count"]),
        )
        for row in top_docs_result.mappings().all()
    ]

    logger.info(
        "analytics_usage",
        tenant_id=str(tenant_id),
        days=days,
        total_queries=total_queries,
    )

    return UsageResponse(
        total_queries=total_queries,
        avg_latency_ms=avg_latency_ms,
        total_tokens_used=total_tokens_used,
        queries_per_day=queries_per_day,
        top_documents=top_documents,
    )
