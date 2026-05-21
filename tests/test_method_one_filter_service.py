"""Unit tests for Method One Phase Relevance Filter service."""

import pytest

from src.reinvention_ai_enterprise_memory.services.method_one_filter_service import (
    MethodOneFilterService,
    _apply_filter,
    _normalize_group_name,
    _parse_filter_response,
    _validate_selection,
)


# ── Fixtures ──────────────────────────────────────────────────────────────────


SAMPLE_PLAN = [
    {
        "stepNumber": 1,
        "stepName": "Define Architecture Blueprint",
        "stepDescription": "Architecture blueprint",
        "methodGroup": "Blueprint",
        "phases": ["Phase 1: Design & Implement"],
    },
    {
        "stepNumber": 2,
        "stepName": "Design Architecture",
        "stepDescription": "Detailed architecture",
        "methodGroup": "Design",
        "phases": ["Phase 1: Design & Implement"],
    },
    {
        "stepNumber": 3,
        "stepName": "Plan Data Migration",
        "stepDescription": "Plan migration",
        "methodGroup": "Data Migration",
        "phases": ["Phase 1: Design & Implement"],
    },
    {
        "stepNumber": 4,
        "stepName": "Execute Data Migration",
        "stepDescription": "Execute migration",
        "methodGroup": "Data Migration",
        "phases": ["Phase 1: Design & Implement"],
    },
    {
        "stepNumber": 5,
        "stepName": "Close Engagement",
        "stepDescription": "Close out",
        "methodGroup": "Engagement Management",
        "phases": ["Phase 1: Design & Implement", "Phase 2: Run & Evolve"],
    },
    {
        "stepNumber": 6,
        "stepName": "Prepare & Execute Hypercare",
        "stepDescription": "Hypercare support",
        "methodGroup": "Post Go-Live Support",
        "phases": ["Phase 2: Run & Evolve"],
    },
]


class _MockLLMService:
    """Mock for LiteLLMEmbeddingService.generate_llm_response."""

    def __init__(self, response: str | None = None, error: Exception | None = None):
        self.response = response
        self.error = error
        self.calls: list[dict] = []

    def generate_llm_response(self, prompt: str, model: str, temperature: float = 0.7, max_tokens: int = 1024) -> str:
        self.calls.append({"prompt": prompt, "model": model, "temperature": temperature, "max_tokens": max_tokens})
        if self.error:
            raise self.error
        return self.response


# ── _normalize_group_name ─────────────────────────────────────────────────────


class TestNormalizeGroupName:

    def test_lowercase_and_strip(self):
        assert _normalize_group_name("  Blueprint  ") == "blueprint"

    def test_and_replaced_with_ampersand(self):
        assert _normalize_group_name("Change and Human Experience") == "change & human experience"

    def test_and_only_whole_word(self):
        assert _normalize_group_name("Demand") == "demand"

    def test_multiple_ands(self):
        assert _normalize_group_name("Build and Test and Deploy") == "build & test & deploy"


# ── _parse_filter_response ────────────────────────────────────────────────────


class TestParseFilterResponse:

    def test_valid_json(self):
        raw = '{"selection": "filtered", "phases": ["Phase 1"], "include_groups": ["Design"]}'
        result = _parse_filter_response(raw)
        assert result["selection"] == "filtered"
        assert result["include_groups"] == ["Design"]

    def test_json_in_code_fences(self):
        raw = '```json\n{"selection": "all"}\n```'
        result = _parse_filter_response(raw)
        assert result["selection"] == "all"

    def test_json_in_plain_fences(self):
        raw = '```\n{"selection": "filtered", "phases": ["P1"], "include_groups": ["G1"]}\n```'
        result = _parse_filter_response(raw)
        assert result["selection"] == "filtered"

    def test_malformed_json_falls_back_to_all(self):
        result = _parse_filter_response("not json at all")
        assert result == {"selection": "all"}

    def test_valid_json_without_selection_key_falls_back(self):
        result = _parse_filter_response('{"phases": ["P1"]}')
        assert result == {"selection": "all"}

    def test_selection_all_passes_through(self):
        result = _parse_filter_response('{"selection": "all"}')
        assert result == {"selection": "all"}


# ── _validate_selection ───────────────────────────────────────────────────────


