"""Unit tests for RAGAS evaluation pipeline with mocked dependencies."""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.evaluation.ragas_pipeline import _sample_chunks, run_evaluation
from core.evaluation.test_generator import _parse_qa, generate_qa_pairs
from core.vectorstore.base import SearchResult


# ── Test Q&A Generator ────────────────────────────────────────────────

class TestParseQA:
    def test_parses_valid_format(self) -> None:
        text = "Q: What is AI?\nA: Artificial Intelligence"
        q, a = _parse_qa(text)
        assert q == "What is AI?"
        assert a == "Artificial Intelligence"

    def test_empty_input(self) -> None:
        q, a = _parse_qa("")
        assert q == ""
        assert a == ""

    def test_missing_answer(self) -> None:
        q, a = _parse_qa("Q: What is AI?")
        assert q == "What is AI?"
        assert a == ""

    def test_handles_extra_whitespace(self) -> None:
        text = "  Q:  What is AI?  \n  A:  It is artificial intelligence.  "
        q, a = _parse_qa(text)
        assert q == "What is AI?"
        assert a == "It is artificial intelligence."


class TestGenerateQAPairs:
    @pytest.mark.asyncio
    @patch("core.evaluation.test_generator.AsyncOpenAI")
    async def test_generates_pairs_from_chunks(self, mock_openai_cls: MagicMock) -> None:
        mock_client = AsyncMock()
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "Q: What is ML?\nA: Machine Learning"
        mock_client.chat.completions.create = AsyncMock(return_value=mock_response)
        mock_openai_cls.return_value = mock_client

        chunks = [{"text": "Machine learning is a subset of AI.", "doc_id": "d1", "page_number": 1}]
        pairs = await generate_qa_pairs(chunks)

        assert len(pairs) == 1
        assert pairs[0]["question"] == "What is ML?"
        assert pairs[0]["ground_truth"] == "Machine Learning"
        assert pairs[0]["context"] == chunks[0]["text"]

    @pytest.mark.asyncio
    @patch("core.evaluation.test_generator.AsyncOpenAI")
    async def test_skips_unparseable_responses(self, mock_openai_cls: MagicMock) -> None:
        mock_client = AsyncMock()
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "I can't generate a question."
        mock_client.chat.completions.create = AsyncMock(return_value=mock_response)
        mock_openai_cls.return_value = mock_client

        chunks = [{"text": "some text", "doc_id": "d1", "page_number": 1}]
        pairs = await generate_qa_pairs(chunks)

        assert len(pairs) == 0


# ── Test Sample Chunks ────────────────────────────────────────────────

class TestSampleChunks:
    @pytest.mark.asyncio
    async def test_returns_chunk_dicts(self) -> None:
        mock_chunk = MagicMock()
        mock_chunk.text = "some text"
        mock_chunk.document_id = uuid.uuid4()
        mock_chunk.page_number = 1
        mock_chunk.chunk_index = 0
        mock_chunk.vector_id = "v1"

        mock_session = AsyncMock()
        result_mock = MagicMock()
        result_mock.scalars.return_value.all.return_value = [mock_chunk]
        mock_session.execute = AsyncMock(return_value=result_mock)

        chunks = await _sample_chunks(mock_session, "t1", "default", 10)

        assert len(chunks) == 1
        assert chunks[0]["text"] == "some text"
        assert chunks[0]["vector_id"] == "v1"

    @pytest.mark.asyncio
    async def test_empty_collection(self) -> None:
        mock_session = AsyncMock()
        result_mock = MagicMock()
        result_mock.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(return_value=result_mock)

        chunks = await _sample_chunks(mock_session, "t1", "default", 10)
        assert chunks == []


# ── Test Run Evaluation ───────────────────────────────────────────────

