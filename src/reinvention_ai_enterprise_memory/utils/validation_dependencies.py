"""
FastAPI Dependencies for Input Validation
Centralized validation for common headers and parameters
Production-grade security implementation
"""

import logging

from fastapi import Depends, Header, HTTPException
from src.reinvention_ai_enterprise_memory.utils.validator import InputValidator

logger = logging.getLogger(__name__)


async def validate_tenant_headers(
    tenant_id: str = Header(..., alias="tenant-id", description="Unique tenant identifier", examples={"default": {"value": "emtenant1"}}),
    classification_context: str = Header(
        ...,
        alias="classification-context",
        description="Header classification_context: Document/business type (sop, rfp, policy, method1, arc, mmd, etc.). Used for tenant-level data routing. Distinct from token classification_context which is access-level control.",
        examples={"default": {"value": "sop"}},
    ),
    language: str = Header(
        ..., alias="language", description="ISO 639-1 language code (e.g., en, es)", examples={"default": {"value": "en"}}
    ),
) -> dict:
    """
    Validate required tenant headers with comprehensive security checks

    Note:
        The tenant-id header is accepted for API contract compatibility and request
        metadata, but it is not the authoritative tenant-routing value for ingestion
        or retrieval. Those flows derive tenant_id from token claims downstream.
        Because of that, tenant-id is intentionally not validated here against a
        tenant registry or token-derived realm_id.

    Args:
        tenant_id: Tenant identifier from header
        classification_context: Header classification_context from header (e.g. sop, arc, mmd for business/document routing at tenant level)
        language: Language code from header

    Returns:
        Dict with validated header values

    Raises:
        HTTPException: If validation fails (400 Bad Request)

    Example:
        headers = Depends(validate_tenant_headers)
        tenant_id = headers["tenant_id"]
    """
    try:
        validated = {
            # Keep tenant-id as request metadata only. Business tenant routing is
            # resolved later from token claims, so no tenant-value validation is
            # enforced at this header-validation layer.
            "tenant_id": tenant_id.strip(),
            # Header classification_context: business/document type (sop, arc, mmd) for
            # tenant-level data partitioning. Not the token access-level classification.
            "classification_context": InputValidator.validate_classification_context(
                classification_context
            ),
            "language": InputValidator.validate_language(language),
        }

        # Log sanitized values
        logger.debug(
            f"Validated tenant headers - "
            f"tenant: {InputValidator.sanitize_for_logging(validated['tenant_id'])}, "
            f"context: {validated['classification_context']}, "
            f"language: {validated['language']}"
        )

        return validated

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error validating tenant headers: {e}", exc_info=True)
        raise HTTPException(status_code=400, detail="Invalid tenant headers provided")


async def validate_optional_headers(
    trace_id: str | None = Header(
        None, alias="trace-id", description="Trace identifier for request tracking"
    ),
    product_caller: str | None = Header(
        None, alias="x-productCaller", description="Product caller identifier"
    ),
    transaction_id: str | None = Header(
        None, alias="x-transactionId", description="Transaction identifier"
    ),
) -> dict:
    """
    Validate optional headers with security checks

    Args:
        trace_id: Optional trace identifier
        product_caller: Optional product caller identifier
        transaction_id: Optional transaction identifier

    Returns:
        Dict with validated optional header values (None if not provided)

    Raises:
        HTTPException: If validation fails (400 Bad Request)

    Example:
        optional = Depends(validate_optional_headers)
        trace_id = optional["trace_id"]
    """
    try:
        validated = {
            "trace_id": InputValidator.validate_trace_id(trace_id) if trace_id else None,
            "product_caller": InputValidator.validate_product_caller(product_caller),
            "transaction_id": InputValidator.validate_optional_identifier(
                transaction_id, "x-transactionId"
            )
            if transaction_id
            else None,
        }

        if any(validated.values()):
            logger.debug(
                f"Optional headers provided - "
                f"trace_id: {bool(validated['trace_id'])}, "
                f"product_caller: {bool(validated['product_caller'])}, "
                f"transaction_id: {bool(validated['transaction_id'])}"
            )

        return validated

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error validating optional headers: {e}", exc_info=True)
        raise HTTPException(status_code=400, detail="Invalid optional headers provided")


async def validate_ingestion_headers(
    tenant_headers: dict = Depends(validate_tenant_headers),
    optional_headers: dict = Depends(validate_optional_headers),
) -> dict:
    """
    Combined validation for ingestion endpoint headers

    Note:
        tenant_headers["tenant_id"] remains request metadata here. Ingestion later
        resolves the effective tenant from token claims.

    Returns:
        Dict with all validated headers combined
    """
    return {**tenant_headers, **optional_headers}


async def validate_retrieval_headers(
    tenant_headers: dict = Depends(validate_tenant_headers),
    optional_headers: dict = Depends(validate_optional_headers),
) -> dict:
    """
    Combined validation for retrieval endpoint headers

    Note:
        tenant_headers["tenant_id"] remains request metadata here. Retrieval later
        resolves the effective tenant from token claims.

    Returns:
        Dict with all validated headers combined
    """
    return {**tenant_headers, **optional_headers}




def create_validation_context(headers: dict, operation: str) -> dict:
    """
    Create a validation context with sanitized values for logging

    Args:
        headers: Validated headers dictionary
        operation: Operation name (ingestion, retrieval, rollback)

    Returns:
        Dict with sanitized values safe for logging
    """
    return {
        "operation": operation,
        "tenant_id": InputValidator.sanitize_for_logging(headers.get("tenant_id", "")),
        "classification_context": headers.get("classification_context", ""),
        "language": headers.get("language", ""),
        "trace_id": InputValidator.sanitize_for_logging(headers.get("trace_id", ""))
        if headers.get("trace_id")
        else None,
        "product_caller": InputValidator.sanitize_for_logging(headers.get("product_caller", ""))
        if headers.get("product_caller")
        else None,
        "transaction_id": InputValidator.sanitize_for_logging(headers.get("transaction_id", ""))
        if headers.get("transaction_id")
        else None,
    }