class TestValidateSelection:

    VALID_GROUPS = ["Blueprint", "Design", "Data Migration", "Engagement Management", "Post Go-Live Support"]
    VALID_METHODS = ["Define Architecture Blueprint", "Design Architecture", "Plan Data Migration",
                     "Execute Data Migration", "Close Engagement", "Prepare & Execute Hypercare"]
    VALID_PHASES = ["Phase 1: Design & Implement", "Phase 2: Run & Evolve"]

    def test_selection_all_passes_through(self):
        result = _validate_selection({"selection": "all"}, self.VALID_GROUPS, self.VALID_METHODS)
        assert result == {"selection": "all"}

    def test_valid_groups_preserved(self):
        selection = {"selection": "filtered", "include_groups": ["Blueprint", "Design"], "phases": ["Phase 1: Design & Implement"]}
        result = _validate_selection(selection, self.VALID_GROUPS, self.VALID_METHODS, self.VALID_PHASES)
        assert result["include_groups"] == ["Blueprint", "Design"]

    def test_unknown_groups_removed(self):
        selection = {"selection": "filtered", "include_groups": ["Blueprint", "Nonexistent Group"], "phases": ["Phase 1: Design & Implement"]}
        result = _validate_selection(selection, self.VALID_GROUPS, self.VALID_METHODS, self.VALID_PHASES)
        assert result["include_groups"] == ["Blueprint"]

    def test_all_groups_unknown_falls_back_to_all(self):
        selection = {"selection": "filtered", "include_groups": ["Fake Group"]}
        result = _validate_selection(selection, self.VALID_GROUPS, self.VALID_METHODS)
        assert result == {"selection": "all"}

    def test_case_insensitive_group_matching(self):
        selection = {"selection": "filtered", "include_groups": ["blueprint", "DATA MIGRATION"]}
        result = _validate_selection(selection, self.VALID_GROUPS, self.VALID_METHODS)
        assert "Blueprint" in result["include_groups"]
        assert "Data Migration" in result["include_groups"]

    def test_and_ampersand_normalization_in_groups(self):
        # "Change and Human Experience" should match "Change & Human Experience"
        valid_groups = ["Change & Human Experience"]
        selection = {"selection": "filtered", "include_groups": ["Change and Human Experience"]}
        result = _validate_selection(selection, valid_groups, [])
        assert result["include_groups"] == ["Change & Human Experience"]

    def test_unknown_phases_removed(self):
        selection = {"selection": "filtered", "include_groups": ["Blueprint"], "phases": ["Phase 1: Design & Implement", "Phase 99: Fake"]}
        result = _validate_selection(selection, self.VALID_GROUPS, self.VALID_METHODS, self.VALID_PHASES)
        assert result["phases"] == ["Phase 1: Design & Implement"]

    def test_all_phases_unknown_falls_back_to_all(self):
        selection = {"selection": "filtered", "include_groups": ["Blueprint"], "phases": ["Phase 99: Fake"]}
        result = _validate_selection(selection, self.VALID_GROUPS, self.VALID_METHODS, self.VALID_PHASES)
        assert result == {"selection": "all"}

    def test_valid_exclude_methods_preserved(self):
        selection = {"selection": "filtered", "include_groups": ["Data Migration"], "exclude_methods": ["Plan Data Migration"]}
        result = _validate_selection(selection, self.VALID_GROUPS, self.VALID_METHODS)
        assert result["exclude_methods"] == ["Plan Data Migration"]

    def test_unknown_exclude_methods_removed(self):
        selection = {"selection": "filtered", "include_groups": ["Data Migration"], "exclude_methods": ["Nonexistent Method"]}
        result = _validate_selection(selection, self.VALID_GROUPS, self.VALID_METHODS)
        assert result["exclude_methods"] == []


# ── _apply_filter ─────────────────────────────────────────────────────────────


