"""Pydantic schemas for document endpoints."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class UploadResponse(BaseModel):
    job_id: str
    document_id: uuid.UUID
    status: str
    filename: str


class JobStatusResponse(BaseModel):
    job_id: str
    document_id: str
    status: str  # processing, ready, failed
    progress: float
    stage: str  # queued, parsing, chunking, embedding, storing, ready, failed
    error: str | None = None


class DocumentResponse(BaseModel):
    document_id: uuid.UUID
    filename: str
    file_type: str
    file_size_bytes: int
    page_count: int | None
    chunk_count: int | None
    status: str
    collection_name: str
    created_at: datetime
    processed_at: datetime | None


class DocumentListResponse(BaseModel):
    documents: list[DocumentResponse]
    total: int
