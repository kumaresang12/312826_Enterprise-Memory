"""Liveness probe.

Kept intentionally dumb — it must NEVER touch the cognee SDK,
otherwise a half-broken upstream would mark the service unhealthy
during startup before users can even see the error in /docs.
"""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "cognee-migration"}