class TestRunEvaluation:
    @pytest.mark.asyncio
    @patch("core.evaluation.ragas_pipeline.evaluate")
    @patch("core.evaluation.ragas_pipeline.generate_qa_pairs")
    @patch("core.evaluation.ragas_pipeline._sample_chunks")
    @patch("core.evaluation.ragas_pipeline.rerank")
    @patch("core.evaluation.ragas_pipeline.hybrid_search")
    @patch("core.evaluation.ragas_pipeline.Faithfulness")
    @patch("core.evaluation.ragas_pipeline.AnswerRelevancy")
    @patch("core.evaluation.ragas_pipeline.ContextPrecision")
    @patch("core.evaluation.ragas_pipeline.ContextRecall")
    @patch("core.evaluation.ragas_pipeline.llm_factory")
    @patch("core.evaluation.ragas_pipeline.RagasOpenAIEmbeddings")
    @patch("core.evaluation.ragas_pipeline.OpenAI")
    async def test_full_pipeline_stores_result(
        self,
        mock_openai_cls: MagicMock,
        mock_ragas_emb: MagicMock,
        mock_llm_factory: MagicMock,
        mock_ctx_recall: MagicMock,
        mock_ctx_precision: MagicMock,
        mock_ans_relevancy: MagicMock,
        mock_faithfulness: MagicMock,
        mock_hybrid: AsyncMock,
        mock_rerank: AsyncMock,
        mock_sample: AsyncMock,
        mock_qa_gen: AsyncMock,
        mock_evaluate: MagicMock,
    ) -> None:
        # Setup mocks
        mock_sample.return_value = [
            {"text": "chunk text", "doc_id": "d1", "page_number": 1, "chunk_index": 0, "vector_id": "v1"}
        ]
        mock_qa_gen.return_value = [
            {"question": "What?", "ground_truth": "Answer", "context": "chunk text"}
        ]
        mock_hybrid.return_value = [
            SearchResult(text="chunk text", doc_id="d1", page_number=1, chunk_index=0, score=0.9, vector_id="v1")
        ]
        mock_rerank.return_value = [
            SearchResult(text="chunk text", doc_id="d1", page_number=1, chunk_index=0, score=0.95, vector_id="v1")
        ]

        # Mock RAGAS evaluate to return deterministic scores
        mock_evaluate.return_value = {
            "faithfulness": 0.85,
            "answer_relevancy": 0.90,
            "context_precision": 0.80,
            "context_recall": 0.75,
        }

        mock_llm = MagicMock()
        mock_llm_factory.return_value = mock_llm
        mock_emb = MagicMock()
        mock_ragas_emb.return_value = mock_emb

        # Mock session
        mock_session = AsyncMock()
        eval_result_id = uuid.uuid4()

        async def mock_refresh(obj):
            obj.id = eval_result_id

        mock_session.refresh = mock_refresh
        mock_session.add = MagicMock()
        mock_session.commit = AsyncMock()

        mock_redis = AsyncMock()
        mock_vs = AsyncMock()

        result_id = await run_evaluation(
            tenant_id=str(uuid.uuid4()),
            collection_name="default",
            sample_size=1,
            vector_store=mock_vs,
            session=mock_session,
            redis=mock_redis,
        )

        assert result_id == eval_result_id
        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()

        # Verify the EvalResult was created with correct scores
        added_obj = mock_session.add.call_args[0][0]
        assert added_obj.faithfulness == 0.85
        assert added_obj.answer_relevancy == 0.90
        assert added_obj.context_precision == 0.80
        assert added_obj.context_recall == 0.75

    @pytest.mark.asyncio
    @patch("core.evaluation.ragas_pipeline._sample_chunks")
    async def test_raises_on_empty_collection(self, mock_sample: AsyncMock) -> None:
        mock_sample.return_value = []

        with pytest.raises(ValueError, match="No chunks found"):
            await run_evaluation(
                tenant_id=str(uuid.uuid4()),
                collection_name="default",
                sample_size=10,
                vector_store=AsyncMock(),
                session=AsyncMock(),
                redis=AsyncMock(),
            )

    @pytest.mark.asyncio
    @patch("core.evaluation.ragas_pipeline.generate_qa_pairs")
    @patch("core.evaluation.ragas_pipeline._sample_chunks")
    async def test_raises_on_no_qa_pairs(
        self, mock_sample: AsyncMock, mock_qa_gen: AsyncMock
    ) -> None:
        mock_sample.return_value = [{"text": "x", "doc_id": "d1", "page_number": 1}]
        mock_qa_gen.return_value = []

        with pytest.raises(ValueError, match="Failed to generate"):
            await run_evaluation(
                tenant_id=str(uuid.uuid4()),
                collection_name="default",
                sample_size=1,
                vector_store=AsyncMock(),
                session=AsyncMock(),
                redis=AsyncMock(),
            )