class TestApplyFilter:

    def test_selection_all_returns_full_plan(self):
        result = _apply_filter(SAMPLE_PLAN, {"selection": "all"})
        assert result["filter_applied"] is False
        assert result["filtered_plan"] is SAMPLE_PLAN

    def test_group_filter(self):
        selection = {
            "selection": "filtered",
            "include_groups": ["Data Migration"],
            "phases": ["Phase 1: Design & Implement"],
        }
        result = _apply_filter(SAMPLE_PLAN, selection)
        assert result["filter_applied"] is True
        names = [s["stepName"] for s in result["filtered_plan"]]
        assert names == ["Plan Data Migration", "Execute Data Migration"]

    def test_phase_intersection(self):
        # Only Phase 2 — should get Close Engagement (spans both) and Hypercare (Phase 2 only)
        selection = {
            "selection": "filtered",
            "include_groups": ["Engagement Management", "Post Go-Live Support"],
            "phases": ["Phase 2: Run & Evolve"],
        }
        result = _apply_filter(SAMPLE_PLAN, selection)
        assert result["filter_applied"] is True
        names = [s["stepName"] for s in result["filtered_plan"]]
        assert "Close Engagement" in names
        assert "Prepare & Execute Hypercare" in names
        assert "Define Architecture Blueprint" not in names

    def test_phase_intersection_excludes_non_matching_phase(self):
        # Phase 2 only — Blueprint is Phase 1 only, should be excluded even if group matches
        selection = {
            "selection": "filtered",
            "include_groups": ["Blueprint", "Post Go-Live Support"],
            "phases": ["Phase 2: Run & Evolve"],
        }
        result = _apply_filter(SAMPLE_PLAN, selection)
        names = [s["stepName"] for s in result["filtered_plan"]]
        assert "Define Architecture Blueprint" not in names
        assert "Prepare & Execute Hypercare" in names

    def test_method_exclusion(self):
        selection = {
            "selection": "filtered",
            "include_groups": ["Data Migration"],
            "phases": ["Phase 1: Design & Implement"],
            "exclude_methods": ["Plan Data Migration"],
        }
        result = _apply_filter(SAMPLE_PLAN, selection)
        names = [s["stepName"] for s in result["filtered_plan"]]
        assert names == ["Execute Data Migration"]

    def test_renumbering(self):
        selection = {
            "selection": "filtered",
            "include_groups": ["Data Migration"],
            "phases": ["Phase 1: Design & Implement"],
        }
        result = _apply_filter(SAMPLE_PLAN, selection)
        numbers = [s["stepNumber"] for s in result["filtered_plan"]]
        assert numbers == [1, 2]

    def test_empty_result_falls_back_to_full_plan(self):
        selection = {
            "selection": "filtered",
            "include_groups": ["Nonexistent Group That Passed Validation"],
            "phases": ["Phase 1: Design & Implement"],
        }
        result = _apply_filter(SAMPLE_PLAN, selection)
        assert result["filter_applied"] is False
        assert result["filtered_plan"] is SAMPLE_PLAN
        assert result["filter_metadata"]["fallback_reason"] == "empty_result"

    def test_does_not_mutate_original_plan(self):
        original_numbers = [s["stepNumber"] for s in SAMPLE_PLAN]
        selection = {
            "selection": "filtered",
            "include_groups": ["Data Migration"],
            "phases": ["Phase 1: Design & Implement"],
        }
        _apply_filter(SAMPLE_PLAN, selection)
        assert [s["stepNumber"] for s in SAMPLE_PLAN] == original_numbers

    def test_metadata_includes_excluded_groups(self):
        selection = {
            "selection": "filtered",
            "include_groups": ["Blueprint"],
            "phases": ["Phase 1: Design & Implement"],
        }
        result = _apply_filter(SAMPLE_PLAN, selection)
        excluded = result["filter_metadata"]["excluded_groups"]
        assert "Data Migration" in excluded
        assert "Design" in excluded
        assert "Blueprint" not in excluded

    def test_metadata_includes_excluded_steps(self):
        selection = {
            "selection": "filtered",
            "include_groups": ["Data Migration"],
            "phases": ["Phase 1: Design & Implement"],
        }
        result = _apply_filter(SAMPLE_PLAN, selection)
        excluded_steps = result["filter_metadata"]["excluded_steps"]
        excluded_names = [s["stepName"] for s in excluded_steps]
        assert "Define Architecture Blueprint" in excluded_names
        assert "Design Architecture" in excluded_names
        # Included steps should NOT appear in excluded
        assert "Plan Data Migration" not in excluded_names
        assert "Execute Data Migration" not in excluded_names

    def test_excluded_steps_contain_expected_fields(self):
        selection = {
            "selection": "filtered",
            "include_groups": ["Blueprint"],
            "phases": ["Phase 1: Design & Implement"],
        }
        result = _apply_filter(SAMPLE_PLAN, selection)
        for step in result["filter_metadata"]["excluded_steps"]:
            assert set(step.keys()) == {"stepName", "methodGroup", "stepDescription"}

    def test_metadata_includes_all_groups(self):
        selection = {
            "selection": "filtered",
            "include_groups": ["Blueprint"],
            "phases": ["Phase 1: Design & Implement"],
        }
        result = _apply_filter(SAMPLE_PLAN, selection)
        all_groups = result["filter_metadata"]["all_groups"]
        assert "Blueprint" in all_groups
        assert "Data Migration" in all_groups
        assert "Design" in all_groups
        assert "Engagement Management" in all_groups
        assert "Post Go-Live Support" in all_groups

    def test_selection_all_has_no_excluded_steps(self):
        result = _apply_filter(SAMPLE_PLAN, {"selection": "all"})
        assert "excluded_steps" not in result["filter_metadata"]
        assert "all_groups" not in result["filter_metadata"]


