"""Unit tests for embedder with OpenAI mocked."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from openai import RateLimitError

from core.ingestion.embedder import embed_texts, MAX_BATCH_SIZE


def _make_mock_response(count: int) -> MagicMock:
    """Create a mock OpenAI embeddings response."""
    items = []
    for i in range(count):
        item = MagicMock()
        item.embedding = [0.1 * i] * 10
        items.append(item)
    response = MagicMock()
    response.data = items
    return response


@pytest.fixture
def mock_client() -> AsyncMock:
    client = AsyncMock()
    return client


class TestEmbedTexts:
    @pytest.mark.asyncio
    async def test_empty_list_returns_empty(self, mock_client: AsyncMock) -> None:
        result = await embed_texts([], client=mock_client)
        assert result == []
        mock_client.embeddings.create.assert_not_called()

    @pytest.mark.asyncio
    async def test_single_text_embedded(self, mock_client: AsyncMock) -> None:
        mock_client.embeddings.create.return_value = _make_mock_response(1)

        result = await embed_texts(["hello"], client=mock_client)

        assert len(result) == 1
        assert len(result[0]) == 10
        mock_client.embeddings.create.assert_called_once()

    @pytest.mark.asyncio
    async def test_batch_of_100_in_single_call(self, mock_client: AsyncMock) -> None:
        texts = [f"text {i}" for i in range(100)]
        mock_client.embeddings.create.return_value = _make_mock_response(100)

        result = await embed_texts(texts, client=mock_client)

        assert len(result) == 100
        assert mock_client.embeddings.create.call_count == 1

    @pytest.mark.asyncio
    async def test_150_texts_split_into_two_batches(self, mock_client: AsyncMock) -> None:
        texts = [f"text {i}" for i in range(150)]
        mock_client.embeddings.create.side_effect = [
            _make_mock_response(100),
            _make_mock_response(50),
        ]

        result = await embed_texts(texts, client=mock_client)

        assert len(result) == 150
        assert mock_client.embeddings.create.call_count == 2

    @pytest.mark.asyncio
    async def test_uses_correct_model(self, mock_client: AsyncMock) -> None:
        mock_client.embeddings.create.return_value = _make_mock_response(1)

        await embed_texts(["test"], client=mock_client)

        call_kwargs = mock_client.embeddings.create.call_args
        assert call_kwargs.kwargs["model"] == "text-embedding-3-small"

    @pytest.mark.asyncio
    async def test_retries_on_rate_limit(self, mock_client: AsyncMock) -> None:
        rate_limit_error = RateLimitError(
            message="Rate limit",
            response=MagicMock(status_code=429, headers={}),
            body=None,
        )
        mock_client.embeddings.create.side_effect = [
            rate_limit_error,
            _make_mock_response(1),
        ]

        with patch("core.ingestion.embedder.asyncio.sleep", new_callable=AsyncMock):
            result = await embed_texts(["test"], client=mock_client)

        assert len(result) == 1
        assert mock_client.embeddings.create.call_count == 2

    @pytest.mark.asyncio
    async def test_raises_after_max_retries(self, mock_client: AsyncMock) -> None:
        rate_limit_error = RateLimitError(
            message="Rate limit",
            response=MagicMock(status_code=429, headers={}),
            body=None,
        )
        mock_client.embeddings.create.side_effect = rate_limit_error

        with patch("core.ingestion.embedder.asyncio.sleep", new_callable=AsyncMock):
            with pytest.raises(RateLimitError):
                await embed_texts(["test"], client=mock_client)

        assert mock_client.embeddings.create.call_count == 3
