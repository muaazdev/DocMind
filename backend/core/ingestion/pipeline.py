"""Ingestion pipeline: parse → chunk → embed → store, with Redis job tracking."""

import json
import uuid
from datetime import datetime, timezone

import structlog
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from core.ingestion.chunker import chunk_pages
from core.ingestion.embedder import embed_texts
from core.ingestion.parsers import ParseError, parse_csv, parse_docx, parse_pdf, parse_txt
from core.vectorstore.chroma import ChromaVectorStore
from models.document import Chunk as ChunkModel
from models.document import Document

logger = structlog.get_logger(__name__)

JOB_TTL_SECONDS = 86400  # 24 hours

PARSERS = {
    "pdf": parse_pdf,
    "docx": parse_docx,
    "txt": parse_txt,
    "csv": parse_csv,
}

STAGES = {
    "queued": 0.0,
    "parsing": 0.1,
    "chunking": 0.3,
    "embedding": 0.6,
    "storing": 0.9,
    "ready": 1.0,
    "failed": 0.0,
}


async def _update_job_status(
    redis: Redis,
    job_id: str,
    document_id: str,
    tenant_id: str,
    stage: str,
    status: str = "processing",
    error: str | None = None,
) -> None:
    """Write job status to Redis."""
    data = {
        "job_id": job_id,
        "tenant_id": tenant_id,
        "document_id": document_id,
        "status": status,
        "progress": STAGES.get(stage, 0.0),
        "stage": stage,
        "error": error,
    }
    await redis.set(f"job:{job_id}", json.dumps(data), ex=JOB_TTL_SECONDS)


async def get_job_status(redis: Redis, job_id: str) -> dict | None:
    """Read job status from Redis."""
    raw = await redis.get(f"job:{job_id}")
    if raw is None:
        return None
    return json.loads(raw)


async def run_ingestion(
    document_id: uuid.UUID,
    tenant_id: uuid.UUID,
    job_id: str,
    file_bytes: bytes,
    filename: str,
    file_type: str,
    collection_name: str,
    session: AsyncSession,
    redis: Redis,
) -> None:
    """Run the full ingestion pipeline for a document.

    Stages: parsing → chunking → embedding → storing → ready
    Updates Redis job status at each stage.
    """
    doc_id_str = str(document_id)
    tenant_id_str = str(tenant_id)

    try:
        # 1. Parse
        await _update_job_status(redis, job_id, doc_id_str, tenant_id_str, "parsing")
        logger.info("ingestion_parsing", document_id=doc_id_str, file_type=file_type)

        parser = PARSERS.get(file_type)
        if parser is None:
            raise ParseError(filename, f"Unsupported file type: {file_type}")

        pages = parser(file_bytes, filename)
        page_count = len(pages)

        # 2. Chunk
        await _update_job_status(redis, job_id, doc_id_str, tenant_id_str, "chunking")
        logger.info("ingestion_chunking", document_id=doc_id_str, page_count=page_count)

        chunks = chunk_pages(pages, doc_id_str, tenant_id_str)

        # 3. Embed
        await _update_job_status(redis, job_id, doc_id_str, tenant_id_str, "embedding")
        logger.info("ingestion_embedding", document_id=doc_id_str, chunk_count=len(chunks))

        texts = [c.text for c in chunks]
        embeddings = await embed_texts(texts)

        # 4. Store in vector DB + PostgreSQL
        await _update_job_status(redis, job_id, doc_id_str, tenant_id_str, "storing")
        logger.info("ingestion_storing", document_id=doc_id_str)

        vector_store = ChromaVectorStore()
        vector_ids = [str(uuid.uuid4()) for _ in chunks]

        metadatas = [
            {
                "doc_id": doc_id_str,
                "page_number": c.page_number,
                "chunk_index": c.chunk_index,
                "filename": filename,
            }
            for c in chunks
        ]

        await vector_store.upsert(
            ids=vector_ids,
            embeddings=embeddings,
            texts=texts,
            metadatas=metadatas,
            tenant_id=tenant_id_str,
            collection_name=collection_name,
        )

        # Store chunk records in PostgreSQL
        for i, chunk in enumerate(chunks):
            chunk_model = ChunkModel(
                document_id=document_id,
                tenant_id=tenant_id,
                chunk_index=chunk.chunk_index,
                page_number=chunk.page_number,
                text=chunk.text,
                token_count=chunk.token_count,
                vector_id=vector_ids[i],
            )
            session.add(chunk_model)

        # Update document record
        doc = await session.get(Document, document_id)
        if doc:
            doc.page_count = page_count
            doc.chunk_count = len(chunks)
            doc.status = "ready"
            doc.processed_at = datetime.now(timezone.utc)

        await session.commit()

        # 5. Done
        await _update_job_status(
            redis, job_id, doc_id_str, tenant_id_str, "ready", status="ready"
        )
        logger.info(
            "ingestion_completed",
            document_id=doc_id_str,
            page_count=page_count,
            chunk_count=len(chunks),
        )

    except Exception as exc:
        logger.error(
            "ingestion_failed",
            document_id=doc_id_str,
            error=str(exc),
        )
        await _update_job_status(
            redis, job_id, doc_id_str, tenant_id_str, "failed",
            status="failed", error=str(exc),
        )

        # Update document status in DB
        try:
            doc = await session.get(Document, document_id)
            if doc:
                doc.status = "failed"
                doc.error_message = str(exc)
            await session.commit()
        except Exception:
            logger.error("ingestion_db_update_failed", document_id=doc_id_str)
