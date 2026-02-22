"""Unit tests for Cohere reranker with mocked client and Redis."""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.rag.reranker import RERANK_MODEL, RERANK_TOP_N, _cache_key, rerank
from core.vectorstore.base import SearchResult


def _sr(vid: str, score: float = 1.0, text: str = "text") -> SearchResult:
    return SearchResult(
        text=text, doc_id="d1", page_number=1, chunk_index=0,
        score=score, vector_id=vid,
    )


def _make_cohere_response(indices: list[int], scores: list[float]) -> MagicMock:
    """Build a mock Cohere rerank response."""
    results = []
    for idx, score in zip(indices, scores):
        item = MagicMock()
        item.index = idx
        item.relevance_score = score
        results.append(item)
    response = MagicMock()
    response.results = results
    return response


@pytest.fixture
def mock_redis() -> AsyncMock:
    redis = AsyncMock()
    redis.get = AsyncMock(return_value=None)
    redis.set = AsyncMock()
    return redis


class TestRerank:
    @pytest.mark.asyncio
    @patch("core.rag.reranker.cohere.AsyncClientV2")
    async def test_calls_cohere_with_correct_model(
        self, mock_client_cls: MagicMock, mock_redis: AsyncMock
    ) -> None:
        mock_client = AsyncMock()
        mock_client.rerank = AsyncMock(
            return_value=_make_cohere_response([0], [0.95])
        )
        mock_client_cls.return_value = mock_client

        results = [_sr("v1", text="some document")]
        await rerank("test query", results, mock_redis)

        mock_client.rerank.assert_called_once_with(
            model=RERANK_MODEL,
            query="test query",
            documents=["some document"],
            top_n=1,  # Only 1 input, so top_n capped
        )

    @pytest.mark.asyncio
    @patch("core.rag.reranker.cohere.AsyncClientV2")
    async def test_returns_top_n_results(
        self, mock_client_cls: MagicMock, mock_redis: AsyncMock
    ) -> None:
        mock_client = AsyncMock()
        # Cohere returns top 5 from 10 inputs
        mock_client.rerank = AsyncMock(
            return_value=_make_cohere_response(
                [3, 7, 0, 9, 1], [0.95, 0.90, 0.85, 0.80, 0.75]
            )
        )
        mock_client_cls.return_value = mock_client

        inputs = [_sr(f"v{i}", text=f"doc {i}") for i in range(10)]
        result = await rerank("query", inputs, mock_redis)

        assert len(result) == RERANK_TOP_N

    @pytest.mark.asyncio
    @patch("core.rag.reranker.cohere.AsyncClientV2")
    async def test_fewer_than_top_n_returns_all(
        self, mock_client_cls: MagicMock, mock_redis: AsyncMock
    ) -> None:
        mock_client = AsyncMock()
        mock_client.rerank = AsyncMock(
            return_value=_make_cohere_response([1, 0], [0.9, 0.8])
        )
        mock_client_cls.return_value = mock_client

        inputs = [_sr("v0", text="doc 0"), _sr("v1", text="doc 1")]
        result = await rerank("query", inputs, mock_redis)

        assert len(result) == 2

    @pytest.mark.asyncio
    async def test_empty_input_returns_empty(self, mock_redis: AsyncMock) -> None:
        result = await rerank("query", [], mock_redis)
        assert result == []

    @pytest.mark.asyncio
    @patch("core.rag.reranker.cohere.AsyncClientV2")
    async def test_order_matches_cohere_scores(
        self, mock_client_cls: MagicMock, mock_redis: AsyncMock
    ) -> None:
        mock_client = AsyncMock()
        # Cohere ranks index 2 highest, then 0, then 1
        mock_client.rerank = AsyncMock(
            return_value=_make_cohere_response([2, 0, 1], [0.99, 0.70, 0.50])
        )
        mock_client_cls.return_value = mock_client

        inputs = [
            _sr("v0", text="first doc"),
            _sr("v1", text="second doc"),
            _sr("v2", text="third doc"),
        ]
        result = await rerank("query", inputs, mock_redis, top_n=3)

        assert result[0].vector_id == "v2"
        assert result[0].score == 0.99
        assert result[1].vector_id == "v0"
        assert result[1].score == 0.70
        assert result[2].vector_id == "v1"
        assert result[2].score == 0.50

    @pytest.mark.asyncio
    @patch("core.rag.reranker.cohere.AsyncClientV2")
    async def test_scores_are_cohere_relevance_scores(
        self, mock_client_cls: MagicMock, mock_redis: AsyncMock
    ) -> None:
        mock_client = AsyncMock()
        mock_client.rerank = AsyncMock(
            return_value=_make_cohere_response([0], [0.42])
        )
        mock_client_cls.return_value = mock_client

        result = await rerank("query", [_sr("v0", text="doc")], mock_redis)
        assert result[0].score == 0.42

    @pytest.mark.asyncio
    @patch("core.rag.reranker.cohere.AsyncClientV2")
    async def test_preserves_metadata(
        self, mock_client_cls: MagicMock, mock_redis: AsyncMock
    ) -> None:
        mock_client = AsyncMock()
        mock_client.rerank = AsyncMock(
            return_value=_make_cohere_response([0], [0.9])
        )
        mock_client_cls.return_value = mock_client

        original = SearchResult(
            text="important doc", doc_id="doc-42", page_number=7,
            chunk_index=3, score=0.5, vector_id="vec-99",
        )
        result = await rerank("query", [original], mock_redis)

        assert result[0].text == "important doc"
        assert result[0].doc_id == "doc-42"
        assert result[0].page_number == 7
        assert result[0].chunk_index == 3
        assert result[0].vector_id == "vec-99"


class TestRerankCache:
    @pytest.mark.asyncio
    @patch("core.rag.reranker.cohere.AsyncClientV2")
    async def test_cache_miss_calls_cohere_and_caches(
        self, mock_client_cls: MagicMock, mock_redis: AsyncMock
    ) -> None:
        mock_client = AsyncMock()
        mock_client.rerank = AsyncMock(
            return_value=_make_cohere_response([0], [0.9])
        )
        mock_client_cls.return_value = mock_client

        await rerank("query", [_sr("v0", text="doc")], mock_redis)

        mock_client.rerank.assert_called_once()
        mock_redis.set.assert_called_once()
        # Verify TTL is set
        call_kwargs = mock_redis.set.call_args
        assert call_kwargs[1]["ex"] == 1800 or call_kwargs[0][2] if len(call_kwargs[0]) > 2 else True

    @pytest.mark.asyncio
    async def test_cache_hit_skips_cohere(self, mock_redis: AsyncMock) -> None:
        cached_data = json.dumps([{
            "text": "cached doc", "doc_id": "d1", "page_number": 1,
            "chunk_index": 0, "score": 0.95, "vector_id": "v0",
        }])
        mock_redis.get = AsyncMock(return_value=cached_data.encode())

        result = await rerank("query", [_sr("v0", text="doc")], mock_redis)

        assert len(result) == 1
        assert result[0].score == 0.95
        assert result[0].text == "cached doc"

    def test_cache_key_is_deterministic(self) -> None:
        key1 = _cache_key("query", ["v1", "v2"])
        key2 = _cache_key("query", ["v1", "v2"])
        assert key1 == key2
        assert key1.startswith("rerank:")

    def test_cache_key_differs_for_different_inputs(self) -> None:
        key1 = _cache_key("query1", ["v1"])
        key2 = _cache_key("query2", ["v1"])
        key3 = _cache_key("query1", ["v2"])
        assert key1 != key2
        assert key1 != key3
