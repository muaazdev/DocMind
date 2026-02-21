"""Abstract vector store interface."""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class SearchResult:
    """A single result from a vector store query."""

    text: str
    doc_id: str
    page_number: int
    chunk_index: int
    score: float
    vector_id: str


class VectorStoreInterface(ABC):
    """Abstract interface for vector store implementations."""

    @abstractmethod
    async def upsert(
        self,
        ids: list[str],
        embeddings: list[list[float]],
        texts: list[str],
        metadatas: list[dict],
        tenant_id: str,
        collection_name: str,
    ) -> None:
        """Store vectors with metadata in the tenant's collection."""
        ...

    @abstractmethod
    async def query(
        self,
        embedding: list[float],
        tenant_id: str,
        collection_name: str,
        top_k: int = 20,
    ) -> list[SearchResult]:
        """Query the tenant's collection and return top-K results."""
        ...

    @abstractmethod
    async def delete_collection(
        self,
        tenant_id: str,
        collection_name: str,
    ) -> None:
        """Delete an entire tenant collection."""
        ...