# ── run_filter (end-to-end with mock LLM) ─────────────────────────────────────


class TestRunFilter:

    GUIDE_TEXT = "# sap-core\nPhases: Phase 1: Design & Implement\nUnique methods: 6"

    def test_successful_filter(self):
        llm_response = '{"selection": "filtered", "phases": ["Phase 1: Design & Implement"], "include_groups": ["Data Migration"]}'
        mock_llm = _MockLLMService(response=llm_response)

        service = MethodOneFilterService()
        result = service.run_filter(
            query="data migration",
            sa_slug="sap-core",
            plan=SAMPLE_PLAN,
            guide_text=self.GUIDE_TEXT,
            llm_service=mock_llm,
            llm_model="test-model",
        )

        assert result["filter_applied"] is True
        assert result["filtered_steps"] == 2
        assert result["total_steps"] == 6
        assert len(mock_llm.calls) == 1
        assert mock_llm.calls[0]["temperature"] == 0.0
        assert mock_llm.calls[0]["max_tokens"] == 500

    def test_selection_all_returns_full_plan(self):
        mock_llm = _MockLLMService(response='{"selection": "all"}')

        service = MethodOneFilterService()
        result = service.run_filter(
            query="full transformation",
            sa_slug="sap-core",
            plan=SAMPLE_PLAN,
            guide_text=self.GUIDE_TEXT,
            llm_service=mock_llm,
            llm_model="test-model",
        )

        assert result["filter_applied"] is False
        assert result["filtered_steps"] == 6

    def test_llm_error_returns_full_plan(self):
        mock_llm = _MockLLMService(error=RuntimeError("LLM timeout"))

        service = MethodOneFilterService()
        result = service.run_filter(
            query="data migration",
            sa_slug="sap-core",
            plan=SAMPLE_PLAN,
            guide_text=self.GUIDE_TEXT,
            llm_service=mock_llm,
            llm_model="test-model",
        )

        assert result["filter_applied"] is False
        assert result["filtered_steps"] == 6
        assert result["filter_metadata"]["error"] == "filter_pipeline_failed"

    def test_malformed_llm_response_returns_full_plan(self):
        mock_llm = _MockLLMService(response="I don't understand the question")

        service = MethodOneFilterService()
        result = service.run_filter(
            query="data migration",
            sa_slug="sap-core",
            plan=SAMPLE_PLAN,
            guide_text=self.GUIDE_TEXT,
            llm_service=mock_llm,
            llm_model="test-model",
        )

        assert result["filter_applied"] is False
        assert result["filtered_steps"] == 6

    def test_latency_is_recorded(self):
        mock_llm = _MockLLMService(response='{"selection": "all"}')

        service = MethodOneFilterService()
        result = service.run_filter(
            query="test",
            sa_slug="sap-core",
            plan=SAMPLE_PLAN,
            guide_text=self.GUIDE_TEXT,
            llm_service=mock_llm,
            llm_model="test-model",
        )

        assert "latency_ms" in result
        assert isinstance(result["latency_ms"], float)
