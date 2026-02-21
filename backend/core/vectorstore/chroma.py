"""ChromaDB vector store implementation."""

import asyncio
from functools import partial

import chromadb
import structlog

from config import settings
from core.vectorstore.base import SearchResult, VectorStoreInterface

logger = structlog.get_logger(__name__)


class ChromaVectorStore(VectorStoreInterface):
    """ChromaDB implementation with tenant-namespaced collections."""

    def __init__(self, client: chromadb.ClientAPI | None = None) -> None:
        if client is not None:
            self._client = client
        else:
            self._client = chromadb.HttpClient(
                host=settings.chroma_host,
                port=settings.chroma_port,
            )

    def _collection_key(self, tenant_id: str, collection_name: str) -> str:
        """Build namespaced collection name: {tenant_id}_{collection_name}."""
        return f"{tenant_id}_{collection_name}"

    def _get_or_create_collection(
        self, tenant_id: str, collection_name: str
    ) -> chromadb.Collection:
        key = self._collection_key(tenant_id, collection_name)
        return self._client.get_or_create_collection(name=key)

    async def upsert(
        self,
        ids: list[str],
        embeddings: list[list[float]],
        texts: list[str],
        metadatas: list[dict],
        tenant_id: str,
        collection_name: str,
    ) -> None:
        """Store vectors with metadata in the tenant's ChromaDB collection."""
        collection = await asyncio.to_thread(
            self._get_or_create_collection, tenant_id, collection_name
        )
        await asyncio.to_thread(
            partial(
                collection.upsert,
                ids=ids,
                embeddings=embeddings,
                documents=texts,
                metadatas=metadatas,
            )
        )
        logger.info(
            "chroma_upsert",
            tenant_id=tenant_id,
            collection=collection_name,
            count=len(ids),
        )

    async def query(
        self,
        embedding: list[float],
        tenant_id: str,
        collection_name: str,
        top_k: int = 20,
    ) -> list[SearchResult]:
        """Query the tenant's ChromaDB collection and return top-K results."""
        collection = await asyncio.to_thread(
            self._get_or_create_collection, tenant_id, collection_name
        )
        raw = await asyncio.to_thread(
            partial(
                collection.query,
                query_embeddings=[embedding],
                n_results=top_k,
                include=["documents", "metadatas", "distances"],
            )
        )

        results: list[SearchResult] = []
        if not raw["ids"] or not raw["ids"][0]:
            return results

        ids = raw["ids"][0]
        documents = raw["documents"][0] if raw["documents"] else [""] * len(ids)
        metadatas = raw["metadatas"][0] if raw["metadatas"] else [{}] * len(ids)
        distances = raw["distances"][0] if raw["distances"] else [0.0] * len(ids)

        for vid, doc, meta, dist in zip(ids, documents, metadatas, distances):
            # ChromaDB returns L2 distance; convert to similarity score
            score = 1.0 / (1.0 + dist)
            results.append(
                SearchResult(
                    text=doc or "",
                    doc_id=meta.get("doc_id", ""),
                    page_number=int(meta.get("page_number", 0)),
                    chunk_index=int(meta.get("chunk_index", 0)),
                    score=score,
                    vector_id=vid,
                )
            )

        logger.info(
            "chroma_query",
            tenant_id=tenant_id,
            collection=collection_name,
            results_count=len(results),
        )
        return results

    async def delete_collection(
        self,
        tenant_id: str,
        collection_name: str,
    ) -> None:
        """Delete an entire tenant collection from ChromaDB."""
        key = self._collection_key(tenant_id, collection_name)
        try:
            await asyncio.to_thread(self._client.delete_collection, name=key)
            logger.info(
                "chroma_collection_deleted",
                tenant_id=tenant_id,
                collection=collection_name,
            )
        except ValueError:
            # Collection doesn't exist, nothing to delete
            logger.warning(
                "chroma_collection_not_found",
                tenant_id=tenant_id,
                collection=collection_name,
            )
