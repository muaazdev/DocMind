"""Integration tests for the chat API with SSE streaming."""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient

from tests.conftest import *  # noqa: F401, F403 — import shared fixtures


def _auth_headers(api_key: str) -> dict:
    return {"X-API-Key": api_key}


async def _create_tenant(client: AsyncClient) -> tuple[str, str]:
    resp = await client.post("/v1/auth/tenants", json={"name": "Chat Test Org"})
    data = resp.json()
    return data["tenant_id"], data["api_key"]


def _mock_cohere_response(indices: list[int], scores: list[float]) -> MagicMock:
    results = []
    for idx, score in zip(indices, scores):
        item = MagicMock()
        item.index = idx
        item.relevance_score = score
        results.append(item)
    response = MagicMock()
    response.results = results
    return response


def _parse_sse_events(body: str) -> list[dict]:
    """Parse SSE events from response body."""
    events = []
    for line in body.strip().split("\n"):
        line = line.strip()
        if line.startswith("data: ") and line != "data: [DONE]":
            data = line[6:]
            events.append(json.loads(data))
        elif line == "data: [DONE]":
            events.append({"type": "DONE"})
    return events


class TestChatQuery:
    @pytest.mark.asyncio
    @patch("core.rag.reranker.cohere.AsyncClientV2")
    @patch("core.rag.generator.AsyncOpenAI")
    @patch("core.rag.retriever.embed_texts")
    async def test_streams_sse_events(
        self,
        mock_embed: AsyncMock,
        mock_openai_cls: MagicMock,
        mock_cohere_cls: MagicMock,
        client: AsyncClient,
    ) -> None:
        tenant_id, api_key = await _create_tenant(client)

        # Mock embedding
        mock_embed.return_value = [[0.1, 0.2, 0.3]]

        # Mock vector store to return empty (no docs uploaded)
        with patch("core.rag.engine.hybrid_search") as mock_hybrid:
            mock_hybrid.return_value = []

            # Mock reranker (no results to rerank)
            with patch("core.rag.engine.rerank") as mock_rerank:
                mock_rerank.return_value = []

                # Mock LLM stream
                async def mock_generate(*args, **kwargs):
                    yield "I don't have "
                    yield "enough information."

                with patch("core.rag.engine.generate_stream", side_effect=mock_generate):
                    resp = await client.post(
                        "/v1/chat/query",
                        headers=_auth_headers(api_key),
                        json={"query": "What is DocMind?"},
                    )

        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]

        events = _parse_sse_events(resp.text)
        types = [e["type"] for e in events]

        assert "token" in types
        assert "citations" in types
        assert "done" in types
        assert types[-1] == "DONE"

    @pytest.mark.asyncio
    @patch("core.rag.reranker.cohere.AsyncClientV2")
    @patch("core.rag.generator.AsyncOpenAI")
    @patch("core.rag.retriever.embed_texts")
    async def test_done_event_has_conversation_id(
        self,
        mock_embed: AsyncMock,
        mock_openai_cls: MagicMock,
        mock_cohere_cls: MagicMock,
        client: AsyncClient,
    ) -> None:
        _, api_key = await _create_tenant(client)
        mock_embed.return_value = [[0.1]]

        with patch("core.rag.engine.hybrid_search") as mock_hybrid, \
             patch("core.rag.engine.rerank") as mock_rerank, \
             patch("core.rag.engine.generate_stream") as mock_gen:

            mock_hybrid.return_value = []
            mock_rerank.return_value = []

            async def gen(*a, **k):
                yield "answer"

            mock_gen.side_effect = gen

            resp = await client.post(
                "/v1/chat/query",
                headers=_auth_headers(api_key),
                json={"query": "test"},
            )

        events = _parse_sse_events(resp.text)
        done_event = next(e for e in events if e.get("type") == "done")
        assert "conversation_id" in done_event
        assert "tokens_used" in done_event
        assert "latency_ms" in done_event

    @pytest.mark.asyncio
    @patch("core.rag.reranker.cohere.AsyncClientV2")
    @patch("core.rag.generator.AsyncOpenAI")
    @patch("core.rag.retriever.embed_texts")
    async def test_multi_turn_remembers_context(
        self,
        mock_embed: AsyncMock,
        mock_openai_cls: MagicMock,
        mock_cohere_cls: MagicMock,
        client: AsyncClient,
    ) -> None:
        _, api_key = await _create_tenant(client)
        mock_embed.return_value = [[0.1]]

        call_count = 0

        with patch("core.rag.engine.hybrid_search") as mock_hybrid, \
             patch("core.rag.engine.rerank") as mock_rerank, \
             patch("core.rag.engine.generate_stream") as mock_gen, \
             patch("core.rag.engine.get_memory", wraps=None) as mock_get_mem:

            mock_hybrid.return_value = []
            mock_rerank.return_value = []

            # First call: mock memory returns empty, capture conv_id
            from core.rag import memory as mem_module

            async def gen(*a, **k):
                yield "first answer"

            mock_gen.side_effect = gen

            # Use real memory functions with a real Redis mock
            # Just patch at engine level to verify memory is called
            with patch("core.rag.engine.get_memory") as mock_mem, \
                 patch("core.rag.engine.save_turn") as mock_save, \
                 patch("core.rag.engine.create_conversation") as mock_create:

                mock_mem.return_value = []
                mock_save.return_value = None
                mock_create.return_value = "conv-123"

                # First turn
                resp1 = await client.post(
                    "/v1/chat/query",
                    headers=_auth_headers(api_key),
                    json={"query": "What is AI?"},
                )
                events1 = _parse_sse_events(resp1.text)
                done1 = next(e for e in events1 if e.get("type") == "done")
                conv_id = done1["conversation_id"]

                # Memory should have been saved
                mock_save.assert_called_once()
                save_args = mock_save.call_args
                assert save_args[0][2] == conv_id  # conversation_id
                assert save_args[0][3] == "What is AI?"  # human msg

                # Second turn with same conversation
                mock_gen.side_effect = gen
                mock_mem.return_value = [
                    {"role": "human", "content": "What is AI?"},
                    {"role": "assistant", "content": "first answer"},
                ]
                mock_save.reset_mock()

                resp2 = await client.post(
                    "/v1/chat/query",
                    headers=_auth_headers(api_key),
                    json={"query": "Tell me more", "conversation_id": conv_id},
                )

                # Verify memory was loaded with the conversation_id
                assert mock_mem.call_count == 2  # called for both turns
                # Second call should use the provided conv_id
                second_mem_call = mock_mem.call_args_list[1]
                assert second_mem_call[0][2] == conv_id

    @pytest.mark.asyncio
    async def test_requires_auth(self, client: AsyncClient) -> None:
        resp = await client.post(
            "/v1/chat/query",
            json={"query": "test"},
        )
        assert resp.status_code == 401

    @pytest.mark.asyncio
    async def test_empty_query_rejected(self, client: AsyncClient) -> None:
        _, api_key = await _create_tenant(client)
        resp = await client.post(
            "/v1/chat/query",
            headers=_auth_headers(api_key),
            json={"query": ""},
        )
        assert resp.status_code == 422
