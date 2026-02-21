"""Pydantic schemas for tenant auth request/response shapes."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class TenantCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255, description="Tenant display name")


class TenantCreateResponse(BaseModel):
    tenant_id: uuid.UUID
    api_key: str = Field(..., description="API key — shown once, store it securely")
    name: str


class TenantMeResponse(BaseModel):
    tenant_id: uuid.UUID
    name: str
    is_active: bool
    created_at: datetime


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    error: ErrorDetail
