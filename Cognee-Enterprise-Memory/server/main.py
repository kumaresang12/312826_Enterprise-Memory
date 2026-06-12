"""FastAPI application factory for Cognee Enterprise Memory."""
from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from . import tracing
from .auth import BearerAuthMiddleware
from .config import settings
from .rate_limit import RateLimitMiddleware
from .routers import code_search, codify, collections, repos, search, traces
from .store import init_store, shutdown_store
from .upstream import shutdown_upstream

logger = logging.getLogger(__name__)

UI_DIR = Path(__file__).resolve().parent.parent / "ui"

_TRACE_SKIP_PREFIXES = ("/static", "/api/v1/_traces", "/health", "/docs", "/openapi.json", "/redoc")


class TraceMiddleware(BaseHTTPMiddleware):
    """Capture every API request/response into the in-memory trace buffer."""

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path == "/" or any(path.startswith(p) for p in _TRACE_SKIP_PREFIXES):
            return await call_next(request)

        # Buffer the request body so downstream handlers can still read it.
        body = await request.body()

        async def _replay():
            return {"type": "http.request", "body": body, "more_body": False}
        request._receive = _replay  # type: ignore[attr-defined]

        t0 = time.perf_counter()
        response = await call_next(request)
        # Drain streaming body so we can record + replay it.
        chunks: list[bytes] = []
        async for chunk in response.body_iterator:
            chunks.append(chunk)
        full = b"".join(chunks)
        dt = (time.perf_counter() - t0) * 1000
        try:
            tracing.record_server(
                method=request.method,
                path=path,
                status=response.status_code,
                duration_ms=dt,
                request_body=body,
                response_body=full,
                request_ct=request.headers.get("content-type"),
                response_ct=response.headers.get("content-type"),
                query=str(request.url.query) or None,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("trace record failed: %s", exc)
        return Response(
            content=full,
            status_code=response.status_code,
            headers=dict(response.headers),
            media_type=response.media_type,
        )


@asynccontextmanager
async def _lifespan(_: FastAPI):
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # Raise Starlette/anyio sync-endpoint threadpool so background sync work
    # (e.g. JSON store writes, file IO) doesn't starve under load.
    try:
        from anyio import to_thread
        to_thread.current_default_thread_limiter().total_tokens = settings.anyio_threads
    except Exception as exc:  # noqa: BLE001
        logger.warning("could not raise anyio threadpool: %s", exc)
    logger.info(
        "Cognee Enterprise Memory starting — upstream=%s anyio_threads=%d",
        settings.upstream_url, settings.anyio_threads,
    )
    await init_store()
    yield
    await shutdown_store()
    await shutdown_upstream()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Cognee Enterprise Memory",
        version="0.1.0",
        description="Collection management + knowledge-graph visualisation directly over upstream Cognee.",
        lifespan=_lifespan,
    )
    app.add_middleware(TraceMiddleware)
    if settings.auth_enabled:
        app.add_middleware(BearerAuthMiddleware)
        logger.info("API auth ENABLED (Bearer token)")
    if settings.rate_limit_enabled:
        # Added LAST so it runs FIRST (Starlette wraps in reverse order) —
        # reject excessive traffic before tracing/work happens.
        app.add_middleware(RateLimitMiddleware)
        logger.info(
            "rate limit ENABLED: %d req/min/IP, max %d concurrent",
            settings.rate_limit_per_minute, settings.rate_limit_max_concurrent,
        )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(collections.router)
    app.include_router(search.router)
    app.include_router(traces.router)
    # Code-repo ingestion (both SDK-free, both write the collection's
    # dataset): /repos = text documents via /add+/cognify (semantic);
    # /codify = structural graph via the upstream /code/datapoints wrapper.
    app.include_router(repos.router)
    app.include_router(codify.router)
    app.include_router(code_search.router)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "upstream": settings.upstream_url}

    # Serve UI (single index.html + any future assets)
    if UI_DIR.exists():
        app.mount("/static", StaticFiles(directory=UI_DIR), name="static")

        @app.get("/")
        async def root() -> FileResponse:
            return FileResponse(UI_DIR / "index.html")

    return app


app = create_app()
