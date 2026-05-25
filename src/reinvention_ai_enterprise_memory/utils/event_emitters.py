"""Reusable event emission helpers built on top of event_library."""

import logging
import uuid
from typing import Any
from contextvars import ContextVar, Token as ContextToken
from decimal import Decimal, InvalidOperation
import json
import time
from fastapi import Request,Response
from starlette.responses import Response as StarletteResponse
from event_library import EventContext, send_event

logger = logging.getLogger(__name__)
_EVENT_JWT_TOKEN: ContextVar[str | None] = ContextVar("event_jwt_token", default=None)


def set_event_jwt_token(jwt_token: str | None) -> ContextToken:
    """Set request-scoped JWT token for downstream event emissions."""
    return _EVENT_JWT_TOKEN.set(jwt_token)


def reset_event_jwt_token(token: ContextToken) -> None:
    """Reset request-scoped JWT token context after request completion."""
    _EVENT_JWT_TOKEN.reset(token)


def get_event_jwt_token() -> str | None:
    """Get the currently scoped JWT token for event propagation."""
    return _EVENT_JWT_TOKEN.get()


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
    classification_context = request.headers.get("classification-context") or request.headers.get("classification_context")
    language = request.headers.get("language")
    return {
        "trace_id": trace_id,
        "product_caller": product_caller,
        "transaction_id": transaction_id,
        "classification_context": classification_context,
        "language": language,
        "tenant_id": request.headers.get("tenant-id") or request.headers.get("tenant_id")
    }


def extract_bearer_token(request: Request) -> str | None:
    """Extract bearer token from Authorization header if present."""
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header.split(" ", 1)[1].strip() or None
    return None

async def _read_response_body(response) -> tuple[bytes, object]:
    """Consume the streaming body and return (raw_bytes, rebuilt_response)."""
    body_buffer = bytearray()

    # Streaming responses expose body_iterator (e.g., StreamingResponse).
    # Rebuilt plain Response instances expose body bytes directly.
    if hasattr(response, "body_iterator") and response.body_iterator is not None:
        async for chunk in response.body_iterator:
            body_buffer.extend(chunk)
    elif hasattr(response, "body"):
        existing_body = response.body
        if existing_body:
            body_buffer.extend(existing_body)

    body_bytes = bytes(body_buffer)

    # Rebuild the response so it can still be returned to the client
    # while preserving runtime-affecting attributes from the original
    # response (for example background tasks).
    rebuilt = StarletteResponse(
        content=body_bytes,
        status_code=response.status_code,
        media_type=getattr(response, "media_type", None),
        background=getattr(response, "background", None),
    )
    if hasattr(response, "charset"):
        rebuilt.charset = response.charset
    if hasattr(response, "raw_headers") and response.raw_headers is not None:
        rebuilt.raw_headers = list(response.raw_headers)
    elif hasattr(response, "headers") and response.headers is not None:
        rebuilt.headers.update(dict(response.headers))
    return body_bytes, rebuilt


