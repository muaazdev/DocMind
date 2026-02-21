import uuid

from sqlalchemy import Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import BaseModel


class QueryLog(BaseModel):
    __tablename__ = "querylog"
    __table_args__ = (
        Index("idx_querylog_tenant_created", "tenant_id", "created_at", postgresql_ops={"created_at": "DESC"}),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenant.id"), nullable=False
    )
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("message.id"), nullable=True
    )
    query_text: Mapped[str] = mapped_column(Text, nullable=False)
    retrieved_doc_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), nullable=False
    )
    tokens_used: Mapped[int] = mapped_column(Integer, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)

    # Relationships
    tenant: Mapped["Tenant"] = relationship(back_populates="query_logs")  # noqa: F821
    message: Mapped["Message | None"] = relationship(back_populates="query_log")  # noqa: F821


class EvalResult(BaseModel):
    __tablename__ = "evalresult"
    __table_args__ = (
        Index("idx_evalresult_tenant_created", "tenant_id", "created_at", postgresql_ops={"created_at": "DESC"}),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenant.id"), nullable=False
    )
    collection_name: Mapped[str] = mapped_column(String(255), nullable=False)
    sample_size: Mapped[int] = mapped_column(Integer, nullable=False)
    faithfulness: Mapped[float] = mapped_column(Float, nullable=False)
    answer_relevancy: Mapped[float] = mapped_column(Float, nullable=False)
    context_precision: Mapped[float] = mapped_column(Float, nullable=False)
    context_recall: Mapped[float] = mapped_column(Float, nullable=False)
    raw_results: Mapped[dict] = mapped_column(JSONB, nullable=False)

    # Relationships
    tenant: Mapped["Tenant"] = relationship(back_populates="eval_results")  # noqa: F821
