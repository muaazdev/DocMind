"""Unit tests for LLM generator with mocked OpenAI client."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.rag.generator import (
    Citation,
    build_context_block,
    build_history_block,
    extract_citations,
    generate_stream,
)
from core.vectorstore.base import SearchResult


def _sr(vid: str, doc_id: str = "d1", page: int = 1, text: str = "text") -> SearchResult:
    return SearchResult(
        text=text, doc_id=doc_id, page_number=page, chunk_index=0,
        score=0.9, vector_id=vid,
    )


class TestBuildContextBlock:
    def test_includes_source_labels(self) -> None:
        results = [_sr("v1", doc_id="doc1", page=3, text="some content")]
        filenames = {"doc1": "report.pdf"}

        block = build_context_block(results, filenames)

        assert "[SOURCE: report.pdf, page 3]" in block
        assert "some content" in block

    def test_multiple_results_separated(self) -> None:
        results = [
            _sr("v1", doc_id="d1", page=1, text="first"),
            _sr("v2", doc_id="d2", page=2, text="second"),
        ]
        filenames = {"d1": "a.pdf", "d2": "b.pdf"}

        block = build_context_block(results, filenames)

        assert "---" in block
        assert "first" in block
        assert "second" in block

    def test_fallback_to_doc_id_if_no_filename(self) -> None:
        results = [_sr("v1", doc_id="doc-xyz", page=1)]
        filenames: dict[str, str] = {}

        block = build_context_block(results, filenames)

        assert "[SOURCE: doc-xyz, page 1]" in block


class TestBuildHistoryBlock:
    def test_empty_memory(self) -> None:
        result = build_history_block([])
        assert "No previous conversation" in result

    def test_formats_turns(self) -> None:
        memory = [
            {"role": "human", "content": "What is AI?"},
            {"role": "assistant", "content": "AI is artificial intelligence."},
        ]
        result = build_history_block(memory)

        assert "User: What is AI?" in result
        assert "Assistant: AI is artificial intelligence." in result


class TestExtractCitations:
    def test_extracts_single_citation(self) -> None:
        text = "According to [SOURCE: report.pdf, page 5], the answer is yes."
        results = [_sr("v1", doc_id="d1", page=5)]
        filenames = {"d1": "report.pdf"}

        citations = extract_citations(text, results, filenames)

        assert len(citations) == 1
        assert citations[0].filename == "report.pdf"
        assert citations[0].page_number == 5
        assert citations[0].doc_id == "d1"

    def test_extracts_multiple_citations(self) -> None:
        text = (
            "See [SOURCE: a.pdf, page 1] and [SOURCE: b.pdf, page 3] for details."
        )
        results = [
            _sr("v1", doc_id="d1", page=1),
            _sr("v2", doc_id="d2", page=3),
        ]
        filenames = {"d1": "a.pdf", "d2": "b.pdf"}

        citations = extract_citations(text, results, filenames)

        assert len(citations) == 2

    def test_deduplicates_citations(self) -> None:
        text = (
            "[SOURCE: a.pdf, page 1] says X. "
            "Also [SOURCE: a.pdf, page 1] confirms it."
        )
        results = [_sr("v1", doc_id="d1", page=1)]
        filenames = {"d1": "a.pdf"}

        citations = extract_citations(text, results, filenames)

        assert len(citations) == 1

    def test_no_citations_returns_empty(self) -> None:
        text = "There are no citations here."
        citations = extract_citations(text, [], {})
        assert citations == []


class TestGenerateStream:
    @pytest.mark.asyncio
    @patch("core.rag.generator.AsyncOpenAI")
    async def test_streams_tokens(self, mock_openai_cls: MagicMock) -> None:
        # Build mock stream chunks
        chunks = []
        for token in ["Hello", " world", "!"]:
            chunk = MagicMock()
            chunk.choices = [MagicMock()]
            chunk.choices[0].delta = MagicMock()
            chunk.choices[0].delta.content = token
            chunks.append(chunk)

        # Add final chunk with no content
        final_chunk = MagicMock()
        final_chunk.choices = [MagicMock()]
        final_chunk.choices[0].delta = MagicMock()
        final_chunk.choices[0].delta.content = None
        chunks.append(final_chunk)

        async def mock_stream():
            for c in chunks:
                yield c

        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(return_value=mock_stream())
        mock_openai_cls.return_value = mock_client

        results = [_sr("v1", text="context doc")]
        filenames = {"d1": "test.pdf"}
        memory: list[dict[str, str]] = []

        tokens: list[str] = []
        async for token in generate_stream("question", results, filenames, memory):
            tokens.append(token)

        assert tokens == ["Hello", " world", "!"]

    @pytest.mark.asyncio
    @patch("core.rag.generator.AsyncOpenAI")
    async def test_prompt_includes_context(self, mock_openai_cls: MagicMock) -> None:
        async def mock_stream():
            chunk = MagicMock()
            chunk.choices = [MagicMock()]
            chunk.choices[0].delta.content = "answer"
            yield chunk

        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(return_value=mock_stream())
        mock_openai_cls.return_value = mock_client

        results = [_sr("v1", doc_id="d1", page=2, text="important info")]
        filenames = {"d1": "report.pdf"}

        tokens = []
        async for t in generate_stream("q", results, filenames, []):
            tokens.append(t)

        # Verify the system prompt was built correctly
        call_args = mock_client.chat.completions.create.call_args
        messages = call_args[1]["messages"]
        system_msg = messages[0]["content"]
        assert "[SOURCE: report.pdf, page 2]" in system_msg
        assert "important info" in system_msg

    @pytest.mark.asyncio
    @patch("core.rag.generator.AsyncOpenAI")
    async def test_prompt_includes_history(self, mock_openai_cls: MagicMock) -> None:
        async def mock_stream():
            chunk = MagicMock()
            chunk.choices = [MagicMock()]
            chunk.choices[0].delta.content = "answer"
            yield chunk

        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(return_value=mock_stream())
        mock_openai_cls.return_value = mock_client

        memory = [
            {"role": "human", "content": "prev question"},
            {"role": "assistant", "content": "prev answer"},
        ]

        tokens = []
        async for t in generate_stream("q", [], {}, memory):
            tokens.append(t)

        call_args = mock_client.chat.completions.create.call_args
        system_msg = call_args[1]["messages"][0]["content"]
        assert "User: prev question" in system_msg
        assert "Assistant: prev answer" in system_msg

    @pytest.mark.asyncio
    @patch("core.rag.generator.AsyncOpenAI")
    async def test_uses_streaming(self, mock_openai_cls: MagicMock) -> None:
        async def mock_stream():
            chunk = MagicMock()
            chunk.choices = [MagicMock()]
            chunk.choices[0].delta.content = "x"
            yield chunk

        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(return_value=mock_stream())
        mock_openai_cls.return_value = mock_client

        async for _ in generate_stream("q", [], {}, []):
            pass

        call_args = mock_client.chat.completions.create.call_args
        assert call_args[1]["stream"] is True