def _safe_parse_response_payload(body_bytes: bytes, *, context: str) -> dict[str, Any]:
    """Best-effort JSON parsing for response payloads used in event emission."""
    if not body_bytes:
        return {}

    try:
        parsed = json.loads(body_bytes.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError, TypeError) as exc:
        logger.warning(
            "Failed to parse %s response body as JSON for event emission: %s",
            context,
            exc,
        )
        return {"raw_body": body_bytes.decode("utf-8", errors="replace")}

    if isinstance(parsed, dict):
        return parsed

    return {"raw_body": body_bytes.decode("utf-8", errors="replace")}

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
    memory_id: str | None = None,
    jwt_token: str | None = None,
) -> EventContext:
    """Build a default EventContext from request headers or explicit values."""
    if request is not None:
        tenant_id = tenant_id or request.headers.get("tenant-id")
        region = region or request.headers.get("region") or request.headers.get("x-region")
        user_id = user_id or request.headers.get("x-user-id") or request.headers.get("user-id")
        run_id = run_id or request.headers.get("x-transactionid") or request.headers.get(
            "x-transaction-id"
        )
        jwt_token = jwt_token or extract_bearer_token(request)

    if jwt_token is None:
        jwt_token = _EVENT_JWT_TOKEN.get()

    return EventContext(
        tenant_id=tenant_id,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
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


async def _emit_ingestion_lifecycle_event(
    *,
    event_type: str,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    status: str,
    actor_type: str,
    payload: dict[str, Any],
    key: str | None = None,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
    jwt_token: str | None = None,
) -> None:
    """Emit ingestion lifecycle event with consistent context contract."""
    await emit_event(
        event_type=event_type,
        context=build_event_context(
            tenant_id=tenant_id,
            trace_id=trace_id,
            run_id=transaction_id,
            actor_type=actor_type,
            status=status,
            source="enterprise-memory-api",
            region=region,
            user_id=user_id,
            memory_id=memory_id,
            jwt_token=jwt_token,
        ),
        payload=payload,
        key=key or trace_id or transaction_id or ingestion_id_or_default(payload),
    )


def ingestion_id_or_default(payload: dict[str, Any]) -> str:
    """Resolve a stable message key fallback from payload."""
    return str(payload.get("ingestion_id") or "unknown-ingestion")


def _build_ingestion_payload(
    *,
    description: str,
    severity: str,
    **fields: Any,
) -> dict[str, Any]:
    """Build a consistent event payload envelope for ingestion events."""
    return {
        "description": description,
        "severity": severity,
        **fields,
    }


def _build_event_payload(
    *,
    description: str,
    severity: str,
    **fields: Any,
) -> dict[str, Any]:
    """Build a consistent payload envelope for non-ingestion events."""
    return {
        "description": description,
        "severity": severity,
        **fields,
    }


def _format_token_cost(value: Any) -> str:
    """Return a plain decimal string for token cost values (no scientific notation)."""
    try:
        decimal_value = Decimal(str(value if value is not None else 0))
    except (InvalidOperation, ValueError, TypeError):
        decimal_value = Decimal("0")

    plain = format(decimal_value, "f")
    if "." in plain:
        plain = plain.rstrip("0").rstrip(".")
    return plain or "0"


async def emit_ingestion_custom_event(
    *,
    event_type: str,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    status: str,
    payload: dict[str, Any],
    actor_type: str = "user",
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
    jwt_token: str | None = None,
    key: str | None = None,
) -> None:
    """Emit an ingestion-scoped event using the shared ingestion lifecycle path."""
    await _emit_ingestion_lifecycle_event(
        event_type=event_type,
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        status=status,
        actor_type=actor_type,
        payload=payload,
        key=key,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        jwt_token=jwt_token,
    )


async def emit_tenant_config_not_found_event(
    *,
    tenant_id: str,
    classification_context: str,
    language: str,
    trace_id: str,
    transaction_id: str | None = None,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit tenant configuration not found event."""
    await emit_ingestion_custom_event(
        event_type="memory.tenant.config.not_found",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        status="failure",
        actor_type="user",
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="No tenant configuration found for given tenant_id and classification_context",
            severity="error",
            classification_context=classification_context,
            language=language,
        ),
    )


async def emit_api_request_received_event(
    *,
    request: Request,
    trace_id: str,
    product_caller: str | None,
) -> None:
    """Emit API request received event from middleware."""
    await emit_event(
        event_type="memory.api.request.received",
        context=build_event_context(
            request,
            trace_id=trace_id,
            status="success",
        ),
        payload=_build_event_payload(
            description="Incoming HTTP request received by the API",
            severity="info",
            http_method=request.method,
            path=request.url.path,
            product_caller=product_caller,
        ),
        key=trace_id,
    )


async def emit_api_response_sent_event(
    *,
    request: Request,
    trace_id: str,
    product_caller: str | None,
    status_code: int,
    duration_ms: int,
) -> None:
    """Emit API response sent event from middleware."""
    await emit_event(
        event_type="memory.api.response.sent",
        context=build_event_context(
            request,
            trace_id=trace_id,
            status="success" if status_code < 400 else "failure",
        ),
        payload=_build_event_payload(
            description="HTTP response sent to the client",
            severity="info",
            http_method=request.method,
            path=request.url.path,
            status_code=status_code,
            duration_ms=duration_ms,
            product_caller=product_caller,
        ),
        key=trace_id,
    )


async def emit_auth_token_failed_event(
    *,
    request: Request,
    trace_id: str,
    error_reason: str,
) -> None:
    """Emit auth token validation failure event."""
    await emit_event(
        event_type="memory.auth.token.failed",
        context=build_event_context(
            request,
            trace_id=trace_id,
            status="failure",
        ),
        payload=_build_event_payload(
            description="JWT/OAuth token validation failed",
            severity="error",
            endpoint=request.url.path,
            error_reason=error_reason,
            trace_id=trace_id,
        ),
        key=trace_id,
    )


async def emit_minio_upload_completed_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    ingestion_id: str,
    minio_path: str,
    file_size_bytes: int,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit MinIO upload completed event for ingestion pipeline observability."""
    await _emit_ingestion_lifecycle_event(
        event_type="memory.ingestion.minio.upload.completed",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        status="success",
        actor_type="user",
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_ingestion_payload(
            description="Document file successfully uploaded to MinIO object storage",
            severity="info",
            ingestion_id=ingestion_id,
            minio_path=minio_path,
            file_size_bytes=file_size_bytes,
        ),
    )


async def emit_kafka_event_published_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    ingestion_id: str,
    kafka_topic: str,
    partition: int,
    offset: int,
    retry_count: int,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit successful Kafka publish event for async ingestion dispatch."""
    await _emit_ingestion_lifecycle_event(
        event_type="memory.ingestion.kafka.event.published",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        status="success",
        actor_type="system",
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_ingestion_payload(
            description="DOCUMENT_INGESTION event published to Kafka topic for async processing",
            severity="info",
            ingestion_id=ingestion_id,
            kafka_topic=kafka_topic,
            partition=partition,
            offset=offset,
            retry_count=retry_count,
        ),
    )


async def emit_kafka_publish_failed_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    ingestion_id: str,
    kafka_topic: str,
    error: str,
    fallback_mode: str,
    retry_count: int,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit Kafka publish failure event for ingestion dispatch failures."""
    await _emit_ingestion_lifecycle_event(
        event_type="memory.ingestion.kafka.publish.failed",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        status="failure",
        actor_type="system",
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_ingestion_payload(
            description="Failed to publish ingestion event to Kafka due to broker unavailability or timeout",
            severity="error",
            ingestion_id=ingestion_id,
            kafka_topic=kafka_topic,
            error=error,
            fallback_mode=fallback_mode,
            retry_count=retry_count,
        ),
    )


async def emit_kafka_event_consumed_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    ingestion_id: str,
    kafka_topic: str,
    consumer_group: str,
    retry_count: int,
    partition: int | None = None,
    offset: int | None = None,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit Kafka consumer pickup event before document processing begins."""
    payload: dict[str, Any] = _build_ingestion_payload(
        description="Kafka consumer picked up DOCUMENT_INGESTION event for processing",
        severity="info",
        ingestion_id=ingestion_id,
        kafka_topic=kafka_topic,
        consumer_group=consumer_group,
        retry_count=retry_count,
    )
    if partition is not None:
        payload["partition"] = partition
    if offset is not None:
        payload["offset"] = offset

    await _emit_ingestion_lifecycle_event(
        event_type="memory.ingestion.kafka.event.consumed",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        status="success",
        actor_type="system",
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=payload,
    )


async def emit_document_parsing_completed_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    ingestion_id: str,
    file_format: str,
    page_count: int,
    char_count: int,
    region: str | None = None,
    user_id: str | None = "system",
    memory_id: str | None = None,
) -> None:
    """Emit successful document parsing event with extraction statistics."""
    await _emit_ingestion_lifecycle_event(
        event_type="memory.ingestion.document.parsing.completed",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        status="success",
        actor_type="system",
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_ingestion_payload(
            description="Text successfully extracted from document",
            severity="info",
            ingestion_id=ingestion_id,
            file_format=file_format,
            page_count=page_count,
            char_count=char_count,
        ),
    )


async def emit_document_parsing_failed_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    ingestion_id: str,
    filename: str,
    file_format: str,
    error: str,
    region: str | None = None,
    user_id: str | None = "system",
    memory_id: str | None = None,
) -> None:
    """Emit failed document parsing event with parse error details."""
    await _emit_ingestion_lifecycle_event(
        event_type="memory.ingestion.document.parsing.failed",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        status="failure",
        actor_type="system",
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_ingestion_payload(
            description="Document parsing failed due to format error or corrupted file",
            severity="error",
            ingestion_id=ingestion_id,
            filename=filename,
            file_format=file_format,
            error=error,
        ),
    )


async def emit_chunking_completed_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    ingestion_id: str,
    chunking_strategy: str,
    chunk_count: int,
    region: str | None = None,
    user_id: str | None = "system",
    memory_id: str | None = None,
) -> None:
    """Emit completed chunking event with strategy and chunk count."""
    await _emit_ingestion_lifecycle_event(
        event_type="memory.ingestion.chunking.completed",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        status="success",
        actor_type="system",
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_ingestion_payload(
            description="Document text split into chunks using configured chunking strategy",
            severity="info",
            ingestion_id=ingestion_id,
            chunking_strategy=chunking_strategy,
            chunk_count=chunk_count,
        ),
    )


async def emit_embedding_completed_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    ingestion_id: str,
    chunk_count: int,
    embedding_model: str,
    latency_ms: int,
    region: str | None = None,
    user_id: str | None = "system",
    memory_id: str | None = None,
) -> None:
    """Emit successful embedding generation event with latency metric."""
    await _emit_ingestion_lifecycle_event(
        event_type="memory.ingestion.embedding.completed",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        status="success",
        actor_type="system",
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_ingestion_payload(
            description="Vector embeddings generated for all document chunks via LiteLLM",
            severity="info",
            ingestion_id=ingestion_id,
            chunk_count=chunk_count,
            embedding_model=embedding_model,
            latency_ms=latency_ms,
        ),
    )


async def emit_embedding_failed_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    ingestion_id: str,
    embedding_model: str,
    error: str,
    region: str | None = None,
    user_id: str | None = "system",
    memory_id: str | None = None,
) -> None:
    """Emit failed embedding generation event with LiteLLM error details."""
    await _emit_ingestion_lifecycle_event(
        event_type="memory.ingestion.embedding.failed",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        status="failure",
        actor_type="system",
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_ingestion_payload(
            description="Embedding generation failed due to LiteLLM proxy error",
            severity="error",
            ingestion_id=ingestion_id,
            embedding_model=embedding_model,
            error=error,
        ),
    )


async def emit_ingestion_completed_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    ingestion_id: str,
    chunk_count: int,
    total_latency_ms: int,
    classification_context: str,
    language: str,
    region: str | None = None,
    user_id: str | None = "system",
    memory_id: str | None = None,
) -> None:
    """Emit full ingestion pipeline completion event."""
    await _emit_ingestion_lifecycle_event(
        event_type="memory.ingestion.completed",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        status="success",
        actor_type="system",
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_ingestion_payload(
            description="Document fully processed and stored in vector store",
            severity="info",
            ingestion_id=ingestion_id,
            chunk_count=chunk_count,
            total_latency_ms=total_latency_ms,
            classification_context=classification_context,
            language=language,
        ),
    )


async def emit_ingestion_failed_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    ingestion_id: str,
    failed_step: str,
    error: str,
    retry_count: int,
    region: str | None = None,
    user_id: str | None = "system",
    memory_id: str | None = None,
) -> None:
    """Emit ingestion pipeline failure event with failed step details."""
    await _emit_ingestion_lifecycle_event(
        event_type="memory.ingestion.failed",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        status="failure",
        actor_type="system",
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_ingestion_payload(
            description="Document ingestion pipeline failed at a processing step",
            severity="error",
            ingestion_id=ingestion_id,
            failed_step=failed_step,
            error=error,
            retry_count=retry_count,
        ),
    )


async def emit_ingestion_dlq_routed_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    ingestion_id: str,
    retry_count: int,
    max_retries: int,
    dlq_topic: str,
    last_error: str,
    region: str | None = None,
    user_id: str | None = "system",
    memory_id: str | None = None,
) -> None:
    """Emit event when ingestion is moved to DLQ after max retries."""
    await _emit_ingestion_lifecycle_event(
        event_type="memory.ingestion.dlq.routed",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        status="failure",
        actor_type="system",
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_ingestion_payload(
            description="Ingestion event moved to Dead Letter Queue after max retries exceeded",
            severity="error",
            ingestion_id=ingestion_id,
            retry_count=retry_count,
            max_retries=max_retries,
            dlq_topic=dlq_topic,
            last_error=last_error,
        ),
    )


async def emit_ingestion_amendment_detected_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    ingestion_id: str,
    document_id: str,
    new_version: int,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit event when ingestion is identified as amendment flow."""
    await _emit_ingestion_lifecycle_event(
        event_type="memory.ingestion.amendment.detected",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        status="success",
        actor_type="user",
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_ingestion_payload(
            description="Ingestion identified as an amendment to an existing document",
            severity="info",
            ingestion_id=ingestion_id,
            document_id=document_id,
            new_version=new_version,
        ),
    )


async def emit_retrieval_custom_event(
    *,
    event_type: str,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    payload: dict[str, Any],
    status: str = "success",
    actor_type: str = "user",
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
    jwt_token: str | None = None,
    key: str | None = None,
) -> None:
    """Emit retrieval-scoped event using shared context and guarded event emission."""
    await emit_event(
        event_type=event_type,
        context=build_event_context(
            tenant_id=tenant_id,
            trace_id=trace_id,
            run_id=transaction_id,
            actor_type=actor_type,
            status=status,
            source="enterprise-memory-api",
            region=region,
            user_id=user_id,
            memory_id=memory_id,
            jwt_token=jwt_token,
        ),
        payload=payload,
        key=key or trace_id or transaction_id or "retrieval",
    )


async def emit_retrieval_cache_hit_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    query_hash: str,
    cache_latency_ms: int,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit retrieval cache hit event."""
    await emit_retrieval_custom_event(
        event_type="memory.retrieval.cache.hit",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="Redis cache returned results for query, skipping Milvus search",
            severity="info",
            query_hash=query_hash,
            cache_latency_ms=cache_latency_ms,
        ),
    )


async def emit_retrieval_cache_miss_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    query_hash: str,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit retrieval cache miss event."""
    await emit_retrieval_custom_event(
        event_type="memory.retrieval.cache.miss",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="No cached result found for query, triggering Milvus vector search",
            severity="info",
            query_hash=query_hash,
        ),
    )


async def emit_retrieval_vector_search_executed_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    collection_name: str,
    retrieval_method: str,
    top_k: int,
    result_count: int,
    latency_ms: int,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit retrieval vector search executed event."""
    await emit_retrieval_custom_event(
        event_type="memory.retrieval.vector_search.executed",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="Milvus vector search executed against the resolved collection",
            severity="info",
            collection_name=collection_name,
            retrieval_method=retrieval_method,
            top_k=top_k,
            result_count=result_count,
            latency_ms=latency_ms,
        ),
    )


async def emit_retrieval_deduplication_completed_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    input_chunk_count: int,
    output_chunk_count: int,
    removed_count: int,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit retrieval deduplication completed event."""
    await emit_retrieval_custom_event(
        event_type="memory.retrieval.deduplication.completed",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="Near-duplicate chunks removed from retrieval results",
            severity="info",
            input_chunk_count=input_chunk_count,
            output_chunk_count=output_chunk_count,
            removed_count=removed_count,
        ),
    )


