"""Document upload, status, list, and delete routes."""

import os
import uuid

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import get_current_tenant
from config import settings
from core.ingestion.pipeline import get_job_status, run_ingestion
from core.vectorstore.chroma import ChromaVectorStore
from database import get_session
from models.document import Document
from models.tenant import Tenant
from schemas.documents import (
    DocumentListResponse,
    DocumentResponse,
    JobStatusResponse,
    UploadResponse,
)

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/v1/documents", tags=["documents"])

ALLOWED_TYPES = {"pdf", "docx", "txt", "csv"}
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB

MIME_TO_TYPE = {
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "text/plain": "txt",
    "text/csv": "csv",
    "application/csv": "csv",
    "application/octet-stream": None,  # fallback to extension
}


def _resolve_file_type(filename: str, content_type: str | None) -> str | None:
    """Determine file type from MIME type, falling back to extension."""
    if content_type and content_type in MIME_TO_TYPE:
        result = MIME_TO_TYPE[content_type]
        if result is not None:
            return result

    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext in ALLOWED_TYPES:
        return ext
    return None


async def _get_redis() -> Redis:
    return Redis.from_url(settings.redis_url, decode_responses=True)


@router.post("/upload", response_model=UploadResponse)
async def upload_document(
    file: UploadFile,
    background_tasks: BackgroundTasks,
    tenant: Tenant = Depends(get_current_tenant),
    session: AsyncSession = Depends(get_session),
    collection_name: str = "default",
) -> UploadResponse:
    """Upload a document for async ingestion."""
    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail={"error": {"code": "INVALID_FILE", "message": "Filename is required", "details": {}}},
        )

    file_type = _resolve_file_type(file.filename, file.content_type)
    if file_type is None or file_type not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=400,
            detail={
                "error": {
                    "code": "UNSUPPORTED_FILE_TYPE",
                    "message": f"Unsupported file type. Allowed: {', '.join(ALLOWED_TYPES)}",
                    "details": {},
                }
            },
        )

    file_bytes = await file.read()
    file_size = len(file_bytes)

    if file_size > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=400,
            detail={
                "error": {
                    "code": "FILE_TOO_LARGE",
                    "message": f"File exceeds maximum size of {MAX_FILE_SIZE // (1024 * 1024)}MB",
                    "details": {},
                }
            },
        )

    if file_size == 0:
        raise HTTPException(
            status_code=400,
            detail={"error": {"code": "EMPTY_FILE", "message": "File is empty", "details": {}}},
        )

    # Create document record
    document_id = uuid.uuid4()
    job_id = str(uuid.uuid4())
    storage_path = f"uploads/{tenant.id}/{document_id}/{file.filename}"

    doc = Document(
        id=document_id,
        tenant_id=tenant.id,
        collection_name=collection_name,
        filename=file.filename,
        file_type=file_type,
        file_size_bytes=file_size,
        status="processing",
        storage_path=storage_path,
    )
    session.add(doc)
    await session.commit()

    # Save file to disk
    os.makedirs(os.path.dirname(storage_path), exist_ok=True)
    with open(storage_path, "wb") as f:
        f.write(file_bytes)

    # Set initial job status in Redis
    redis = await _get_redis()
    from core.ingestion.pipeline import _update_job_status

    await _update_job_status(redis, job_id, str(document_id), str(tenant.id), "queued")
    await redis.aclose()

    # Fire background task
    background_tasks.add_task(
        _run_ingestion_task,
        document_id=document_id,
        tenant_id=tenant.id,
        job_id=job_id,
        file_bytes=file_bytes,
        filename=file.filename,
        file_type=file_type,
        collection_name=collection_name,
    )

    logger.info(
        "document_upload_accepted",
        document_id=str(document_id),
        job_id=job_id,
        filename=file.filename,
    )

    return UploadResponse(
        job_id=job_id,
        document_id=document_id,
        status="processing",
        filename=file.filename,
    )


async def _run_ingestion_task(
    document_id: uuid.UUID,
    tenant_id: uuid.UUID,
    job_id: str,
    file_bytes: bytes,
    filename: str,
    file_type: str,
    collection_name: str,
) -> None:
    """Background task wrapper that creates its own session and Redis connection."""
    from database import async_session_factory

    redis = await _get_redis()
    async with async_session_factory() as session:
        await run_ingestion(
            document_id=document_id,
            tenant_id=tenant_id,
            job_id=job_id,
            file_bytes=file_bytes,
            filename=filename,
            file_type=file_type,
            collection_name=collection_name,
            session=session,
            redis=redis,
        )
    await redis.aclose()


@router.get("/status/{job_id}", response_model=JobStatusResponse)
async def get_document_status(
    job_id: str,
    tenant: Tenant = Depends(get_current_tenant),
) -> JobStatusResponse:
    """Poll ingestion job status."""
    redis = await _get_redis()
    status = await get_job_status(redis, job_id)
    await redis.aclose()

    if status is None:
        raise HTTPException(
            status_code=404,
            detail={"error": {"code": "JOB_NOT_FOUND", "message": f"Job {job_id} not found", "details": {}}},
        )

    # Verify tenant owns this job
    if status.get("tenant_id") != str(tenant.id):
        raise HTTPException(
            status_code=404,
            detail={"error": {"code": "JOB_NOT_FOUND", "message": f"Job {job_id} not found", "details": {}}},
        )

    return JobStatusResponse(**status)


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    tenant: Tenant = Depends(get_current_tenant),
    session: AsyncSession = Depends(get_session),
    collection_name: str | None = None,
    page: int = 1,
    limit: int = 20,
) -> DocumentListResponse:
    """List tenant's documents with pagination."""
    query = select(Document).where(Document.tenant_id == tenant.id)
    count_query = select(func.count()).select_from(Document).where(Document.tenant_id == tenant.id)

    if collection_name:
        query = query.where(Document.collection_name == collection_name)
        count_query = count_query.where(Document.collection_name == collection_name)

    query = query.order_by(Document.created_at.desc())
    query = query.offset((page - 1) * limit).limit(limit)

    result = await session.execute(query)
    documents = result.scalars().all()

    count_result = await session.execute(count_query)
    total = count_result.scalar() or 0

    return DocumentListResponse(
        documents=[
            DocumentResponse(
                document_id=doc.id,
                filename=doc.filename,
                file_type=doc.file_type,
                file_size_bytes=doc.file_size_bytes,
                page_count=doc.page_count,
                chunk_count=doc.chunk_count,
                status=doc.status,
                collection_name=doc.collection_name,
                created_at=doc.created_at,
                processed_at=doc.processed_at,
            )
            for doc in documents
        ],
        total=total,
    )


@router.delete("/{document_id}", status_code=204)
async def delete_document(
    document_id: uuid.UUID,
    tenant: Tenant = Depends(get_current_tenant),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Delete a document: remove from vector store and DB."""
    doc = await session.get(Document, document_id)

    if doc is None or doc.tenant_id != tenant.id:
        raise HTTPException(
            status_code=404,
            detail={
                "error": {
                    "code": "DOCUMENT_NOT_FOUND",
                    "message": f"Document {document_id} not found",
                    "details": {},
                }
            },
        )

    # Remove from vector store
    vector_store = ChromaVectorStore()
    await vector_store.delete_collection(str(tenant.id), doc.collection_name)

    # Remove from DB (cascades to chunks)
    await session.delete(doc)
    await session.commit()

    logger.info(
        "document_deleted",
        document_id=str(document_id),
        tenant_id=str(tenant.id),
    )
