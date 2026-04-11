"""Evaluation framework for ARC retrieval quality."""

import argparse
import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

from config import EM_ACCESS_TOKEN, OUTPUT_DIR
from retrieval_service import retrieve

log = logging.getLogger(__name__)

QUERY_DELAY_S = 0.5


@dataclass
class TestCase:
    query: str
    category: str  # discover, understand, decide, execute, cross_entity
    expected_solution_slugs: list[str] = field(default_factory=list)
    expected_asset_slugs: list[str] = field(default_factory=list)
    description: str = ""


@dataclass
class TestResult:
    test_case: TestCase
    found_solution_slugs: list[str] = field(default_factory=list)
    found_asset_slugs: list[str] = field(default_factory=list)
    top_entity_slug: str | None = None
    top_entity_confidence: float = 0.0
    hit: bool = False
    content_types_hit: list[str] = field(default_factory=list)
    selection_method: str = ""


# Test cases across all interaction categories
TEST_CASES = [
    # Discovery
    TestCase(
        query="What solutions help with supply chain resilience in retail?",
        category="discover",
        description="Open-ended challenge exploration",
    ),
    TestCase(
        query="What solutions do we have for banking?",
        category="discover",
        description="Industry-scoped discovery",
    ),
    TestCase(
        query="What do we offer around SAP S/4HANA?",
        category="discover",
        expected_solution_slugs=["energy-enterprise-transformation-on-sap-technologies", "utilities-enterprise-transformation-on-sap-technologies"],
        description="Technology-led discovery",
    ),
    TestCase(
        query="What GenAI solutions and assets do we have?",
        category="discover",
        description="GenAI-focused discovery",
    ),
    TestCase(
        query="What's available on the myConcerto platform?",
        category="discover",
        description="Platform-based discovery",
    ),

    # Understand
    TestCase(
        query="Tell me about the Energy Enterprise Transformation on SAP Technologies solution",
        category="understand",
        expected_solution_slugs=["energy-enterprise-transformation-on-sap-technologies"],
        description="Solution deep dive",
    ),
    TestCase(
        query="What problem does the Indirect Spend Management solution solve?",
        category="understand",
        expected_solution_slugs=["indirect-spend-management"],
        description="Problem framing",
    ),

    # Decide
    TestCase(
        query="Help me build a proposal for the Advanced AI solution",
        category="decide",
        expected_solution_slugs=["advanced-ai"],
        description="Proposal generation",
    ),
    TestCase(
        query="What proof points and client stories do we have for HR Transformation?",
        category="decide",
        expected_solution_slugs=["hr-transformation"],
        description="Proof point assembly",
    ),

    # Execute
    TestCase(
        query="What assets should we use at each delivery phase for Energy SAP?",
        category="execute",
        expected_solution_slugs=["energy-enterprise-transformation-on-sap-technologies"],
        description="Delivery asset mapping",
    ),
    TestCase(
        query="Tell me about GenWizard for SAP",
        category="execute",
        expected_asset_slugs=["genwizard-for-sap"],
        description="Specific asset deep dive",
    ),

    # Cross-entity
    TestCase(
        query="Where else is Transformation GPS used across solutions?",
        category="cross_entity",
        description="Cross-solution asset reuse",
    ),
    TestCase(
        query="Compare our banking and insurance solution portfolios",
        category="cross_entity",
        description="Multi-industry comparison",
    ),
]


