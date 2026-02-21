"""FastAPI dependencies for auth and common patterns."""

import structlog
from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.auth import verify_api_key
from database import get_session
from models import Tenant

logger = structlog.get_logger()


async def get_current_tenant(
    x_api_key: str | None = Header(None),
    session: AsyncSession = Depends(get_session),
) -> Tenant:
    """Extract X-API-Key header, look up tenant by prefix, verify hash.

    Returns the authenticated Tenant ORM instance.
    Raises 401 if the key is missing, invalid, or belongs to an inactive tenant.
    """
    if not x_api_key:
        logger.warning("auth_missing_key")
        raise HTTPException(
            status_code=401,
            detail={
                "error": {
                    "code": "MISSING_API_KEY",
                    "message": "X-API-Key header is required",
                    "details": {},
                }
            },
        )

    # Extract prefix for fast DB lookup (dm_live_ + first 8 chars)
    prefix = x_api_key[: 16]

    result = await session.execute(
        select(Tenant).where(Tenant.api_key_prefix == prefix)
    )
    tenant = result.scalar_one_or_none()

    if tenant is None or not verify_api_key(x_api_key, tenant.api_key_hash):
        logger.warning("auth_invalid_key", prefix=prefix[:8])
        raise HTTPException(
            status_code=401,
            detail={
                "error": {
                    "code": "INVALID_API_KEY",
                    "message": "The provided API key is invalid",
                    "details": {},
                }
            },
        )

    if not tenant.is_active:
        logger.warning("auth_inactive_tenant", tenant_id=str(tenant.id))
        raise HTTPException(
            status_code=401,
            detail={
                "error": {
                    "code": "TENANT_INACTIVE",
                    "message": "This tenant account is deactivated",
                    "details": {},
                }
            },
        )

    return tenant