async def emit_retrieval_reranking_executed_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    input_chunk_count: int,
    output_chunk_count: int,
    latency_ms: int,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit retrieval reranking executed event."""
    await emit_retrieval_custom_event(
        event_type="memory.retrieval.reranking.executed",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="LLM-based relevance reranking applied to retrieval results",
            severity="info",
            input_chunk_count=input_chunk_count,
            output_chunk_count=output_chunk_count,
            latency_ms=latency_ms,
        ),
    )


async def emit_retrieval_llm_summary_generated_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    chunk_count: int,
    llm_model: str,
    latency_ms: int,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit retrieval LLM summary generated event."""
    await emit_retrieval_custom_event(
        event_type="memory.retrieval.llm_summary.generated",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="LLM synthesized an answer from top retrieved chunks",
            severity="info",
            chunk_count=chunk_count,
            llm_model=llm_model,
            latency_ms=latency_ms,
        ),
    )


async def emit_retrieval_result_cached_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    query_hash: str,
    result_count: int,
    cache_store_latency_ms: int,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit retrieval result cached event when results are stored in Redis."""
    await emit_retrieval_custom_event(
        event_type="memory.retrieval.result.cached",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="Retrieval results stored in Redis cache for future queries",
            severity="info",
            query_hash=query_hash,
            result_count=result_count,
            cache_store_latency_ms=cache_store_latency_ms,
        ),
    )


async def emit_retrieval_completed_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    query_hash: str,
    result_count: int,
    total_latency_ms: int,
    cache_used: bool,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit retrieval completed event for successful end-to-end pipeline execution."""
    await emit_retrieval_custom_event(
        event_type="memory.retrieval.completed",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="Full retrieval pipeline completed successfully",
            severity="info",
            query_hash=query_hash,
            result_count=result_count,
            cache_used=cache_used,
            total_latency_ms=total_latency_ms,
        ),
    )


