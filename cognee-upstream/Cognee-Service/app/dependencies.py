"""FastAPI dependency-injection helpers."""

from __future__ import annotations

from app.services.cognee_client import CogneeClient

_cognee_client: CogneeClient | None = None


def get_cognee_client() -> CogneeClient:
    """Return the singleton ``CogneeClient`` for this process.

    Routers use this via ``Depends(get_cognee_client)`` so tests can
    swap the dependency with ``app.dependency_overrides``. The client
    owns a long-lived ``httpx.AsyncClient`` with a connection pool —
    use :func:`close_cognee_client` on app shutdown to release it.
    """
    global _cognee_client
    if _cognee_client is None:
        _cognee_client = CogneeClient()
    return _cognee_client


async def close_cognee_client() -> None:
    """Tear down the singleton ``CogneeClient`` and its HTTP pool.

    Idempotent — safe to call from multiple shutdown handlers / during
    test teardown. After this returns the next :func:`get_cognee_client`
    call constructs a fresh client (useful in tests that rebuild the
    app between cases).
    """
    global _cognee_client
    if _cognee_client is not None:
        await _cognee_client.aclose()
        _cognee_client = None
