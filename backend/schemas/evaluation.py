"""Pydantic schemas for evaluation API."""

from pydantic import BaseModel, Field


class EvalRunRequest(BaseModel):
    """Request to start an evaluation run."""

    collection_name: str = Field(default="default", max_length=255)
    sample_size: int = Field(default=10, ge=1, le=100)


class EvalRunResponse(BaseModel):
    """Response after starting an evaluation run."""

    eval_id: str
    status: str = "running"


class EvalScores(BaseModel):
    """Evaluation scores."""

    faithfulness: float
    answer_relevancy: float
    context_precision: float
    context_recall: float


class EvalResultResponse(BaseModel):
    """Single evaluation result."""

    eval_id: str
    collection_name: str
    sample_size: int
    scores: EvalScores
    created_at: str


class EvalResultsListResponse(BaseModel):
    """List of evaluation results."""

    results: list[EvalResultResponse]
