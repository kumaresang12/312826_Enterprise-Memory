from src.reinvention_ai_enterprise_memory.utils.retrieval_utils import (
    resolve_collection_name,
)
from src.reinvention_ai_enterprise_memory.utils.validator import InputValidator


def test_validate_classification_context_accepts_mmd():
    assert InputValidator.validate_classification_context("mmd") == "mmd"


def test_resolve_collection_name_mmd_without_source_id_uses_dedicated_collection():
    collection = resolve_collection_name(
        tenant_id="tenant-123",
        classification_context="mmd",
        language="en",
        source_id=None,
    )

    assert collection == "_tenant123_mmd_en_embeddings"


def test_resolve_collection_name_mmd_ignores_source_id_and_uses_dedicated_collection():
    collection = resolve_collection_name(
        tenant_id="tenant-123",
        classification_context="mmd",
        language="en",
        source_id="PR_123456_78",
    )

    assert collection == "_tenant123_mmd_en_embeddings"
