"""FastAPI application factory for Cognee Enterprise Memory."""
from __future__ import annotations

import logging
import sys
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import MutableHeaders
from starlette.middleware.base import BaseHTTPMiddleware

from . import tracing
from .config import settings
from .rate_limit import RateLimitMiddleware
from .routers import code_search, codify, collections, repos, search, traces
from .store import init_store, shutdown_store
from .upstream import shutdown_upstream

logger = logging.getLogger(__name__)

UI_DIR = Path(__file__).resolve().parent.parent / "ui"

_TRACE_SKIP_PREFIXES = ("/static", "/api/v1/_traces", "/health", "/docs", "/openapi.json", "/redoc")


def _ensure_monorepo_src_on_path() -> None:
    # Running this service from its own folder excludes the monorepo root from
    # sys.path; add it so shared imports like src.reinvention_ai_auth_shim work.
    repo_root = Path(__file__).resolve().parents[2]
    if not (repo_root / "src").exists():
        return
    repo_root_str = str(repo_root)
    if repo_root_str not in sys.path:
        sys.path.append(repo_root_str)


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


class RequestContextHeadersMiddleware(BaseHTTPMiddleware):
    """Ensure standard caller headers exist for every EM API request.

    Normalises request headers so all endpoints can rely on these keys:
    authorization, tenant-id, language, x-productCaller, x-transactionId, trace_id.
    """

    async def dispatch(self, request: Request, call_next):
        headers = MutableHeaders(scope=request.scope)

        # IDs are generated when missing and shared, so logs/traces correlate.
        transaction_id = headers.get("x-transactionid")
        if not transaction_id:
            transaction_id = str(uuid.uuid4())
            headers["x-transactionId"] = transaction_id

        trace_id = headers.get("trace_id")
        if not trace_id:
            trace_id = transaction_id
            headers["trace_id"] = trace_id

        # Caller metadata defaults (preserve explicit client values).
        if not headers.get("x-productcaller"):
            headers["x-productCaller"] = "bruno-api-client"
        if not headers.get("language"):
            headers["language"] = "en"

        response = await call_next(request)
        response.headers.setdefault("x-transactionId", transaction_id)
        response.headers.setdefault("trace_id", trace_id)
        return response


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
    if settings.rate_limit_enabled:
        # Added LAST so it runs FIRST (Starlette wraps in reverse order) —
        # reject excessive traffic before tracing/work happens.
        app.add_middleware(RateLimitMiddleware)
        logger.info(
            "rate limit ENABLED: %d req/min/IP, max %d concurrent",
            settings.rate_limit_per_minute, settings.rate_limit_max_concurrent,
        )
    if settings.auth_shim_enabled:
        _ensure_monorepo_src_on_path()
        try:
            from src.reinvention_ai_auth_shim.fastapi_adapter import AuthShimMiddleware
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "EM_AUTH_SHIM_ENABLED=true but src.reinvention_ai_auth_shim is not importable. "
                "Make sure this service runs from the monorepo root or include the shared src package in the runtime image."
            ) from exc

        app.add_middleware(AuthShimMiddleware, exempt_paths=settings.auth_shim_exempt_paths)
        logger.info(
            "auth shim ENABLED with exempt paths: %s",
            ",".join(settings.auth_shim_exempt_paths),
        )
    else:
        logger.info("auth shim DISABLED")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RequestContextHeadersMiddleware)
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