async def emit_retrieval_failed_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    query_hash: str,
    failed_step: str,
    error: str,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit retrieval failed event when any retrieval step errors out."""
    await emit_retrieval_custom_event(
        event_type="memory.retrieval.failed",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        status="failure",
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="Retrieval pipeline failed at a processing step",
            severity="error",
            query_hash=query_hash,
            failed_step=failed_step,
            error=error,
        ),
    )


async def emit_arc_query_optimized_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    original_query_hash: str,
    optimized_query_count: int,
    latency_ms: int,
    optimization_status: str,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit ARC Step 1 query optimization event."""
    await emit_retrieval_custom_event(
        event_type="memory.arc.query.optimized",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="ARC Step 1: LLM rewrote query to improve entity matching",
            severity="info",
            original_query_hash=original_query_hash,
            optimized_query_count=optimized_query_count,
            optimization_status=optimization_status,
            latency_ms=latency_ms,
        ),
    )


async def emit_arc_vector_retrieved_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    sub_query_count: int,
    collection_count: int,
    result_count: int,
    latency_ms: int,
    collection_name: str,
    retrieval_method: str,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit ARC Step 2 vector retrieval event."""
    await emit_retrieval_custom_event(
        event_type="memory.arc.vector.retrieved",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="ARC Step 2: Batch embedding and parallel Milvus search across sub-queries",
            severity="info",
            sub_query_count=sub_query_count,
            collection_count=collection_count,
            collection_name=collection_name,
            retrieval_method=retrieval_method,
            result_count=result_count,
            latency_ms=latency_ms,
        ),
    )


async def emit_arc_entity_identified_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    entity_count: int,
    source_ids: list[str],
    latency_ms: int,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit ARC Step 3 entity identification event."""
    await emit_retrieval_custom_event(
        event_type="memory.arc.entity.identified",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="ARC Step 3: Chunks grouped by source_id to identify candidate solutions/assets",
            severity="info",
            entity_count=entity_count,
            source_ids=source_ids,
            latency_ms=latency_ms,
        ),
    )


