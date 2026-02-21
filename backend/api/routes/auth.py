"""Auth routes: tenant registration and identity lookup."""

import structlog
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import get_current_tenant
from core.auth import extract_prefix, generate_api_key, hash_api_key
from database import get_session
from models import Tenant
from schemas.auth import TenantCreateRequest, TenantCreateResponse, TenantMeResponse

logger = structlog.get_logger()

router = APIRouter(prefix="/v1/auth", tags=["auth"])


@router.post("/tenants", response_model=TenantCreateResponse, status_code=201)
async def create_tenant(
    body: TenantCreateRequest,
    session: AsyncSession = Depends(get_session),
) -> TenantCreateResponse:
    """Register a new tenant and return the API key (shown once)."""
    api_key = generate_api_key()
    prefix = extract_prefix(api_key)
    key_hash = hash_api_key(api_key)

    tenant = Tenant(
        name=body.name,
        api_key_hash=key_hash,
        api_key_prefix=prefix,
    )
    session.add(tenant)
    await session.commit()
    await session.refresh(tenant)

    logger.info("tenant_created", tenant_id=str(tenant.id), name=tenant.name)

    return TenantCreateResponse(
        tenant_id=tenant.id,
        api_key=api_key,
        name=tenant.name,
    )


@router.get("/me", response_model=TenantMeResponse)
async def get_me(
    tenant: Tenant = Depends(get_current_tenant),
) -> TenantMeResponse:
    """Return info about the currently authenticated tenant."""
    return TenantMeResponse(
        tenant_id=tenant.id,
        name=tenant.name,
        is_active=tenant.is_active,
        created_at=tenant.created_at,
    )
