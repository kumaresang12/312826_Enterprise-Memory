"""Cognee-CodeGraph — FastAPI entrypoint.

This is the SDK-coupled sidecar that owns code-aware graph
ingestion + impact analysis + fix-plan generation. It runs in the
same Python venv as upstream Cognee so it can ``import cognee``
directly. See ``README.md`` for the architecture diagram and launch
order.

Run locally (from the Cognee-CodeGraph folder, inside the cognee
venv):

    python -m app.main

Or with explicit uvicorn:

    uvicorn app.main:app --host 0.0.0.0 --port 8093
"""

from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app._cognee_patches import apply_all as apply_cognee_patches
from app.routers import (
    fix_plan_router,
    graph_router,
    health_router,
    impact_router,
    ingest_router,
    pr_impact_router,
    symbols_router,
    ui_router,
)

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


# Apply cognee runtime patches at module-load time, BEFORE FastAPI is
# constructed and before uvicorn fires any lifespan / startup events.
# Mirrors Cognee-Migration's pattern so the litellm dimensions strip
# is in place even if uvicorn skips on_event hooks.
logger.info("[BOOT] Applying cognee runtime patches…")
apply_cognee_patches()


app = FastAPI(
    title="Cognee-CodeGraph",
    description=(
        "SDK-coupled sidecar service. Owns repo -> cognee-graph "
        "ingestion, impact analysis, and graph-evidenced fix-plan "
        "generation. Sister service to Cognee-Migration; same SDK "
        "ownership rules (cognee imports allowed HERE only, not in "
        "Cognee-Service)."
    ),
    version="0.1.0",
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(health_router)
app.include_router(ingest_router)
app.include_router(impact_router)
app.include_router(pr_impact_router)
app.include_router(fix_plan_router)
app.include_router(symbols_router)
app.include_router(graph_router)
# UI router last so its catch-all ``/`` redirect doesn't shadow API
# routes (FastAPI matches in registration order on conflicts).
app.include_router(ui_router)


@app.on_event("startup")
async def _on_startup() -> None:
    logger.info(
        "Cognee-CodeGraph starting — host=%s port=%d log_level=%s "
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
    # load time. Idempotent call here just to log a confirmation
    # line in the startup hook for operators grepping logs.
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
        # factory.
        workers=1,
    )