async def emit_arc_entity_selected_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    candidate_count: int,
    selected_count: int,
    selected_entity_ids: list[str],
    selection_method: str,
    latency_ms: int,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit ARC Step 4 entity selection event."""
    await emit_retrieval_custom_event(
        event_type="memory.arc.entity.selected",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="ARC Step 4: LLM selected best-matching entities from candidates",
            severity="info",
            candidate_count=candidate_count,
            selected_count=selected_count,
            selected_entity_ids=selected_entity_ids,
            selection_method=selection_method,
            latency_ms=latency_ms,
        ),
    )


async def emit_arc_companion_loaded_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    entity_count: int,
    loaded_fields: list[str],
    total_tokens_loaded: int,
    latency_ms: int,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit ARC Step 5 companion data loading event."""
    await emit_retrieval_custom_event(
        event_type="memory.arc.companion.loaded",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="ARC Step 5: Solution metadata, offerings, and contacts loaded for selected entities",
            severity="info",
            entity_count=entity_count,
            loaded_fields=loaded_fields,
            total_tokens_loaded=total_tokens_loaded,
            latency_ms=latency_ms,
        ),
    )


async def emit_arc_companion_summarized_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    summary_char_length: int,
    summarized_entity_count: int,
    latency_ms: int,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit ARC Step 6 companion summary event."""
    await emit_retrieval_custom_event(
        event_type="memory.arc.companion.summarized",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="ARC Step 6: LLM synthesized companion data into a structured summary",
            severity="info",
            summary_char_length=summary_char_length,
            summarized_entity_count=summarized_entity_count,
            latency_ms=latency_ms,
        ),
    )


async def emit_arc_result_packaged_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    entity_count: int,
    total_pipeline_latency_ms: int,
    result_size_bytes: int,
    warnings_count: int,
    latency_ms: int,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit ARC Step 7 result packaging event."""
    await emit_retrieval_custom_event(
        event_type="memory.arc.result.packaged",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="ARC Step 7: Final result assembled with full pipeline metadata",
            severity="info",
            entity_count=entity_count,
            total_pipeline_latency_ms=total_pipeline_latency_ms,
            result_size_bytes=result_size_bytes,
            warnings_count=warnings_count,
            latency_ms=latency_ms,
        ),
    )