def run_evaluation(
    token: str = "",
    use_llm_optimizer: bool = True,
    use_llm_selection: bool = True,
    api_key: str = "",
) -> list[TestResult]:
    """Run all test cases and collect results."""
    results = []

    for i, tc in enumerate(TEST_CASES):
        log.info("Test %d/%d: %s", i + 1, len(TEST_CASES), tc.description)
        try:
            selection = retrieve(
                tc.query,
                token=token,
                use_llm_optimizer=use_llm_optimizer,
                use_llm_selection=use_llm_selection,
                api_key=api_key,
            )

            found_solutions = [e.slug for e in selection.entities if e.entity_type == "solution"]
            found_assets = [e.slug for e in selection.entities if e.entity_type == "asset"]
            top = selection.entities[0] if selection.entities else None

            hit = False
            if tc.expected_solution_slugs:
                hit = any(s in found_solutions for s in tc.expected_solution_slugs)
            elif tc.expected_asset_slugs:
                hit = any(s in found_assets for s in tc.expected_asset_slugs)
            else:
                hit = len(selection.entities) > 0  # For open-ended queries, any result is a hit

            results.append(TestResult(
                test_case=tc,
                found_solution_slugs=found_solutions,
                found_asset_slugs=found_assets,
                top_entity_slug=top.slug if top else None,
                top_entity_confidence=top.confidence if top else 0.0,
                hit=hit,
                content_types_hit=selection.metadata.get("content_types_hit", []),
                selection_method=selection.metadata.get("selection_method", ""),
            ))

        except Exception as e:
            log.error("Test failed for '%s': %s", tc.query, e)
            results.append(TestResult(test_case=tc))

        if i < len(TEST_CASES) - 1:
            time.sleep(QUERY_DELAY_S)

    return results


def generate_report(results: list[TestResult]) -> str:
    """Generate a markdown evaluation report."""
    lines = ["# ARC Retrieval Evaluation Report\n"]

    total = len(results)
    hits = sum(1 for r in results if r.hit)
    lines.append(f"**Overall: {hits}/{total} ({100*hits/total:.0f}%)**\n")

    # By category
    categories = sorted(set(r.test_case.category for r in results))
    for cat in categories:
        cat_results = [r for r in results if r.test_case.category == cat]
        cat_hits = sum(1 for r in cat_results if r.hit)
        lines.append(f"\n## {cat.replace('_', ' ').title()} ({cat_hits}/{len(cat_results)})\n")

        for r in cat_results:
            status = "PASS" if r.hit else "FAIL"
            lines.append(f"- **[{status}]** {r.test_case.description}")
            lines.append(f"  - Query: {r.test_case.query}")
            lines.append(f"  - Top entity: {r.top_entity_slug} ({r.top_entity_confidence:.1f}%)")
            if r.test_case.expected_solution_slugs:
                lines.append(f"  - Expected: {r.test_case.expected_solution_slugs}")
                lines.append(f"  - Found solutions: {r.found_solution_slugs[:5]}")
            if r.test_case.expected_asset_slugs:
                lines.append(f"  - Expected: {r.test_case.expected_asset_slugs}")
                lines.append(f"  - Found assets: {r.found_asset_slugs[:5]}")
            lines.append(f"  - Content types: {r.content_types_hit}")
            lines.append("")

    return "\n".join(lines)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    parser = argparse.ArgumentParser(description="Evaluate ARC retrieval quality")
    parser.add_argument("--token", help="EM access token")
    parser.add_argument("--no-llm-optimizer", action="store_true")
    parser.add_argument("--no-llm-selection", action="store_true")
    args = parser.parse_args()

    results = run_evaluation(
        token=args.token or EM_ACCESS_TOKEN,
        use_llm_optimizer=not args.no_llm_optimizer,
        use_llm_selection=not args.no_llm_selection,
    )

    report = generate_report(results)
    report_path = OUTPUT_DIR / "eval_report.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report, encoding="utf-8")
    print(report)
    print(f"\nReport saved to {report_path}")

    # Save raw results
    raw_path = OUTPUT_DIR / "eval_results.json"
    raw_data = [{
        "query": r.test_case.query,
        "category": r.test_case.category,
        "description": r.test_case.description,
        "hit": r.hit,
        "top_entity": r.top_entity_slug,
        "confidence": r.top_entity_confidence,
        "found_solutions": r.found_solution_slugs,
        "found_assets": r.found_asset_slugs,
    } for r in results]
    raw_path.write_text(json.dumps(raw_data, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
