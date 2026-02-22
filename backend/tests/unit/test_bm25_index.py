"""Unit tests for BM25 sparse retriever with mocked DB + Redis."""

import pickle
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from rank_bm25 import BM25Okapi

from core.rag.bm25_index import BM25Index, _cache_key
from core.vectorstore.base import SearchResult


def _make_chunk_model(text: str, doc_id: str, page: int, idx: int, vid: str) -> MagicMock:
    """Create a mock Chunk ORM object."""
    chunk = MagicMock()
    chunk.text = text
    chunk.document_id = doc_id
    chunk.page_number = page
    chunk.chunk_index = idx
    chunk.vector_id = vid
    return chunk


@pytest.fixture
def mock_redis() -> AsyncMock:
    redis = AsyncMock()
    redis.get = AsyncMock(return_value=None)  # Default: cache miss
    redis.set = AsyncMock()
    redis.delete = AsyncMock()
    return redis


@pytest.fixture
def mock_session() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def bm25_index(mock_redis: AsyncMock, mock_session: AsyncMock) -> BM25Index:
    return BM25Index(redis=mock_redis, session=mock_session)


def _setup_db_chunks(mock_session: AsyncMock, chunks: list[MagicMock]) -> None:
    """Configure mock session to return chunks from execute."""
    result = MagicMock()
    result.scalars.return_value.all.return_value = chunks
    mock_session.execute = AsyncMock(return_value=result)


class TestBM25Query:
    @pytest.mark.asyncio
    async def test_returns_ranked_results(
        self, bm25_index: BM25Index, mock_session: AsyncMock
    ) -> None:
        chunks = [
            _make_chunk_model("machine learning algorithms", "d1", 1, 0, "v1"),
            _make_chunk_model("deep learning neural networks", "d1", 2, 1, "v2"),
            _make_chunk_model("cooking recipes for dinner", "d1", 3, 2, "v3"),
        ]
        _setup_db_chunks(mock_session, chunks)

        results = await bm25_index.query("machine learning", "t1", "default")

        assert len(results) > 0
        assert all(isinstance(r, SearchResult) for r in results)
        # "machine learning algorithms" should rank highest
        assert results[0].vector_id == "v1"

    @pytest.mark.asyncio
    async def test_scores_are_positive(
        self, bm25_index: BM25Index, mock_session: AsyncMock
    ) -> None:
        chunks = [
            _make_chunk_model("python programming language", "d1", 1, 0, "v1"),
            _make_chunk_model("java enterprise applications", "d1", 2, 1, "v2"),
        ]
        _setup_db_chunks(mock_session, chunks)

        results = await bm25_index.query("python", "t1", "default")

        for r in results:
            assert r.score > 0

    @pytest.mark.asyncio
    async def test_empty_collection_returns_empty(
        self, bm25_index: BM25Index, mock_session: AsyncMock
    ) -> None:
        _setup_db_chunks(mock_session, [])

        results = await bm25_index.query("anything", "t1", "default")
        assert results == []

    @pytest.mark.asyncio
    async def test_respects_top_k(
        self, bm25_index: BM25Index, mock_session: AsyncMock
    ) -> None:
        chunks = [
            _make_chunk_model(f"document about topic {i}", "d1", i, i, f"v{i}")
            for i in range(10)
        ]
        _setup_db_chunks(mock_session, chunks)

        results = await bm25_index.query("document topic", "t1", "default", top_k=3)

        assert len(results) <= 3

    @pytest.mark.asyncio
    async def test_results_contain_metadata(
        self, bm25_index: BM25Index, mock_session: AsyncMock
    ) -> None:
        # BM25 needs 3+ docs so IDF is non-zero for minority terms
        chunks = [
            _make_chunk_model("unique document metadata test", "doc-abc", 5, 2, "vec-123"),
            _make_chunk_model("cooking recipes for dinner tonight", "doc-xyz", 1, 0, "vec-456"),
            _make_chunk_model("sports football basketball games", "doc-999", 2, 1, "vec-789"),
        ]
        _setup_db_chunks(mock_session, chunks)

        results = await bm25_index.query("unique metadata", "t1", "default")

        assert len(results) > 0
        assert results[0].doc_id == "doc-abc"
        assert results[0].page_number == 5
        assert results[0].chunk_index == 2
        assert results[0].vector_id == "vec-123"


class TestBM25Cache:
    @pytest.mark.asyncio
    async def test_cache_miss_builds_from_db(
        self, bm25_index: BM25Index, mock_redis: AsyncMock, mock_session: AsyncMock
    ) -> None:
        chunks = [
            _make_chunk_model("some text", "d1", 1, 0, "v1"),
        ]
        _setup_db_chunks(mock_session, chunks)

        await bm25_index.query("text", "t1", "default")

        # Should have written to cache
        mock_redis.set.assert_called_once()
        call_args = mock_redis.set.call_args
        assert call_args[0][0] == "bm25:t1:default"

    @pytest.mark.asyncio
    async def test_cache_hit_skips_db(
        self, bm25_index: BM25Index, mock_redis: AsyncMock, mock_session: AsyncMock
    ) -> None:
        # Pre-populate cache with 3+ docs for BM25 IDF to work
        metas = [
            {"text": "cached unique searchable text", "doc_id": "d1", "page_number": 1, "chunk_index": 0, "vector_id": "v1"},
            {"text": "cooking dinner recipes tonight", "doc_id": "d2", "page_number": 1, "chunk_index": 0, "vector_id": "v2"},
            {"text": "sports basketball football games", "doc_id": "d3", "page_number": 1, "chunk_index": 0, "vector_id": "v3"},
        ]
        tokenized = [m["text"].lower().split() for m in metas]
        bm25 = BM25Okapi(tokenized)
        cache_data = pickle.dumps({"bm25": bm25, "metas": metas})
        mock_redis.get = AsyncMock(return_value=cache_data)

        results = await bm25_index.query("cached searchable", "t1", "default")

        # DB should NOT be called
        mock_session.execute.assert_not_called()
        assert len(results) > 0

    @pytest.mark.asyncio
    async def test_cache_key_includes_tenant_and_collection(self) -> None:
        key = _cache_key("tenant-abc", "my-docs")
        assert key == "bm25:tenant-abc:my-docs"


class TestCacheInvalidation:
    @pytest.mark.asyncio
    async def test_invalidate_deletes_cache_key(self, mock_redis: AsyncMock) -> None:
        await BM25Index.invalidate_cache(mock_redis, "t1", "default")

        mock_redis.delete.assert_called_once_with("bm25:t1:default")
