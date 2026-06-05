"""Cognee-Migration — FastAPI entrypoint.

This is the SDK-coupled sidecar to Cognee-Service. It runs in the
same Python venv as upstream Cognee so it can ``import cognee``
directly. See ``README.md`` for the architecture diagram and
launch order.

Run locally (from the Cognee-Migration folder, inside the cognee venv):

    python -m app.main

Or with explicit uvicorn:

    uvicorn app.main:app --host 0.0.0.0 --port 8092
"""

from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app._cognee_patches import apply_all as apply_cognee_patches
from app.routers import (
    datasets_router,
    graph_router,
    health_router,
    migrate_router,
    ui_router,
)

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


# Apply cognee runtime patches at module-load time, BEFORE FastAPI is
# constructed and before uvicorn fires any lifespan / startup events.
# This guarantees that even if uvicorn skips on_event hooks (older
# versions, broken plugins, etc.) every request still sees the
# patched cognee functions. apply_all() is idempotent.
logger.info("[BOOT] Applying cognee runtime patches…")
apply_cognee_patches()


app = FastAPI(
    title="Cognee-Migration",
    description=(
        "SDK-coupled sidecar service. Owns relational-DB → cognee-"
        "graph migration and raw graph-data introspection — the two "
        "operations that require ``import cognee`` and therefore "
        "cannot live in the HTTP-only Cognee-Service proxy."
    ),
    version="0.1.0",
)


# Wide-open CORS for dev. The bundled test-graph.html is same-origin
# so CORS isn't strictly needed for that, but anyone testing from a
# different host (curl from another VM, Postman, …) appreciates it.
# Tighten via env before any non-POC deploy.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(health_router)
app.include_router(migrate_router)
app.include_router(datasets_router)
app.include_router(graph_router)
# UI router last so its catch-all ``/`` redirect doesn't shadow API
# routes (FastAPI matches in registration order on conflicts).
app.include_router(ui_router)


@app.on_event("startup")
async def _on_startup() -> None:
    logger.info(
        "Cognee-Migration starting — host=%s port=%d log_level=%s "
        "service_email=%s",
        settings.service_host,
        settings.service_port,
        settings.log_level,
        settings.service_email,
    )
    logger.info(
        "Architecture: this service IS allowed to import cognee. "
        "Cognee-Service (port 8090) must remain HTTP-only — do NOT "
        "add SDK imports there."
    )
    # Belt-and-suspenders: patches were already applied at module
    # load time. This call is a no-op (idempotent) and exists just
    # to log a confirmation line in the startup event hook for
    # operators who grep for "PATCH" near "Cognee-Migration starting".
    apply_cognee_patches()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.service_host,
        port=settings.service_port,
        log_level=settings.log_level.lower(),
        # Single worker only: cognee config singletons + ContextVars
        # are not shared across worker processes. Two workers writing
        # to the same dataset would race on the lru-cached engine
        # factory. If you need parallelism, partition by dataset and
        # run multiple migration services on different ports.
        workers=1,
    )
