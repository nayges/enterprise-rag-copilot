"""FastAPI application entry point."""
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from .config import get_settings
from .logging_setup import setup_logging
from .routers import admin, chat, documents, system
from .security import BodySizeLimitMiddleware, RateLimitMiddleware, SecurityHeadersMiddleware

log = logging.getLogger("rag")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if os.environ.get("AUTO_MIGRATE", "true").lower() == "true":
        from .migrate import upgrade

        upgrade(get_settings().database_url)
    _sync_vector_index()
    yield


def _sync_vector_index() -> None:
    """Rebuild the vector index at startup when it is empty but PostgreSQL has chunks
    (e.g. embedded in-memory Qdrant, or a wiped Qdrant volume). PostgreSQL is the source of truth."""
    from sqlalchemy import func, select

    from . import deps
    from .db import get_session
    from .models import Chunk
    from .services.ingest import reindex_all

    session = next(get_session())
    try:
        store = deps.vector_store()
        store.ensure_collection()
        chunks = session.scalar(select(func.count(Chunk.id))) or 0
        if chunks and store.count() == 0:
            n = reindex_all(session, store, deps.embedder())
            log.info("vector index rebuilt at startup", extra={"chunks": n})
    except Exception as exc:  # never block startup; retrieval falls back to lexical-only
        log.warning("vector index check failed", extra={"exc_type": type(exc).__name__})
    finally:
        session.close()


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description=(
            "Permission-aware retrieval-augmented question answering over company documents. "
            "Answers are grounded in verified citations; the system abstains when evidence is missing. "
            "Demo mode uses a deterministic extractive engine and local hashing embeddings (no LLM, no API key)."
        ),
        lifespan=lifespan,
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RateLimitMiddleware, limit_per_minute=settings.rate_limit_per_minute)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_request_bytes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Content-Type", "Authorization", "X-Demo-User", "Idempotency-Key"],
    )

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        errors = [{"loc": [str(x) for x in e.get("loc", [])], "msg": e.get("msg"), "type": e.get("type")}
                  for e in exc.errors()]
        return JSONResponse({"detail": "Validation failed", "errors": errors}, status_code=422)

    @app.exception_handler(SQLAlchemyError)
    async def db_handler(request: Request, exc: SQLAlchemyError):
        log.error("database error", extra={"exc_type": type(exc).__name__, "path": request.url.path})
        return JSONResponse({"detail": "Database error"}, status_code=503)

    @app.exception_handler(Exception)
    async def generic_handler(request: Request, exc: Exception):
        log.error("unhandled error", extra={"exc_type": type(exc).__name__, "path": request.url.path})
        return JSONResponse({"detail": "Internal server error"}, status_code=500)

    for r in (system, documents, chat, admin):
        app.include_router(r.router)
    return app


app = create_app()
