"""Evaluation API routes."""

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import get_current_tenant
from config import settings
from core.evaluation.ragas_pipeline import run_evaluation
from core.vectorstore.chroma import ChromaVectorStore
from database import get_session
from models.analytics import EvalResult
from models.tenant import Tenant
from schemas.evaluation import (
    EvalResultResponse,
    EvalResultsListResponse,
    EvalRunRequest,
    EvalRunResponse,
    EvalScores,
)

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/v1/evaluation", tags=["evaluation"])


async def _get_redis() -> Redis:
    return Redis.from_url(settings.redis_url, decode_responses=False)


# In-memory tracking for background eval jobs
_eval_jobs: dict[str, str] = {}  # eval_id → status


async def _run_eval_background(
    tenant_id: str,
    collection_name: str,
    sample_size: int,
    eval_id_placeholder: str,
) -> None:
    """Background task to run evaluation."""
    from database import async_session_factory

    redis = await _get_redis()
    vector_store = ChromaVectorStore()

    try:
        async with async_session_factory() as session:
            eval_id = await run_evaluation(
                tenant_id=tenant_id,
                collection_name=collection_name,
                sample_size=sample_size,
                vector_store=vector_store,
                session=session,
                redis=redis,
            )
            _eval_jobs[eval_id_placeholder] = "completed"
            logger.info("eval_background_complete", eval_id=str(eval_id))
    except Exception:
        _eval_jobs[eval_id_placeholder] = "failed"
        logger.exception("eval_background_failed")
    finally:
        await redis.aclose()


@router.post("/run", response_model=EvalRunResponse)
async def start_evaluation(
    request: EvalRunRequest,
    background_tasks: BackgroundTasks,
    tenant: Tenant = Depends(get_current_tenant),
) -> EvalRunResponse:
    """Trigger async evaluation. Returns eval_id immediately."""
    import uuid

    eval_id = str(uuid.uuid4())
    _eval_jobs[eval_id] = "running"

    background_tasks.add_task(
        _run_eval_background,
        tenant_id=str(tenant.id),
        collection_name=request.collection_name,
        sample_size=request.sample_size,
        eval_id_placeholder=eval_id,
    )

    return EvalRunResponse(eval_id=eval_id, status="running")


@router.get("/results", response_model=EvalResultsListResponse)
async def list_results(
    tenant: Tenant = Depends(get_current_tenant),
    session: AsyncSession = Depends(get_session),
) -> EvalResultsListResponse:
    """Get historical evaluation results for the tenant."""
    stmt = (
        select(EvalResult)
        .where(EvalResult.tenant_id == tenant.id)
        .order_by(EvalResult.created_at.desc())
    )
    result = await session.execute(stmt)
    eval_results = result.scalars().all()

    return EvalResultsListResponse(
        results=[
            EvalResultResponse(
                eval_id=str(r.id),
                collection_name=r.collection_name,
                sample_size=r.sample_size,
                scores=EvalScores(
                    faithfulness=r.faithfulness,
                    answer_relevancy=r.answer_relevancy,
                    context_precision=r.context_precision,
                    context_recall=r.context_recall,
                ),
                created_at=r.created_at.isoformat(),
            )
            for r in eval_results
        ]
    )
