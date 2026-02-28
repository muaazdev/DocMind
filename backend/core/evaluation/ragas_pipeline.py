"""RAGAS evaluation pipeline: synthetic Q&A → RAG → score."""

import asyncio
import uuid
from functools import partial

import structlog
from langchain_openai import ChatOpenAI
from langchain_openai.embeddings import OpenAIEmbeddings
from ragas import evaluate
from ragas.dataset_schema import EvaluationDataset, SingleTurnSample
from ragas.embeddings import LangchainEmbeddingsWrapper
from ragas.llms import LangchainLLMWrapper
from ragas.metrics import (
    AnswerRelevancy,
    ContextPrecision,
    ContextRecall,
    Faithfulness,
)
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from core.evaluation.test_generator import generate_qa_pairs
from core.rag.retriever import hybrid_search
from core.rag.reranker import rerank
from core.vectorstore.base import VectorStoreInterface
from models.analytics import EvalResult
from models.document import Chunk, Document

logger = structlog.get_logger(__name__)


async def _sample_chunks(
    session: AsyncSession,
    tenant_id: str,
    collection_name: str,
    sample_size: int,
) -> list[dict]:
    """Sample N chunks from the collection."""
    stmt = (
        select(Chunk)
        .join(Document, Chunk.document_id == Document.id)
        .where(
            Chunk.tenant_id == tenant_id,
            Document.collection_name == collection_name,
            Document.status == "ready",
        )
        .order_by(Chunk.id)
        .limit(sample_size)
    )
    result = await session.execute(stmt)
    db_chunks = result.scalars().all()

    return [
        {
            "text": c.text,
            "doc_id": str(c.document_id),
            "page_number": c.page_number or 0,
            "chunk_index": c.chunk_index,
            "vector_id": c.vector_id,
        }
        for c in db_chunks
    ]


async def _run_rag_for_eval(
    question: str,
    tenant_id: str,
    collection_name: str,
    vector_store: VectorStoreInterface,
    session: AsyncSession,
    redis: Redis,
) -> tuple[str, list[str]]:
    """Run retrieval pipeline for a single eval question.

    Returns (answer_placeholder, retrieved_contexts).
    We only need contexts for RAGAS; answer is from ground truth generation.
    """
    search_results = await hybrid_search(
        query_text=question,
        tenant_id=tenant_id,
        collection_name=collection_name,
        vector_store=vector_store,
        session=session,
        redis=redis,
        top_k=20,
    )
    reranked = await rerank(
        query=question,
        results=search_results,
        redis=redis,
        top_n=5,
    )
    contexts = [r.text for r in reranked]
    return "", contexts


async def run_evaluation(
    tenant_id: str,
    collection_name: str,
    sample_size: int,
    vector_store: VectorStoreInterface,
    session: AsyncSession,
    redis: Redis,
) -> uuid.UUID:
    """Run the full RAGAS evaluation pipeline.

    1. Sample chunks from the collection
    2. Generate synthetic Q&A pairs
    3. Run RAG retrieval on each question
    4. Score with RAGAS metrics
    5. Store results in DB

    Returns the eval_result ID.
    """
    # 1. Sample chunks
    chunks = await _sample_chunks(session, tenant_id, collection_name, sample_size)
    if not chunks:
        raise ValueError("No chunks found in collection for evaluation")

    logger.info("eval_sampled_chunks", count=len(chunks))

    # 2. Generate synthetic Q&A
    qa_pairs = await generate_qa_pairs(chunks)
    if not qa_pairs:
        raise ValueError("Failed to generate any Q&A pairs")

    logger.info("eval_qa_generated", count=len(qa_pairs))

    # 3. Run RAG on each question to get retrieved contexts
    samples: list[SingleTurnSample] = []
    for qa in qa_pairs:
        _, contexts = await _run_rag_for_eval(
            question=qa["question"],
            tenant_id=tenant_id,
            collection_name=collection_name,
            vector_store=vector_store,
            session=session,
            redis=redis,
        )
        samples.append(
            SingleTurnSample(
                user_input=qa["question"],
                response=qa["ground_truth"],
                retrieved_contexts=contexts,
                reference=qa["ground_truth"],
            )
        )

    # 4. Score with RAGAS
    dataset = EvaluationDataset(samples=samples)

    evaluator_llm = LangchainLLMWrapper(
        ChatOpenAI(model="gpt-4o-mini", api_key=settings.openai_api_key)
    )
    evaluator_embeddings = LangchainEmbeddingsWrapper(
        OpenAIEmbeddings(model="text-embedding-3-small", api_key=settings.openai_api_key)
    )

    metrics = [
        Faithfulness(llm=evaluator_llm),
        AnswerRelevancy(llm=evaluator_llm, embeddings=evaluator_embeddings),
        ContextPrecision(llm=evaluator_llm),
        ContextRecall(llm=evaluator_llm),
    ]

    # RAGAS evaluate() is synchronous and creates its own event loop internally.
    # Running it directly in an async context (FastAPI + uvloop) causes a
    # "Cannot execute nested async code" RuntimeError. Run it in a thread
    # executor so it gets a clean thread with its own event loop.
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(
        None,
        partial(evaluate, dataset=dataset, metrics=metrics, show_progress=False),
    )

    # EvaluationResult in RAGAS 0.4 is not a plain dict — use to_pandas() to extract scores
    df = result.to_pandas()
    metric_keys = ["faithfulness", "answer_relevancy", "context_precision", "context_recall"]
    scores = {k: float(df[k].mean()) for k in metric_keys if k in df.columns}

    logger.info("eval_scores", scores=scores)

    # 5. Store in DB
    eval_result = EvalResult(
        tenant_id=uuid.UUID(tenant_id),
        collection_name=collection_name,
        sample_size=len(qa_pairs),
        faithfulness=scores.get("faithfulness", 0.0),
        answer_relevancy=scores.get("answer_relevancy", 0.0),
        context_precision=scores.get("context_precision", 0.0),
        context_recall=scores.get("context_recall", 0.0),
        raw_results=scores,
    )
    session.add(eval_result)
    await session.commit()
    await session.refresh(eval_result)

    logger.info("eval_stored", eval_id=str(eval_result.id))
    return eval_result.id
