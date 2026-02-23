import logging
from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import settings
from database import engine
from api.routes.analytics import router as analytics_router
from api.routes.auth import router as auth_router
from api.routes.chat import router as chat_router
from api.routes.documents import router as documents_router
from api.routes.evaluation import router as evaluation_router
from api.routes.health import router as health_router


def setup_logging() -> None:
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.StackInfoRenderer(),
            structlog.dev.set_exc_info,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.dev.ConsoleRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, settings.log_level.upper(), logging.INFO)
        ),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    logger = structlog.get_logger()
    logger.info("starting_up", vector_store=settings.vector_store)
    yield
    await engine.dispose()
    logger.info("shutting_down")


def create_app() -> FastAPI:
    setup_logging()

    app = FastAPI(
        title="DocMind",
        description="Multi-Tenant RAG Platform",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.backend_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(documents_router)
    app.include_router(chat_router)
    app.include_router(evaluation_router)
    app.include_router(analytics_router)

    return app


app = create_app()
