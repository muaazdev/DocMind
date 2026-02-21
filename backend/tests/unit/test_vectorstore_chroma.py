"""Unit tests for ChromaDB vector store with ChromaDB mocked."""

from unittest.mock import MagicMock, patch

import pytest

from core.vectorstore.base import SearchResult
from core.vectorstore.chroma import ChromaVectorStore


@pytest.fixture
def mock_collection() -> MagicMock:
    return MagicMock()


@pytest.fixture
def mock_chroma_client(mock_collection: MagicMock) -> MagicMock:
    client = MagicMock()
    client.get_or_create_collection.return_value = mock_collection
    return client


@pytest.fixture
def store(mock_chroma_client: MagicMock) -> ChromaVectorStore:
    return ChromaVectorStore(client=mock_chroma_client)


class TestCollectionNaming:
    def test_collection_key_format(self, store: ChromaVectorStore) -> None:
        key = store._collection_key("tenant-123", "default")
        assert key == "tenant-123_default"

    def test_different_tenants_different_keys(self, store: ChromaVectorStore) -> None:
        key_a = store._collection_key("tenant-a", "docs")
        key_b = store._collection_key("tenant-b", "docs")
        assert key_a != key_b


class TestUpsert:
    @pytest.mark.asyncio
    async def test_upsert_calls_collection(
        self,
        store: ChromaVectorStore,
        mock_chroma_client: MagicMock,
        mock_collection: MagicMock,
    ) -> None:
        ids = ["v1", "v2"]
        embeddings = [[0.1, 0.2], [0.3, 0.4]]
        texts = ["hello", "world"]
        metadatas = [
            {"doc_id": "d1", "page_number": 1, "chunk_index": 0},
            {"doc_id": "d1", "page_number": 1, "chunk_index": 1},
        ]

        await store.upsert(ids, embeddings, texts, metadatas, "tenant-1", "default")

        mock_chroma_client.get_or_create_collection.assert_called_with(
            name="tenant-1_default"
        )
        mock_collection.upsert.assert_called_once_with(
            ids=ids,
            embeddings=embeddings,
            documents=texts,
            metadatas=metadatas,
        )

    @pytest.mark.asyncio
    async def test_upsert_stores_metadata(
        self,
        store: ChromaVectorStore,
        mock_collection: MagicMock,
    ) -> None:
        metadatas = [
            {
                "doc_id": "doc-abc",
                "page_number": 3,
                "chunk_index": 5,
                "filename": "report.pdf",
            }
        ]

        await store.upsert(
            ["v1"], [[0.1]], ["text"], metadatas, "tenant-1", "default"
        )

        call_kwargs = mock_collection.upsert.call_args
        assert call_kwargs.kwargs["metadatas"] == metadatas


class TestQuery:
    @pytest.mark.asyncio
    async def test_query_returns_search_results(
        self,
        store: ChromaVectorStore,
        mock_collection: MagicMock,
    ) -> None:
        mock_collection.query.return_value = {
            "ids": [["v1", "v2"]],
            "documents": [["hello world", "foo bar"]],
            "metadatas": [
                [
                    {"doc_id": "d1", "page_number": 1, "chunk_index": 0},
                    {"doc_id": "d1", "page_number": 2, "chunk_index": 1},
                ]
            ],
            "distances": [[0.5, 1.0]],
        }

        results = await store.query([0.1, 0.2], "tenant-1", "default", top_k=5)

        assert len(results) == 2
        assert all(isinstance(r, SearchResult) for r in results)
        assert results[0].text == "hello world"
        assert results[0].doc_id == "d1"
        assert results[0].page_number == 1
        assert results[0].score > results[1].score  # Closer distance = higher score

    @pytest.mark.asyncio
    async def test_query_empty_collection(
        self,
        store: ChromaVectorStore,
        mock_collection: MagicMock,
    ) -> None:
        mock_collection.query.return_value = {
            "ids": [[]],
            "documents": [[]],
            "metadatas": [[]],
            "distances": [[]],
        }

        results = await store.query([0.1], "tenant-1", "default")
        assert results == []

    @pytest.mark.asyncio
    async def test_query_uses_correct_collection(
        self,
        store: ChromaVectorStore,
        mock_chroma_client: MagicMock,
        mock_collection: MagicMock,
    ) -> None:
        mock_collection.query.return_value = {
            "ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]],
        }

        await store.query([0.1], "tenant-abc", "my-docs", top_k=10)

        mock_chroma_client.get_or_create_collection.assert_called_with(
            name="tenant-abc_my-docs"
        )

    @pytest.mark.asyncio
    async def test_distance_to_score_conversion(
        self,
        store: ChromaVectorStore,
        mock_collection: MagicMock,
    ) -> None:
        mock_collection.query.return_value = {
            "ids": [["v1"]],
            "documents": [["text"]],
            "metadatas": [[{"doc_id": "d1", "page_number": 1, "chunk_index": 0}]],
            "distances": [[0.0]],  # Zero distance = perfect match
        }

        results = await store.query([0.1], "tenant-1", "default")
        assert results[0].score == 1.0  # 1 / (1 + 0) = 1.0


class TestDeleteCollection:
    @pytest.mark.asyncio
    async def test_delete_calls_client(
        self,
        store: ChromaVectorStore,
        mock_chroma_client: MagicMock,
    ) -> None:
        await store.delete_collection("tenant-1", "default")

        mock_chroma_client.delete_collection.assert_called_once_with(
            name="tenant-1_default"
        )

    @pytest.mark.asyncio
    async def test_delete_nonexistent_collection_no_error(
        self,
        store: ChromaVectorStore,
        mock_chroma_client: MagicMock,
    ) -> None:
        mock_chroma_client.delete_collection.side_effect = ValueError("not found")

        # Should not raise
        await store.delete_collection("tenant-1", "nonexistent")


class TestTenantIsolation:
    @pytest.mark.asyncio
    async def test_different_tenants_use_different_collections(
        self,
        store: ChromaVectorStore,
        mock_chroma_client: MagicMock,
        mock_collection: MagicMock,
    ) -> None:
        mock_collection.query.return_value = {
            "ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]],
        }

        await store.query([0.1], "tenant-a", "default")
        await store.query([0.1], "tenant-b", "default")

        calls = mock_chroma_client.get_or_create_collection.call_args_list
        collection_names = [c.kwargs["name"] for c in calls]
        assert "tenant-a_default" in collection_names
        assert "tenant-b_default" in collection_names
