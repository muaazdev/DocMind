import structlog
from fastapi import APIRouter
from redis.asyncio import Redis

from config import settings
from database import engine

logger = structlog.get_logger()

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@router.get("/ready")
async def ready() -> dict:
    """Check that all backing services are reachable."""
    checks: dict[str, str] = {}

    # PostgreSQL
    try:
        async with engine.connect() as conn:
            await conn.execute(
                __import__("sqlalchemy").text("SELECT 1")
            )
        checks["postgres"] = "ok"
    except Exception as exc:
        logger.error("readiness_check_failed", service="postgres", error=str(exc))
        checks["postgres"] = "unavailable"

    # Redis
    try:
        redis = Redis.from_url(settings.redis_url)
        await redis.ping()
        await redis.aclose()
        checks["redis"] = "ok"
    except Exception as exc:
        logger.error("readiness_check_failed", service="redis", error=str(exc))
        checks["redis"] = "unavailable"

    # ChromaDB
    try:
        import httpx

        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"http://{settings.chroma_host}:{settings.chroma_port}/api/v2/heartbeat",
                timeout=5.0,
            )
            resp.raise_for_status()
        checks["chromadb"] = "ok"
    except Exception as exc:
        logger.error("readiness_check_failed", service="chromadb", error=str(exc))
        checks["chromadb"] = "unavailable"

    all_ok = all(v == "ok" for v in checks.values())
    return {"status": "ready" if all_ok else "degraded", "checks": checks}
