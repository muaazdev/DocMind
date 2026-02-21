from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import BaseModel


class Tenant(BaseModel):
    __tablename__ = "tenant"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    api_key_hash: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    api_key_prefix: Mapped[str] = mapped_column(String(16), nullable=False, unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")

    # Relationships
    documents: Mapped[list["Document"]] = relationship(  # noqa: F821
        back_populates="tenant", lazy="selectin"
    )
    conversations: Mapped[list["Conversation"]] = relationship(  # noqa: F821
        back_populates="tenant", lazy="selectin"
    )
    query_logs: Mapped[list["QueryLog"]] = relationship(  # noqa: F821
        back_populates="tenant", lazy="selectin"
    )
    eval_results: Mapped[list["EvalResult"]] = relationship(  # noqa: F821
        back_populates="tenant", lazy="selectin"
    )
