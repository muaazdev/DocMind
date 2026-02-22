"""Pydantic schemas for chat API."""

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    """Request body for chat query."""

    query: str = Field(..., min_length=1, max_length=2000)
    collection_name: str = Field(default="default", max_length=255)
    conversation_id: str | None = Field(default=None)


class CitationItem(BaseModel):
    """Single citation in SSE citations event."""

    doc: str
    page: int
    excerpt: str
    doc_id: str
    chunk_index: int