async def emit_llm_answer_token_usage_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    llm_model: str,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int,
    total_token_cost: str,
    latency_ms: int,
    confidence_score: float | None = None,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit token usage for retrieval answer generation."""
    await emit_retrieval_custom_event(
        event_type="memory.llm.answer.token_usage",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="Token usage consumed by LLM answer generation during retrieval",
            severity="info",
            purpose="answer_generation",
            llm_model=llm_model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            total_token_cost=_format_token_cost(total_token_cost),
            latency_ms=latency_ms,
            confidence_score=round(confidence_score, 2) if confidence_score is not None else None,
        ),
    )


async def emit_llm_rerank_token_usage_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    llm_model: str,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int,
    total_token_cost: str,
    latency_ms: int,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit token usage for LLM-based chunk reranking."""
    await emit_retrieval_custom_event(
        event_type="memory.llm.rerank.token_usage",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="Token usage consumed by LLM-based chunk reranking",
            severity="info",
            purpose="chunk_reranking",
            llm_model=llm_model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            total_token_cost=_format_token_cost(total_token_cost),
            latency_ms=latency_ms,
        ),
    )


async def emit_arc_query_optimizer_token_usage_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    llm_model: str,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int,
    total_token_cost: str,
    latency_ms: int,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit token usage for ARC query optimization LLM call."""
    await emit_retrieval_custom_event(
        event_type="memory.arc.query_optimizer.token_usage",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="Token usage consumed by ARC Step 1 query rewriting LLM call",
            severity="info",
            purpose="arc_query_optimization",
            llm_model=llm_model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            total_token_cost=_format_token_cost(total_token_cost),
            latency_ms=latency_ms,
        ),
    )


async def emit_arc_entity_selector_token_usage_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    llm_model: str,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int,
    total_token_cost: str,
    latency_ms: int,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit token usage for ARC entity selection LLM call."""
    await emit_retrieval_custom_event(
        event_type="memory.arc.entity_selector.token_usage",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="Token usage consumed by ARC Step 4 entity selection LLM call",
            severity="info",
            purpose="arc_entity_selection",
            llm_model=llm_model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            total_token_cost=_format_token_cost(total_token_cost),
            latency_ms=latency_ms,
        ),
    )


async def emit_method_one_sa_token_usage_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    llm_model: str,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int,
    total_token_cost: str,
    latency_ms: int,
    region: str | None = None,
    user_id: str | None = None,
    memory_id: str | None = None,
) -> None:
    """Emit token usage for Method One SA selection LLM call."""
    await emit_retrieval_custom_event(
        event_type="memory.method_one.sa.token_usage",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="Token usage consumed by Method One Standard Approach selection LLM call",
            severity="info",
            purpose="method_one_sa_selection",
            llm_model=llm_model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            total_token_cost=_format_token_cost(total_token_cost),
            latency_ms=latency_ms,
        ),
    )


async def emit_embedding_token_usage_event(
    *,
    tenant_id: str,
    trace_id: str | None,
    transaction_id: str | None,
    llm_model: str,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int,
    total_token_cost: str,
    latency_ms: int,
    purpose: str = "ingestion_embedding",
    region: str | None = None,
    user_id: str | None = "system",
    memory_id: str | None = None,
) -> None:
    """Emit token usage for LiteLLM embedding generation."""
    await emit_retrieval_custom_event(
        event_type="memory.llm.embedding.token_usage",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        actor_type="system",
        region=region,
        user_id=user_id,
        memory_id=memory_id,
        payload=_build_event_payload(
            description="Token usage consumed by embedding generation via LiteLLM proxy",
            severity="info",
            purpose=purpose,
            llm_model=llm_model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            total_token_cost=_format_token_cost(total_token_cost),
            latency_ms=latency_ms,
        ),
    )


