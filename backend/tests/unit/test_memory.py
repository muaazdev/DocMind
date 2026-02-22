"""Unit tests for conversation memory with mocked Redis."""

import json
from unittest.mock import AsyncMock

import pytest

from core.rag.memory import (
    MEMORY_WINDOW,
    TTL_SECONDS,
    _memory_key,
    create_conversation,
    get_memory,
    save_turn,
)


@pytest.fixture
def mock_redis() -> AsyncMock:
    """Mock Redis that behaves like a simple key-value store."""
    store: dict[str, bytes] = {}

    redis = AsyncMock()

    async def mock_get(key: str) -> bytes | None:
        return store.get(key)

    async def mock_set(key: str, value: str | bytes, ex: int | None = None) -> None:
        if isinstance(value, str):
            value = value.encode()
        store[key] = value

    redis.get = AsyncMock(side_effect=mock_get)
    redis.set = AsyncMock(side_effect=mock_set)
    return redis


class TestGetMemory:
    @pytest.mark.asyncio
    async def test_empty_returns_empty_list(self, mock_redis: AsyncMock) -> None:
        result = await get_memory(mock_redis, "t1", "conv1")
        assert result == []

    @pytest.mark.asyncio
    async def test_returns_saved_turns(self, mock_redis: AsyncMock) -> None:
        await save_turn(mock_redis, "t1", "conv1", "hello", "hi there")
        result = await get_memory(mock_redis, "t1", "conv1")

        assert len(result) == 2
        assert result[0] == {"role": "human", "content": "hello"}
        assert result[1] == {"role": "assistant", "content": "hi there"}


class TestSaveTurn:
    @pytest.mark.asyncio
    async def test_appends_turns(self, mock_redis: AsyncMock) -> None:
        await save_turn(mock_redis, "t1", "conv1", "q1", "a1")
        await save_turn(mock_redis, "t1", "conv1", "q2", "a2")

        result = await get_memory(mock_redis, "t1", "conv1")
        assert len(result) == 4
        assert result[2] == {"role": "human", "content": "q2"}
        assert result[3] == {"role": "assistant", "content": "a2"}

    @pytest.mark.asyncio
    async def test_window_caps_at_max_turns(self, mock_redis: AsyncMock) -> None:
        # Save more than MEMORY_WINDOW turns
        for i in range(MEMORY_WINDOW + 5):
            await save_turn(mock_redis, "t1", "conv1", f"q{i}", f"a{i}")

        result = await get_memory(mock_redis, "t1", "conv1")
        # Should have exactly MEMORY_WINDOW turns (2 messages each)
        assert len(result) == MEMORY_WINDOW * 2

    @pytest.mark.asyncio
    async def test_oldest_turns_dropped(self, mock_redis: AsyncMock) -> None:
        for i in range(MEMORY_WINDOW + 3):
            await save_turn(mock_redis, "t1", "conv1", f"q{i}", f"a{i}")

        result = await get_memory(mock_redis, "t1", "conv1")
        # The oldest 3 turns should be dropped, so first message is q3
        assert result[0]["content"] == "q3"

    @pytest.mark.asyncio
    async def test_sets_ttl(self, mock_redis: AsyncMock) -> None:
        await save_turn(mock_redis, "t1", "conv1", "q", "a")

        # Check that set was called with ex=TTL_SECONDS
        call_kwargs = mock_redis.set.call_args
        assert call_kwargs[1].get("ex") == TTL_SECONDS or (
            len(call_kwargs[0]) > 2 and call_kwargs[0][2] == TTL_SECONDS
        )


class TestCreateConversation:
    @pytest.mark.asyncio
    async def test_returns_uuid(self, mock_redis: AsyncMock) -> None:
        conv_id = await create_conversation(mock_redis, "t1")
        # Should be a valid UUID string
        import uuid
        uuid.UUID(conv_id)  # Raises if invalid

    @pytest.mark.asyncio
    async def test_creates_empty_memory(self, mock_redis: AsyncMock) -> None:
        conv_id = await create_conversation(mock_redis, "t1")
        result = await get_memory(mock_redis, "t1", conv_id)
        assert result == []

    @pytest.mark.asyncio
    async def test_unique_ids(self, mock_redis: AsyncMock) -> None:
        id1 = await create_conversation(mock_redis, "t1")
        id2 = await create_conversation(mock_redis, "t1")
        assert id1 != id2


class TestTenantIsolation:
    @pytest.mark.asyncio
    async def test_different_tenants_separate_memory(self, mock_redis: AsyncMock) -> None:
        await save_turn(mock_redis, "tenant-a", "conv1", "secret-a", "reply-a")
        await save_turn(mock_redis, "tenant-b", "conv1", "secret-b", "reply-b")

        mem_a = await get_memory(mock_redis, "tenant-a", "conv1")
        mem_b = await get_memory(mock_redis, "tenant-b", "conv1")

        assert mem_a[0]["content"] == "secret-a"
        assert mem_b[0]["content"] == "secret-b"

    def test_memory_key_includes_tenant(self) -> None:
        key = _memory_key("t1", "conv1")
        assert key == "conv:t1:conv1"

    def test_different_tenants_different_keys(self) -> None:
        key_a = _memory_key("tenant-a", "conv1")
        key_b = _memory_key("tenant-b", "conv1")
        assert key_a != key_b
