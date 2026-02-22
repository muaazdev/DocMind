"""Pydantic schemas for RAG search results."""

from pydantic import BaseModel


class SearchResultSchema(BaseModel):
    """API-facing search result schema."""

    text: str
    doc_id: str
    page_number: int
    chunk_index: int
    score: float
    vector_id: str
