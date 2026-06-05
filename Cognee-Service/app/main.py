"""Cognee Service — FastAPI entrypoint.

Standalone HTTP service that wraps the Cognee SDK so the Integration
Hub (and, eventually, the canvas) can treat Cognee like any other
external backend — same pattern as Enterprise Memory: external
process, HTTP-only contract, env-driven configuration.

Run locally:

    cd Cognee-Service
    pip install -r requirements.txt
    uvicorn app.main:app --host 0.0.0.0 --port 8090
"""

from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.middleware import (
    AccessLogMiddleware,
    BearerAuthMiddleware,
    RequestIdMiddleware,
    ThrottleMiddleware,
)
from app.routers import (
    datasets_router,
    graph_router,
    health_router,
    search_router,
)

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Cognee Service",
    description=(
        "Standalone HTTP wrapper around the Cognee SDK. Exposes "
        "/api/v1/add, /api/v1/cognify, /api/v1/search. Integration Hub "
        "speaks to this service over HTTP only — same topology as "
        "Enterprise Memory."
    ),
    version="0.1.0",
)

# CORS — wide-open during the POC so test-chat.html (served from IH on
# a different port) can upload directly. Tighten via env before any
# non-POC deploy.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# NFR middleware stack. Order matters: request_id wraps the response,
# access_log captures status, auth/throttle apply per-request controls
# before routing. Each is a no-op by default — toggle via env.
app.add_middleware(ThrottleMiddleware)
app.add_middleware(BearerAuthMiddleware)
app.add_middleware(AccessLogMiddleware)
app.add_middleware(RequestIdMiddleware)

# Routers — mounted unconditionally; the auth/throttle middleware
# enforces access policy uniformly across them.
app.include_router(health_router)
app.include_router(datasets_router)
app.include_router(search_router)
app.include_router(graph_router)


@app.on_event("startup")
async def _on_startup() -> None:
    logger.info(
        "Cognee Service starting — host=%s, port=%d, auth_enabled=%s, "
        "throttle_enabled=%s",
        settings.service_host,
        settings.service_port,
        settings.auth_enabled,
        settings.throttle_enabled,
    )

    # ── Cross-dataset contamination pre-flight ───────────────────────
    # Cognee's GRAPH_COMPLETION / RAG_COMPLETION search modes only
    # honour the ``datasets=[...]`` filter when upstream is started
    # with ``ENABLE_BACKEND_ACCESS_CONTROL=true``. Without it the
    # vector retriever queries ALL Lance collections on the server
    # (the graph step *is* ID-filtered, but by then contaminated
    # chunks have already entered the LLM context). The result is the
    # classic "right dataset staged, wrong document answered" failure
    # mode we hit during the AIG / Vasanthapur POC.
    #
    # We can't read upstream env from here, but we CAN list the
    # datasets on the upstream server and warn the operator if the
    # multi-dataset situation is one where this misconfiguration
    # would be observable.
    try:
        # Use the DI singleton — eagerly initialising it here means the
        # shared connection pool is warm by the time real traffic hits
        # the proxy. The `aclose` shutdown handler below tears it down
        # on graceful stop.
        from app.dependencies import get_cognee_client

        client = get_cognee_client()
        datasets = await client.list_datasets()
        n = len(datasets) if isinstance(datasets, list) else 0
        if n > 1:
            names = [
                d.get("name") for d in datasets if isinstance(d, dict)
            ][:10]
            logger.warning(
                "[STARTUP/PREFLIGHT] Upstream Cognee has %d dataset(s) "
                "(%s%s). If you see cross-document contamination in "
                "search results, verify the upstream server was started "
                "with ENABLE_BACKEND_ACCESS_CONTROL=true — without it, "
                "Cognee's vector retriever IGNORES the datasets filter "
                "and pulls from ALL collections on the server.",
                n,
                ", ".join(str(x) for x in names if x),
                "" if n <= 10 else f", and {n - 10} more",
            )
        else:
            logger.info(
                "[STARTUP/PREFLIGHT] Upstream Cognee reports %d dataset(s).", n
            )
    except Exception as exc:  # noqa: BLE001
        # Non-fatal — upstream Cognee may not be running yet when this
        # service boots (typical local dev: start proxy first, then
        # upstream). The pre-flight is purely advisory.
        logger.info(
            "[STARTUP/PREFLIGHT] Could not query upstream Cognee /datasets "
            "(%s). Skipping multi-dataset contamination check.",
            exc.__class__.__name__,
        )


@app.on_event("shutdown")
async def _on_shutdown() -> None:
    """Tear down the long-lived HTTP pool on graceful shutdown.

    Without this, the ``httpx.AsyncClient`` lingers until process exit
    and uvicorn may log "Task was destroyed but it is pending" on its
    way out. With it, sockets are closed cleanly and the next
    container start has no half-open connections to GC.
    """
    from app.dependencies import close_cognee_client

    try:
        await close_cognee_client()
        logger.info("Cognee Service shutdown — HTTP pool released")
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "[SHUTDOWN] Error closing CogneeClient pool: %s", exc
        )


if __name__ == "__main__":
    import uvicorn

    # When ``workers > 1`` uvicorn requires the app to be passed as an
    # import string so each worker process can re-import it cleanly.
    # We use the same string for the single-worker case too — works
    # in both paths and keeps the launch behaviour uniform.
    uvicorn.run(
        "app.main:app",
        host=settings.service_host,
        port=settings.service_port,
        workers=settings.service_workers,
        log_level=settings.log_level.lower(),
    )
