"""FastAPI application entry point for PropMatch AI."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import os
import threading

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.db.init_db import init_db
from app.db.session import check_db_connection, engine

settings = get_settings()
configure_logging(settings.LOG_LEVEL)
logger = get_logger(__name__)


def _warmup_ai_resources() -> None:
    """Pre-load embedding model and ensure FAISS indexes are ready in background on server boot."""
    try:
        from app.ai.embeddings.embedding_service import get_default_encoder
        from app.ai.rag.rag_retriever import get_default_rag_retriever
        from app.db.bootstrap import ensure_indexes_ready

        get_default_encoder()._load_model()
        ensure_indexes_ready()
        get_default_rag_retriever().load_index(db=None, auto_build_if_stale=False)
        logger.info("AI encoder and RAG chunk index pre-warmed.")
    except Exception as exc:
        logger.debug("AI background warmup skipped (%s).", type(exc).__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Manage startup and shutdown lifecycle hooks."""
    logger.info(
        "Starting %s v%s (%s)",
        settings.APP_NAME,
        settings.APP_VERSION,
        settings.ENVIRONMENT,
    )
    init_db()
    if check_db_connection():
        logger.info("Database schema initialized and connection verified.")
    if settings.ENVIRONMENT != "test":
        from app.db.bootstrap import ensure_demo_inventory_seeded

        ensure_demo_inventory_seeded()
    if (
        settings.ENVIRONMENT != "test"
        and settings.ENABLE_STARTUP_WARMUP
        and not os.environ.get("VERCEL")
    ):
        threading.Thread(target=_warmup_ai_resources, daemon=True).start()
    yield
    engine.dispose()
    logger.info("Shutdown complete for %s.", settings.APP_NAME)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="AI-Powered Hybrid Property Search & Recommendation Engine",
        debug=settings.DEBUG,
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept", "Authorization"],
    )

    register_exception_handlers(application)
    application.include_router(api_router, prefix=settings.API_PREFIX)

    @application.get("/health", tags=["Health"], summary="Root health check")
    def root_health():  # type: ignore[no-untyped-def]
        from app.api.routes.health import health_check

        return health_check()

    return application


app = create_app()
