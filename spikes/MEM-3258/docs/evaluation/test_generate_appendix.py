"""Tests for generate_appendix.py."""

import sys
from pathlib import Path

_THIS_DIR = Path(__file__).resolve().parent
_SPIKE_ROOT = _THIS_DIR.parent.parent
sys.path.insert(0, str(_THIS_DIR))
sys.path.insert(0, str(_SPIKE_ROOT))

import pytest
from eval_comprehensive import TestCase
from generate_appendix import (
    build_test_case_lookup,
    compute_pass_fail,
    compute_summary_stats,
    derive_root_cause,
    format_expected,
    render_multi_turn,
    render_single_turn,
)


class TestComputePassFail:

    def test_positive_solution_hit(self):
        tc = TestCase(query="q", category="discover", subcategory="s", description="d",
                      expected_solutions=["sol-a"])
        result = {"found_solutions": ["sol-a", "sol-b"], "found_assets": [],
                  "correctly_rejected": False, "total_chunks": 10}
        assert compute_pass_fail(result, tc) is True

    def test_positive_asset_hit(self):
        tc = TestCase(query="q", category="execute", subcategory="s", description="d",
                      expected_assets=["asset-a"])
        result = {"found_solutions": [], "found_assets": ["asset-a"],
                  "correctly_rejected": False, "total_chunks": 10}
        assert compute_pass_fail(result, tc) is True

    def test_open_ended_with_chunks_passes(self):
        tc = TestCase(query="q", category="discover", subcategory="s", description="d")
        result = {"found_solutions": [], "found_assets": ["some-asset"],
                  "correctly_rejected": False, "total_chunks": 25}
        assert compute_pass_fail(result, tc) is True

    def test_open_ended_with_zero_chunks_fails(self):
        tc = TestCase(query="q", category="edge", subcategory="s", description="d")
        result = {"found_solutions": [], "found_assets": [],
                  "correctly_rejected": False, "total_chunks": 0}
        assert compute_pass_fail(result, tc) is False

    def test_expected_solution_not_found_fails(self):
        tc = TestCase(query="q", category="discover", subcategory="s", description="d",
                      expected_solutions=["sol-a"])
        result = {"found_solutions": ["sol-b"], "found_assets": [],
                  "correctly_rejected": False, "total_chunks": 30}
        assert compute_pass_fail(result, tc) is False

    def test_negative_correctly_rejected(self):
        tc = TestCase(query="q", category="negative", subcategory="s", description="d", should_match=False)
        result = {"found_solutions": [], "found_assets": [],
                  "correctly_rejected": True, "total_chunks": 0}
        assert compute_pass_fail(result, tc) is True

    def test_negative_not_rejected_fails(self):
        tc = TestCase(query="q", category="negative", subcategory="s", description="d", should_match=False)
        result = {"found_solutions": [], "found_assets": [],
                  "correctly_rejected": False, "total_chunks": 10}
        assert compute_pass_fail(result, tc) is False

    def test_both_solution_and_asset_expected(self):
        tc = TestCase(query="q", category="cross_entity", subcategory="s", description="d",
                      expected_solutions=["sol-a"], expected_assets=["asset-a"])
        result = {"found_solutions": [], "found_assets": ["asset-a"],
                  "correctly_rejected": False, "total_chunks": 10}
        assert compute_pass_fail(result, tc) is True

    def test_recomputes_from_found_not_precomputed(self):
        """Verifies the generator recomputes hits from found lists, not JSON's precomputed fields."""
        tc = TestCase(query="q", category="discover", subcategory="s", description="d",
                      expected_solutions=["generic-sap"])
        # JSON says solution_hit=False (old expectations), but found_solutions contains the new expected slug
        result = {"found_solutions": ["generic-sap", "mining-sap"], "found_assets": [],
                  "correctly_rejected": False, "total_chunks": 46}
        assert compute_pass_fail(result, tc) is True


class TestDeriveRootCause:

    def test_zero_similarity_zero_chunks(self):
        tc = TestCase(query="q", category="edge", subcategory="s", description="d")
        result = {"top_similarity": 0.0, "total_chunks": 0,
                  "found_solutions": [], "found_assets": [], "correctly_rejected": False}
        assert "Relevance gate rejection" in derive_root_cause(result, tc)

    def test_wrong_entities_found(self):
        tc = TestCase(query="q", category="discover", subcategory="s", description="d",
                      expected_solutions=["sol-a"])
        result = {"top_similarity": 80.0, "total_chunks": 20,
                  "found_solutions": ["sol-b"], "found_assets": [], "correctly_rejected": False}
        assert "wrong entities" in derive_root_cause(result, tc).lower()

    def test_negative_false_positive(self):
        tc = TestCase(query="q", category="negative", subcategory="s", description="d", should_match=False)
        result = {"top_similarity": 71.5, "total_chunks": 10,
                  "found_solutions": [], "found_assets": ["asset-a"], "correctly_rejected": False}
        assert "False positive" in derive_root_cause(result, tc)

    def test_expected_not_found_at_all(self):
        tc = TestCase(query="q", category="discover", subcategory="s", description="d",
                      expected_solutions=["sol-a"])
        result = {"top_similarity": 0.0, "total_chunks": 0,
                  "found_solutions": [], "found_assets": [], "correctly_rejected": False}
        assert "sol-a" in derive_root_cause(result, tc)


