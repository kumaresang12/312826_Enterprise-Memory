"""Smoke tests for Method One data file loaders."""

from src.reinvention_ai_enterprise_memory.utils.method_one_summaries import (
    get_sa_plan,
    get_sa_summary,
    get_selection_guide,
)


class TestGetSaPlan:

    def test_known_slug_returns_nonempty_list(self):
        plan = get_sa_plan("sap-core")
        assert isinstance(plan, list)
        assert len(plan) > 0

    def test_steps_have_phases_array(self):
        plan = get_sa_plan("sap-core")
        for step in plan:
            assert "phases" in step, f"Step missing 'phases': {step.get('stepName')}"
            assert isinstance(step["phases"], list)
            assert len(step["phases"]) >= 1

    def test_steps_have_required_fields(self):
        plan = get_sa_plan("sap-core")
        for step in plan:
            assert "stepName" in step
            assert "stepDescription" in step
            assert "methodGroup" in step
            assert "stepNumber" in step

    def test_unknown_slug_returns_empty_list(self):
        assert get_sa_plan("nonexistent-slug-xyz") == []

    def test_empty_slug_returns_empty_list(self):
        assert get_sa_plan("") == []


class TestGetSaSummary:

    def test_known_slug_returns_nonempty_string(self):
        summary = get_sa_summary("sap-core")
        assert isinstance(summary, str)
        assert len(summary) > 0

    def test_unknown_slug_returns_none(self):
        assert get_sa_summary("nonexistent-slug-xyz") is None


class TestGetSelectionGuide:

    def test_known_slug_returns_nonempty_string(self):
        guide = get_selection_guide("sap-core")
        assert isinstance(guide, str)
        assert len(guide) > 0

    def test_guide_starts_with_slug_header(self):
        guide = get_selection_guide("sap-core")
        assert guide.startswith("# sap-core")

    def test_guide_contains_method_groups(self):
        guide = get_selection_guide("sap-core")
        assert "## " in guide  # section headers for method groups

    def test_unknown_slug_returns_none(self):
        assert get_selection_guide("nonexistent-slug-xyz") is None
