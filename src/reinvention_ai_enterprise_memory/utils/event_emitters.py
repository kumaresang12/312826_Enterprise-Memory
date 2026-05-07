"""Reusable event emission helpers built on top of event_library."""

import logging
import uuid
from typing import Any

from fastapi import Request
from event_library import EventContext, send_event

logger = logging.getLogger(__name__)


def extract_tracking_headers(request: Request) -> dict[str, str | None]:
    """Extract common tracking values from incoming request headers."""
    trace_id = (
        request.headers.get("trace-id")
        or request.headers.get("x-trace-id")
        or str(uuid.uuid4())
    )
    product_caller = request.headers.get("x-productcaller") or request.headers.get(
        "x-product-caller"
    )
    transaction_id = request.headers.get("x-transactionid") or request.headers.get(
        "x-transaction-id"
    )

    return {
        "trace_id": trace_id,
        "product_caller": product_caller,
        "transaction_id": transaction_id,
    }


def extract_bearer_token(request: Request) -> str | None:
    """Extract bearer token from Authorization header if present."""
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header.split(" ", 1)[1].strip() or None
    return None


def build_event_context(
    request: Request | None = None,
    *,
    trace_id: str | None = None,
    status: str | None = None,
    actor_type: str = "user",
    source: str = "enterprise-memory-api",
    tenant_id: str | None = None,
    region: str | None = None,
    user_id: str | None = None,
    run_id: str | None = None,
) -> EventContext:
    """Build a default EventContext from request headers or explicit values."""
    jwt_token = None
    if request is not None:
        tenant_id = tenant_id or request.headers.get("tenant-id")
        region = region or request.headers.get("region") or request.headers.get("x-region")
        user_id = user_id or request.headers.get("x-user-id") or request.headers.get("user-id")
        run_id = run_id or request.headers.get("x-transactionid") or request.headers.get(
            "x-transaction-id"
        )
        jwt_token = extract_bearer_token(request)

    return EventContext(
        tenant_id=tenant_id,
        region=region,
        user_id=user_id,
        memory_id=None,
        trace_id=trace_id,
        run_id=run_id,
        actor_type=actor_type,
        status=status,
        source=source,
        jwt_token=jwt_token,
    )


async def emit_event(
    *,
    event_type: str,
    context: EventContext,
    payload: dict[str, Any],
    key: str,
) -> None:
    """Generic reusable event emitter with guarded failure handling."""
    try:
        await send_event(
            event_type=event_type,
            context=context,
            payload=payload,
            key=key,
        )
    except Exception as emit_error:  # noqa: BLE001
        logger.warning(
            "Failed to emit event '%s': %s",
            event_type,
            emit_error,
            exc_info=True,
        )
