"""Unit tests for Method One Phase 2 selection and retrieval cache key behavior."""

from src.reinvention_ai_enterprise_memory.models.retrieval import ChunkResult
from src.reinvention_ai_enterprise_memory.models.retrieval import RetrievalResponse
from src.reinvention_ai_enterprise_memory.services.method_one_selection_service import (
    MethodOneSASelectionService,
)
from src.reinvention_ai_enterprise_memory.utils.query_normalizer import QueryNormalizer


def _chunk(source_id: str, similarity: float) -> ChunkResult:
    """Build a minimal ChunkResult for Method One selection tests."""
    return ChunkResult(
        chunk_id=f"chunk-{source_id}",
        chunk_text="sample text",
        file_name="sample.txt",
        source_id=source_id,
        topic_name=None,
        cosine_similarity=0.8,
        similarity_percentage=similarity,
        ingestion_id="ing-1",
    )


def test_parse_llm_response_handles_plain_and_multiline_outputs() -> None:
    """Parser should extract a valid slug from plain and verbose multiline outputs."""
    valid_slugs = ["cloud-migration", "sap-modernization"]

    assert MethodOneSASelectionService._parse_llm_response("cloud-migration", valid_slugs) == "cloud-migration"
    assert MethodOneSASelectionService._parse_llm_response(
        "Selected_SA: SAP-modernization\nReason: better fit for ERP transformation",
        valid_slugs,
    ) == "sap-modernization"
    assert MethodOneSASelectionService._parse_llm_response(
        "The best match is cloud-migration because the request focuses on migration sequencing.",
        valid_slugs,
    ) == "cloud-migration"


def test_parse_llm_response_returns_none_for_no_match_or_unknown_slug() -> None:
    """Parser should return None when model output is none or an invalid candidate."""
    valid_slugs = ["cloud-migration", "sap-modernization"]

    assert MethodOneSASelectionService._parse_llm_response("none", valid_slugs) is None
    assert MethodOneSASelectionService._parse_llm_response("no suitable match", valid_slugs) is None
    assert MethodOneSASelectionService._parse_llm_response("legacy-upgrade", valid_slugs) is None


class _FakeLLMService:
    """Fake LLM client that captures call parameters for assertions."""

    def __init__(self, response: str):
        self.response = response
        self.calls: list[dict] = []

    def generate_llm_response(self, **kwargs):
        """Capture kwargs and return the predefined fake response."""
        self.calls.append(kwargs)
        return self.response


def test_select_sa_uses_phase2_token_budget_and_returns_selected_slug(monkeypatch) -> None:
    """Selection call should use max_tokens=2000 and return parsed selected SA slug."""
    monkeypatch.setattr(
        "src.reinvention_ai_enterprise_memory.services.method_one_selection_service.get_sa_summary",
        lambda slug: f"Summary for {slug}",
    )

    service = MethodOneSASelectionService()
    llm_service = _FakeLLMService("Selected-SA: cloud-migration")

    selected = service.select_sa(
        query="Need a structured migration approach for multiple workloads",
        chunks=[
            _chunk("cloud-migration", 91.0),
            _chunk("sap-modernization", 88.5),
        ],
        llm_service=llm_service,
        llm_model="gpt-test",
    )

    assert selected == "cloud-migration"
    assert len(llm_service.calls) == 1
    assert llm_service.calls[0]["max_tokens"] == 2000


def test_build_user_prompt_includes_ranked_candidates_and_rules(monkeypatch) -> None:
    """Prompt should include ranked candidate view and explicit disambiguation rules."""
    monkeypatch.setattr(
        "src.reinvention_ai_enterprise_memory.services.method_one_selection_service.get_sa_summary",
        lambda slug: f"Summary for {slug}",
    )

    prompt, valid_slugs = MethodOneSASelectionService._build_user_prompt(
        "Need an approach for SAP landscape migration",
        [
            ("cloud-migration", 91.0),
            ("sap-modernization", 88.5),
        ],
    )

    assert valid_slugs == ["cloud-migration", "sap-modernization"]
    assert "## Ranked Candidates" in prompt
    assert "1. cloud-migration (similarity=91.00%)" in prompt
    assert "## Selection Rules" in prompt
    assert "Prefer the candidate that best matches requested outcome and scope." in prompt


def test_retrieval_response_contract_keeps_method_one_fields() -> None:
    """Method One response payload should still include selected_sa and sa_plan when enabled."""
    response = RetrievalResponse(
        search_query="q",
        total_results=0,
        chunks=[],
        llm_response=None,
        selected_sa="cloud-migration",
        sa_plan=[{"phase": "Assess", "stepNumber": 1, "stepName": "Discover", "stepDescription": "..."}],
        metadata={"method_one_retrieval": True},
    )

    serialized = response.model_dump()
    assert serialized["selected_sa"] == "cloud-migration"
    assert isinstance(serialized["sa_plan"], list)


def test_generate_cache_key_changes_when_similarity_threshold_changes() -> None:
    """Cache keys should differ when only similarity threshold differs."""
    base_args = {
        "tenant_id": "tenant-1",
        "classification_context": "general",
        "language": "en",
        "query": "How do I migrate SAP workloads?",
        "retrieval_method": "semantic",
        "top_k": 10,
        "ingestion_id": "ing-1",
        "version": 3,
        "source_id": "proj-1",
        "rerank_enabled": True,
    }

    key_low = QueryNormalizer.generate_cache_key(**base_args, similarity_threshold=15.0)
    key_high = QueryNormalizer.generate_cache_key(**base_args, similarity_threshold=25.0)

    assert key_low != key_high
    assert "thr:15" in key_low
    assert "thr:25" in key_high


def test_generate_cache_key_is_deterministic_for_ingestion_id_lists() -> None:
    """Cache keys should be stable for equivalent ingestion_id list filters."""
    base_args = {
        "tenant_id": "tenant-1",
        "classification_context": "general",
        "language": "en",
        "query": "How do I migrate SAP workloads?",
        "retrieval_method": "semantic",
        "top_k": 10,
    }

    key_a = QueryNormalizer.generate_cache_key(
        **base_args,
        ingestion_id=["ing-2", "ing-1", "ing-2"],
    )
    key_b = QueryNormalizer.generate_cache_key(
        **base_args,
        ingestion_id=["ing-2", "ing-2", "ing-1"],
    )

    assert key_a == key_b
    assert ":ing:ing-1,ing-2,ing-2" in key_a


def test_generate_cache_key_ignores_empty_ingestion_id_values() -> None:
    """Empty ingestion_id entries should not affect cache key serialization."""
    base_args = {
        "tenant_id": "tenant-1",
        "classification_context": "general",
        "language": "en",
        "query": "How do I migrate SAP workloads?",
        "retrieval_method": "semantic",
        "top_k": 10,
    }

    key_with_empty_entries = QueryNormalizer.generate_cache_key(
        **base_args,
        ingestion_id=["", "ing-1"],
    )
    key_single = QueryNormalizer.generate_cache_key(
        **base_args,
        ingestion_id="ing-1",
    )

    assert key_with_empty_entries == key_single
