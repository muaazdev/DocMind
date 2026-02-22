"""Unit tests for hybrid retriever and RRF merge logic."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.rag.retriever import RRF_K, hybrid_search, rrf_merge
from core.vectorstore.base import SearchResult


def _sr(vid: str, score: float = 1.0, text: str = "text") -> SearchResult:
    """Shorthand to create a SearchResult."""
    return SearchResult(
        text=text, doc_id="d1", page_number=1, chunk_index=0,
        score=score, vector_id=vid,
    )


# ── RRF Merge Tests ──────────────────────────────────────────────────


class TestRRFMerge:
    def test_empty_inputs(self) -> None:
        result = rrf_merge([], [])
        assert result == []

    def test_dense_only(self) -> None:
        dense = [_sr("v1"), _sr("v2")]
        result = rrf_merge(dense, [])
        assert len(result) == 2
        assert result[0].vector_id == "v1"

    def test_sparse_only(self) -> None:
        sparse = [_sr("v1"), _sr("v2")]
        result = rrf_merge([], sparse)
        assert len(result) == 2
        assert result[0].vector_id == "v1"

    def test_deduplication(self) -> None:
        """Same chunk in both lists should appear once with higher score."""
        dense = [_sr("v1"), _sr("v2")]
        sparse = [_sr("v1"), _sr("v3")]

        result = rrf_merge(dense, sparse)

        ids = [r.vector_id for r in result]
        assert ids.count("v1") == 1  # Deduplicated
        assert len(result) == 3  # v1, v2, v3

    def test_deduped_item_ranks_higher(self) -> None:
        """A chunk appearing in both lists gets score from both, ranking higher."""
        # v_both is #1 in dense, #1 in sparse
        # v_dense is #2 in dense only
        # v_sparse is #2 in sparse only
        dense = [_sr("v_both"), _sr("v_dense")]
        sparse = [_sr("v_both"), _sr("v_sparse")]

        result = rrf_merge(dense, sparse)

        assert result[0].vector_id == "v_both"
        # v_both score = 1/(61) + 1/(61) = 2/61
        # v_dense score = 1/(62)
        # v_sparse score = 1/(62)
        assert result[0].score > result[1].score

    def test_hand_calculated_scores(self) -> None:
        """Verify RRF scores with hand calculation."""
        dense = [_sr("a"), _sr("b"), _sr("c")]
        sparse = [_sr("b"), _sr("c"), _sr("a")]

        result = rrf_merge(dense, sparse, top_k=3)

        # a: dense rank 0 → 1/61, sparse rank 2 → 1/63 = 0.016393 + 0.015873 = 0.032267
        # b: dense rank 1 → 1/62, sparse rank 0 → 1/61 = 0.016129 + 0.016393 = 0.032522
        # c: dense rank 2 → 1/63, sparse rank 1 → 1/62 = 0.015873 + 0.016129 = 0.032002
        expected_order = ["b", "a", "c"]
        actual_order = [r.vector_id for r in result]
        assert actual_order == expected_order

    def test_respects_top_k(self) -> None:
        dense = [_sr(f"v{i}") for i in range(15)]
        sparse = [_sr(f"v{i+10}") for i in range(15)]

        result = rrf_merge(dense, sparse, top_k=5)
        assert len(result) == 5

    def test_scores_are_rrf_values(self) -> None:
        """RRF scores should be 1/(k+rank) sums, not original scores."""
        dense = [_sr("v1", score=0.99)]
        sparse = []

        result = rrf_merge(dense, sparse)

        expected_score = 1.0 / (RRF_K + 1)
        assert abs(result[0].score - expected_score) < 1e-9

    def test_preserves_metadata(self) -> None:
        dense = [
            SearchResult(
                text="important doc", doc_id="doc-42", page_number=7,
                chunk_index=3, score=0.9, vector_id="v1",
            )
        ]

        result = rrf_merge(dense, [])

        assert result[0].text == "important doc"
        assert result[0].doc_id == "doc-42"
        assert result[0].page_number == 7
        assert result[0].chunk_index == 3


# ── Hybrid Search Tests ──────────────────────────────────────────────


class TestHybridSearch:
    @pytest.mark.asyncio
    @patch("core.rag.retriever.embed_texts")
    async def test_runs_dense_and_sparse_concurrently(
        self, mock_embed: AsyncMock
    ) -> None:
        mock_embed.return_value = [[0.1, 0.2, 0.3]]

        mock_vs = AsyncMock()
        mock_vs.query.return_value = [_sr("v1"), _sr("v2")]

        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(return_value=None)
        mock_redis.set = AsyncMock()

        mock_session = AsyncMock()
        # Return empty chunks from DB (no BM25 results)
        result_mock = MagicMock()
        result_mock.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(return_value=result_mock)

        results = await hybrid_search(
            query_text="test query",
            tenant_id="t1",
            collection_name="default",
            vector_store=mock_vs,
            session=mock_session,
            redis=mock_redis,
            top_k=20,
        )

        # Dense search was called
        mock_vs.query.assert_called_once()
        # Embedding was called
        mock_embed.assert_called_once_with(["test query"])
        # Got results
        assert len(results) == 2

    @pytest.mark.asyncio
    @patch("core.rag.retriever.embed_texts")
    async def test_returns_top_k_merged(self, mock_embed: AsyncMock) -> None:
        mock_embed.return_value = [[0.1]]

        dense_results = [_sr(f"d{i}") for i in range(10)]
        sparse_results = [_sr(f"s{i}") for i in range(10)]

        mock_vs = AsyncMock()
        mock_vs.query.return_value = dense_results

        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(return_value=None)
        mock_redis.set = AsyncMock()

        mock_session = AsyncMock()
        result_mock = MagicMock()
        result_mock.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(return_value=result_mock)

        results = await hybrid_search(
            query_text="test",
            tenant_id="t1",
            collection_name="default",
            vector_store=mock_vs,
            session=mock_session,
            redis=mock_redis,
            top_k=5,
        )

        assert len(results) <= 5