class TestFormatExpected:

    def test_should_not_match(self):
        tc = TestCase(query="q", category="negative", subcategory="s", description="d", should_match=False)
        assert format_expected(tc) == "Should not match"

    def test_expected_solutions(self):
        tc = TestCase(query="q", category="discover", subcategory="s", description="d",
                      expected_solutions=["sol-a", "sol-b"])
        result = format_expected(tc)
        assert "sol-a" in result and "sol-b" in result

    def test_expected_assets(self):
        tc = TestCase(query="q", category="execute", subcategory="s", description="d",
                      expected_assets=["asset-x"])
        assert "asset-x" in format_expected(tc)

    def test_open_ended(self):
        tc = TestCase(query="q", category="discover", subcategory="s", description="d")
        assert "Open-ended" in format_expected(tc)

    def test_both_solutions_and_assets(self):
        tc = TestCase(query="q", category="cross_entity", subcategory="s", description="d",
                      expected_solutions=["sol-a"], expected_assets=["asset-x"])
        result = format_expected(tc)
        assert "sol-a" in result and "asset-x" in result


class TestBuildLookup:

    def test_lookup_by_query(self):
        cases = [
            TestCase(query="What about banking?", category="discover", subcategory="s", description="d"),
            TestCase(query="Tell me about AI", category="understand", subcategory="s", description="d"),
        ]
        lookup = build_test_case_lookup(cases)
        assert lookup["What about banking?"].category == "discover"
        assert lookup["Tell me about AI"].category == "understand"
        assert "nonexistent" not in lookup


class TestRenderSingleTurn:

    def _make_result(self, **overrides):
        base = {
            "query": "What solutions for banking?",
            "description": "Banking discovery",
            "top_entity": "customer-engagement-for-financial-services",
            "top_entity_type": "solution",
            "top_confidence": 70.1,
            "top_similarity": 70.1,
            "found_solutions": ["customer-engagement-for-financial-services"],
            "found_assets": [],
            "content_types_hit": ["discovery", "narrative"],
            "selected_entities": ["customer-engagement-for-financial-services"],
            "selected_sections": ["offerings", "assets"],
            "companion_loaded": True,
            "companion_has_deep_link": True,
            "companion_has_assets": True,
            "companion_has_kx_docs": False,
            "companion_has_demo_links": True,
            "companion_has_client_stories": False,
            "companion_has_contacts": False,
            "original_query_top_sim": 70.1,
            "optimized_query_top_sim": 70.1,
            "optimization_delta": 0.0,
            "sub_queries": ["What solutions for banking?"],
            "solution_hit": True, "asset_hit": False,
            "correctly_rejected": False, "total_chunks": 20,
            "synthesis_response": "Here are our banking solutions...",
        }
        base.update(overrides)
        return base

    def test_passing_case(self):
        tc = TestCase(query="What solutions for banking?", category="discover",
                      subcategory="industry", description="Banking discovery")
        md = render_single_turn(self._make_result(), tc, passed=True)
        assert "### [PASS]" in md
        assert "Banking discovery" in md
        assert "70.1%" in md
        assert "> Here are our banking solutions..." in md

    def test_failing_case(self):
        tc = TestCase(query="SAP", category="edge", subcategory="very_short", description="Single word")
        result = self._make_result(
            query="SAP", description="Single word",
            top_entity=None, top_entity_type=None, top_confidence=0.0, top_similarity=0.0,
            found_solutions=[], found_assets=[], content_types_hit=[],
            selected_entities=[], selected_sections=[],
            companion_loaded=False, companion_has_deep_link=False, companion_has_assets=False,
            companion_has_kx_docs=False, companion_has_demo_links=False,
            companion_has_client_stories=False, companion_has_contacts=False,
            original_query_top_sim=0.0, optimized_query_top_sim=0.0, optimization_delta=0.0,
            sub_queries=[], solution_hit=False, asset_hit=False, total_chunks=0,
            synthesis_response="",
        )
        md = render_single_turn(result, tc, passed=False)
        assert "### [FAIL]" in md
        assert "**Root Cause:**" in md

    def test_negative_false_positive_includes_synthesis(self):
        tc = TestCase(query="pricing?", category="negative", subcategory="s",
                      description="Pricing query", should_match=False)
        result = self._make_result(
            query="pricing?", description="Pricing query",
            top_entity="transformation-gps", top_entity_type="asset",
            top_confidence=71.5, top_similarity=71.5,
            found_solutions=[], found_assets=["transformation-gps"],
            content_types_hit=["asset"],
            selected_entities=["transformation-gps"], selected_sections=["catalog_links"],
            companion_loaded=True, companion_has_deep_link=False, companion_has_assets=False,
            companion_has_kx_docs=False, companion_has_demo_links=False,
            companion_has_client_stories=False, companion_has_contacts=False,
            solution_hit=False, asset_hit=False, correctly_rejected=False, total_chunks=10,
            synthesis_response="The pricing information...",
        )
        md = render_single_turn(result, tc, passed=False)
        assert "### [FAIL]" in md
        assert "False positive" in md
        assert "> The pricing information..." in md


class TestRenderMultiTurn:

    def test_scenario_header(self):
        scenario = {
            "scenario": "solution_deep_dive",
            "description": "Discovery then deep dive",
            "turns": [
                {"turn": 1, "raw_query": "What for energy?", "enriched_query": "What for energy?",
                 "hit": True, "description": "Turn 1", "top_entity": "energy-sap",
                 "top_confidence": 80.0, "expected_solutions": [], "expected_assets": [],
                 "found_solutions": ["energy-sap"], "found_assets": []},
            ],
        }
        md = render_multi_turn(scenario)
        assert "Solution Deep Dive" in md
        assert "1/1" in md
        assert "Discovery then deep dive" in md
        assert "What for energy?" in md
