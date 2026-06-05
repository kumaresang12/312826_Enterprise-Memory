"""
Utility helpers for retrieval flow.
"""

import json
import logging
import os
from typing import Any

from src.reinvention_ai_enterprise_memory.models.retrieval import ChunkResult

logger = logging.getLogger(__name__)


def normalize_multiple_of_five(value: int) -> int:
    safe_value = max(1, value)
    return ((safe_value + 4) // 5) * 5


def safe_int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        logger.warning("Invalid integer value for %s=%s, using default=%s", name, raw, default)
        return default


def safe_float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError:
        logger.warning("Invalid float value for %s=%s, using default=%s", name, raw, default)
        return default


def parse_metadata(raw_metadata: Any) -> dict[str, Any]:
    if not raw_metadata:
        return {}
    if isinstance(raw_metadata, dict):
        return raw_metadata
    if isinstance(raw_metadata, str):
        try:
            parsed = json.loads(raw_metadata)
            return parsed if isinstance(parsed, dict) else {}
        except (json.JSONDecodeError, TypeError, ValueError):
            return {}
    return {}


def build_chunk_result(result: dict[str, Any], score_key: str) -> ChunkResult:
    metadata = parse_metadata(result.get("metadata"))
    file_name = result.get("file_name") or metadata.get("file_name", "")
    source_id = result.get("source_id") or metadata.get("source_id")
    page_number = (
        result.get("page_number")
        if result.get("page_number") is not None
        else metadata.get("page_number")
    )
    topic_id = (
        result.get("topic_id") if result.get("topic_id") is not None else metadata.get("topic_id")
    )
    topic_name = result.get("topic_name") or metadata.get("topic_name")
    version = (
        result.get("version") if result.get("version") is not None else metadata.get("version", 0)
    )
    score = float(result.get(score_key, 0.0) or 0.0)

    raw_chunk_id = result.get("chunk_id")
    chunk_id = str(raw_chunk_id) if raw_chunk_id is not None else str(result.get("id", "0"))

    ingestion_id_value = result.get("ingestion_id") or result.get("ingested_chunks_id") or ""
    
    # Extract embedding if available (for deduplication)
    embedding = result.get("embedding")

    return ChunkResult(
        chunk_id=chunk_id,
        chunk_text=result.get("text") or result.get("chunk_text") or "",
        file_name=file_name,
        source_id=source_id,
        page_number=page_number,
        topic_id=topic_id,
        topic_name=topic_name,
        cosine_similarity=score,
        similarity_percentage=score * 100,
        version=int(version) if version is not None else 0,
        ingestion_id=str(ingestion_id_value),
        embedding=embedding,  # Include embedding for deduplication
    )


def resolve_collection_name(
    tenant_id: str,
    classification_context: str,
    language: str,
    source_id: str | None = None,
) -> str:
    """
    Resolve the appropriate Milvus collection name based on the routing logic.

    Supports two flows:
    1. NORMAL FLOW (no source_id):
       - Default tenant-based storage/search
       - Format: _{tenant_id}_{classification_context}_{language}_embeddings
       - Hyphens are removed from tenant_id for Milvus naming compliance

     1b. MMD DEDICATED FLOW (classification_context == "mmd"):
         - Always uses tenant/context/language collection
         - Ignores source_id/project routing intentionally
         - Ensures mmd data is isolated to a single dedicated collection

    2. PROJECT FLOW (source_id provided):
       - source_id represents a project_id (format: PR_XXXXXX_XX)
       - Fetches collection name from database via ProjectRepository
       - Only ACTIVE projects are resolved
       - Falls back to default tenant collection if project not found/inactive

    Args:
        tenant_id: Tenant identifier
        classification_context: Classification context (e.g., SOP, RFP)
        language: Language code (e.g., EN)
        source_id: Optional project_id for project-scoped collections

    Returns:
        str: Resolved Milvus collection name

    Note:
        If source_id is provided but the project is not found or inactive,
        the function gracefully falls back to the default tenant collection
        instead of raising an exception. This ensures retrieval continues
        to work even when project metadata is missing.

    Example:
        >>> resolve_collection_name("tenant-1", "SOP", "EN")
        "_tenant1_SOP_EN_embeddings"
        >>> resolve_collection_name("tenant-1", "SOP", "EN", "PR_123456_78")
        "_PR_123456_78_embeddings"  # (fetched from database)
    """

    if classification_context.lower() == "mmd":
        collection_name = _default_collection_name(
            tenant_id=tenant_id,
            classification_context=classification_context,
            language=language,
        )
        logger.info(
            "MMD dedicated flow: using collection '%s' (source_id ignored)",
            collection_name,
        )
        return collection_name

    if source_id:
        # PROJECT FLOW: Fetch collection name from database
        from src.reinvention_ai_enterprise_memory.repositories.project_repository import (
            ProjectRepository,
        )

        logger.info(f"Project flow: resolving collection name for project_id '{source_id}'")

        project_repo = ProjectRepository()
        try:
            collection_name = project_repo.get_collection_name_by_project_id(source_id)
        finally:
            project_repo.close()

        if not collection_name:
            logger.warning(
                f"No active Milvus collection found for project_id '{source_id}'. "
                f"Falling back to default tenant collection."
            )
            # Fallback to default tenant collection
            collection_name = _default_collection_name(
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
            )
            logger.info(
                f"Using fallback tenant collection '{collection_name}' since project not found"
            )
            return collection_name

        logger.info(
            f"Project flow: using collection '{collection_name}' for project_id '{source_id}'"
        )
        return collection_name

    # NORMAL FLOW: Build collection name from tenant/context/language
    collection_name = _default_collection_name(
        tenant_id=tenant_id,
        classification_context=classification_context,
        language=language,
    )
    logger.info(f"Normal flow: using default collection '{collection_name}'")
    return collection_name


def _default_collection_name(
    tenant_id: str,
    classification_context: str,
    language: str,
) -> str:
    """Build the default tenant-scoped collection name."""
    return f"_{tenant_id.replace('-', '')}_{classification_context}_{language}_embeddings"
