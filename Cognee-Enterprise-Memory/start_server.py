"""Launch the Cognee Enterprise Memory service.

Usage:
    python start_server.py

Override host/port/workers via env vars (see .env.example):
    EM_HOST, EM_PORT, EM_UVICORN_WORKERS, EM_UVICORN_KEEP_ALIVE

NOTE: EM_UVICORN_WORKERS > 1 is NOT safe today — the local JSON
store (server/store.py) and the upstream JWT cache (server/upstream.py)
are in-process. For multi-worker, switch the store to SQLite and
share the JWT (e.g. via Redis) first.
"""
from __future__ import annotations

import uvicorn

from server.config import settings


if __name__ == "__main__":
    uvicorn.run(
        "server.main:app",
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
        workers=settings.uvicorn_workers,
        timeout_keep_alive=settings.uvicorn_keep_alive,
        reload=False,
    )