async def emit_project_init_requested_event(*,
    request: Request,
    trace_id: str,
    product_caller: str | None,
    classification_context:str |None,
    transaction_id: str |None,
    language: str |None):
    tenant_id = request.headers.get("tenant-id")
    try:
        project_name = (await request.json()).get("project_name")
    except Exception as e:
        logger.warning(f"Failed to extract project_name from request body in logging: {e}")
        project_name = None
    await _emit_ingestion_lifecycle_event(
        event_type="memory.project.init.requested",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        status="success",
        actor_type="user",
        payload={
            "description": "Project Initialization requested with a dedicated Milvus collection",
            "severity": "info",
            "project_name": project_name,
            "classification_context": classification_context,
            "language": language,
            "product_caller": product_caller,
            "transaction_id": transaction_id,
        },
        key=trace_id,
    )
async def emit_project_init_response_event(*,
    response: Response,
    request: Request,
    start_time: float,
    trace_id: str,
    product_caller: str | None,
    transaction_id: str | None,
    classification_context: str | None,
    language: str | None) -> Response:
    tenant_id = request.headers.get("tenant-id")
    body_bytes, response = await _read_response_body(response)
    response_payload = _safe_parse_response_payload(
        body_bytes,
        context="project init",
    )
    if response.status_code>=400:
        duration_ms = (time.time() - start_time) * 1000
        logger.error(
                f"PROJECT INIT RESPONSE - {request.method} {request.url.path} | "
                f"status={response.status_code} | "
                f"duration={duration_ms:.2f}ms | "
                f"trace_id={trace_id} | "
                f"product_caller={product_caller or 'N/A'} | "
                f"transaction_id={transaction_id or 'N/A'}"
            )
        if response.status_code==409:
            detail_data = response_payload.get("detail")
            if isinstance(detail_data, dict):
                error_message = detail_data.get("message", "")
                rollback_triggered = bool(detail_data.get("rollback_triggered"))
                rolled_back_collection_name = detail_data.get("milvus_collection_name")
            else:
                error_message = str(detail_data or "")
                rollback_triggered = "Milvus collection has been rolled back" in error_message
                rolled_back_collection_name = None

            if rollback_triggered:
                await _emit_ingestion_lifecycle_event(
                    event_type="memory.project.milvus_collection.dropped",
                    tenant_id=tenant_id,
                    trace_id=trace_id,
                    transaction_id=transaction_id,
                    status="failure",
                    actor_type="user",
                    payload={
                        "description": "Milvus collection dropped during project init rollback",
                        "severity": "warning",
                        "project_name": response_payload.get("project_name"),
                        "classification_context": classification_context,
                        "language": request.headers.get("language"),
                        "product_caller": product_caller,
                        "transaction_id": transaction_id,
                        "collection_name": rolled_back_collection_name,
                        "error": error_message,
                    },
                    key=trace_id,
                )

            await _emit_ingestion_lifecycle_event(
                event_type="memory.project.duplicate.detected",
                tenant_id=tenant_id,

                trace_id=trace_id,

                transaction_id=transaction_id,

                status="failure",

                actor_type="user",
                payload={
                    "description": "Project name already exists for this tenant and context",
                    "severity": "warning",
                    "project_name": response_payload.get("project_name"),
                    "classification_context": classification_context,
                    "language": request.headers.get("language"),
                    "product_caller": product_caller,
                    "transaction_id": transaction_id,
                },
                key=trace_id,
            )
            
        else:
            detail_data = response_payload.get("detail")
            if isinstance(detail_data, dict):
                error_message = detail_data.get("message", "")
                rollback_triggered = bool(detail_data.get("rollback_triggered"))
                rolled_back_collection_name = detail_data.get("milvus_collection_name")
            else:
                error_message = str(detail_data or "")
                rollback_triggered = "Milvus collection has been rolled back" in error_message
                rolled_back_collection_name = None

            if rollback_triggered:
                await _emit_ingestion_lifecycle_event(
                    event_type="memory.project.milvus_collection.dropped",
                    tenant_id=tenant_id,

                    trace_id=trace_id,

                    transaction_id=transaction_id,

                    status="failure",

                    actor_type="user",
                    payload={
                        "description": "Milvus collection dropped during project init rollback",
                        "severity": "warning",
                        "project_name": response_payload.get("project_name"),
                        "classification_context": classification_context,
                        "language": request.headers.get("language"),
                        "product_caller": product_caller,
                        "transaction_id": transaction_id,
                        "collection_name": rolled_back_collection_name,
                        "error": error_message,
                    },
                    key=trace_id,
                )

            await _emit_ingestion_lifecycle_event(
                event_type="memory.project.init.failed",
                tenant_id=tenant_id,

                trace_id=trace_id,

                transaction_id=transaction_id,

                status="failure",

                actor_type="user",
                payload={
                    "description": "Project initialization failed",
                    "severity": "error",
                    "project_name": response_payload.get("project_name"),
                    "classification_context": classification_context,
                    "language": request.headers.get("language"),
                    "product_caller": product_caller,
                    "transaction_id": transaction_id,
                    "error": error_message,
                    "rollback_triggered": rollback_triggered,
                    "rolled_back_collection_name": rolled_back_collection_name,
                },
                key=trace_id,
            )
            
    else:
        # response_payload = json.loads(body_bytes.decode("utf-8")) if body_bytes else {}
        if response_payload.get("milvus_collection_name"):
            duration_ms = (time.time() - start_time) * 1000
            logger.info(
                    f"PROJECT INIT RESPONSE - {request.method} {request.url.path} | "
                    f"status={response.status_code} | "
                    f"duration={duration_ms:.2f}ms | "
                    f"trace_id={trace_id} | "
                    f"product_caller={product_caller or 'N/A'} | "
                    f"transaction_id={transaction_id or 'N/A'}"
                )
            collection_name=response_payload.get("milvus_collection_name")
            try:
                success_project_name = (await request.json()).get("project_name")
            except Exception as e:
                logger.warning(f"Failed to extract project_name in success event: {e}")
                success_project_name = None
            await _emit_ingestion_lifecycle_event(
                event_type="memory.project.milvus_collection.created",
                tenant_id=tenant_id,

                trace_id=trace_id,

                transaction_id=transaction_id,

                status="success",

                actor_type="user",
                payload={
                    "description": "Dedicated Milvus collection created for project isolation",
                    "severity": "info",
                    "project_name": success_project_name,
                    "classification_context": classification_context,
                    "language": request.headers.get("language"),
                    "product_caller": product_caller,
                    "transaction_id": transaction_id,
                    "collection_name": collection_name,
                    "project_id": response_payload.get("project_id"),
                },
                key=trace_id,
            )
    return response

