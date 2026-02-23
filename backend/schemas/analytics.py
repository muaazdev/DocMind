"""Pydantic schemas for analytics API."""

from pydantic import BaseModel


class DailyCount(BaseModel):
    """Query count for a single day."""

    date: str
    count: int


class TopDocument(BaseModel):
    """Document ranked by retrieval frequency."""

    doc_id: str
    filename: str
    retrieval_count: int


class UsageResponse(BaseModel):
    """Per-tenant usage analytics response."""

    total_queries: int
    avg_latency_ms: float
    total_tokens_used: int
    queries_per_day: list[DailyCount]
    top_documents: list[TopDocument]