async def emit_method_one_retrieval_started_event(*,
    request: Request,
    trace_id: str,
    tenant_id:str,
    product_caller: str | None,
    transaction_id: str | None,):
    logger.info(
        f"METHOD ONE RETRIEVAL STARTED - {request.method} {request.url.path} | "
        f"trace_id={trace_id} | "
        f"product_caller={product_caller or 'N/A'} | "
        f"transaction_id={transaction_id or 'N/A'}",
    )
    await emit_retrieval_custom_event(
        event_type="memory.method_one.retrieval.started",
        tenant_id=tenant_id,
        trace_id=trace_id,
        transaction_id=transaction_id,
        payload={
            "description": "Two phase standard approach (SA) selection initiated",
            "severity": "info",
            "product_caller": product_caller,
            "transaction_id": transaction_id,
        },
        key=trace_id,
    )
async def emit_method_one_sa_selected_event(*,
    request: Request,
    response: Response,
    trace_id: str,
    tenant_id: str,
    product_caller: str | None,
    transaction_id: str | None,
):
    logger.info(
        f"METHOD ONE SA SELECTED - {request.method} {request.url.path} | "
        f"trace_id={trace_id} | "
        f"product_caller={product_caller or 'N/A'} | "
        f"transaction_id={transaction_id or 'N/A'}",
    )
    body_bytes, response = await _read_response_body(response)
    response_payload = _safe_parse_response_payload(
        body_bytes,
        context="method one SA selection",
    )
    if response_payload.get("selected_sa"):
        await emit_retrieval_custom_event(
            event_type="memory.method_one.sa.selected",
            tenant_id=tenant_id,
            trace_id=trace_id,
            transaction_id=transaction_id,
            payload={
                "description":"Standard approach selected from candidates for methodOne retrieval",
                "severity": "info",
                "product_caller": product_caller,
                "transaction_id": transaction_id,
            },
            key=trace_id,
        )
    return response
    
async def emit_method_one_retrieval_completed_event(*,
    request: Request,
    response: Response,
    trace_id: str,
    tenant_id: str,
    product_caller: str | None,
    transaction_id: str | None,
):
    logger.info(
        f"METHOD ONE RETRIEVAL COMPLETED - {request.method} {request.url.path} | "
        f"trace_id={trace_id} | "
        f"product_caller={product_caller or 'N/A'} | "
        f"transaction_id={transaction_id or 'N/A'}",
    )
    body_bytes, response = await _read_response_body(response)
    response_payload = _safe_parse_response_payload(
        body_bytes,
        context="method one retrieval completion",
    )
    retrieval_latency_ms = (response_payload.get("metadata") or {}).get("retrieval_latency_ms")
    result_count = response_payload.get("total_results")
    if response_payload.get("selected_sa") and response_payload.get("sa_plan"):
        await emit_retrieval_custom_event(
            event_type="memory.method_one.retrieval.completed",
            tenant_id=tenant_id,
            trace_id=trace_id,
            transaction_id=transaction_id,
            payload={
                "description":"Method One full pipeline retrieval completed",
                "severity": "info",
                "product_caller": product_caller,
                "transaction_id": transaction_id,
                "retrieval_latency_ms": retrieval_latency_ms,
                "result_count": result_count,
            },
            key=trace_id,
        )
    return response