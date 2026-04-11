"""Generate the detailed test case appendix (04-test-case-appendix.md).

Reads evaluation results from the JSON report and test case definitions
from eval_comprehensive.py, then produces a comprehensive markdown document
with per-test-case detail including full synthesis responses.

Usage:
    python generate_appendix.py

Requires running within the spike's virtualenv (requests, dotenv, etc. installed)
because importing eval_comprehensive.py triggers its full import chain.
"""

import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

# Add spike root to sys.path for eval_comprehensive imports.
SCRIPT_DIR = Path(__file__).resolve().parent
SPIKE_ROOT = SCRIPT_DIR.parent.parent  # docs/evaluation/ -> spikes/MEM-2120/
sys.path.insert(0, str(SPIKE_ROOT))

from eval_comprehensive import ALL_CASES, MULTI_TURN_SCENARIOS, TestCase

JSON_REPORT = SPIKE_ROOT / "output" / "eval_comprehensive_report.json"
OUTPUT_FILE = SCRIPT_DIR / "04-test-case-appendix.md"

CATEGORY_ORDER = [
    ("discover", "Discover"),
    ("understand", "Understand"),
    ("decide", "Decide"),
    ("execute", "Execute"),
    ("cross_entity", "Cross-Entity"),
    ("negative", "Negative"),
    ("edge", "Edge"),
]


def load_report() -> dict:
    """Load the JSON evaluation report."""
    with open(JSON_REPORT) as f:
        return json.load(f)


def build_test_case_lookup(cases: list[TestCase]) -> dict[str, TestCase]:
    """Map query text -> TestCase for matching JSON results to definitions."""
    return {tc.query: tc for tc in cases}


def compute_pass_fail(result: dict, tc: TestCase) -> bool:
    """Apply the authoritative pass/fail formula.

    Recomputes solution_hit and asset_hit from found_solutions/found_assets
    and the test case's expected entities, rather than relying on the JSON's
    precomputed fields (which may reflect stale test case definitions).

    Formula (from eval_comprehensive.py lines 1295-1296):
    - Positive: solution_hit OR asset_hit OR (no expected entities AND total_chunks > 0)
    - Negative: correctly_rejected
    """
    if not tc.should_match:
        return result["correctly_rejected"]

    solution_hit = (
        any(s in result["found_solutions"] for s in tc.expected_solutions)
        if tc.expected_solutions
        else (not tc.expected_assets and len(result["found_solutions"]) > 0)
    )
    asset_hit = (
        any(a in result["found_assets"] for a in tc.expected_assets)
        if tc.expected_assets
        else False
    )
    open_ended = not tc.expected_solutions and not tc.expected_assets

    return solution_hit or asset_hit or (open_ended and result["total_chunks"] > 0)


def derive_root_cause(result: dict, tc: TestCase) -> str:
    """Derive a root cause string for failing cases."""
    if not tc.should_match and not result["correctly_rejected"]:
        return (
            f"False positive: query matched at {result['top_similarity']:.1f}% similarity "
            f"despite being out of scope"
        )
    if result["top_similarity"] == 0 and result["total_chunks"] == 0:
        if tc.expected_solutions or tc.expected_assets:
            expected = tc.expected_solutions + tc.expected_assets
            return f"Relevance gate rejection or query too short — expected entities not found: {expected}"
        return "Relevance gate rejection or query too short for meaningful retrieval"
    if tc.expected_solutions or tc.expected_assets:
        expected = tc.expected_solutions + tc.expected_assets
        found = result["found_solutions"] + result["found_assets"]
        if found:
            return f"Retrieval found wrong entities: expected {expected}, got {found}"
        return f"Expected entities not found: {expected}"
    return "Unknown"


def format_expected(tc: TestCase) -> str:
    """Format the 'Expected' line for a test case."""
    if not tc.should_match:
        return "Should not match"
    parts = []
    if tc.expected_solutions:
        parts.append(f"Solutions: {', '.join(tc.expected_solutions)}")
    if tc.expected_assets:
        parts.append(f"Assets: {', '.join(tc.expected_assets)}")
    if parts:
        return "; ".join(parts)
    return "Open-ended (any relevant content)"


def render_single_turn(result: dict, tc: TestCase, passed: bool) -> str:
    """Render one single-turn test case as markdown."""
    status = "PASS" if passed else "FAIL"
    lines = [f"### [{status}] {result['description']}", ""]

    lines.append(f"**Query:** {result['query']}")
    lines.append(f"**Expected:** {format_expected(tc)}")

    if result["top_entity"]:
        lines.append(
            f"**Top Entity:** {result['top_entity_type']}:{result['top_entity']} "
            f"({result['top_confidence']:.1f}%)"
        )
    else:
        lines.append("**Top Entity:** None (0.0%)")

    if result["found_solutions"]:
        lines.append(f"**Found Solutions:** {', '.join(result['found_solutions'])}")
    if result["found_assets"]:
        lines.append(f"**Found Assets:** {', '.join(result['found_assets'])}")
    if result["content_types_hit"]:
        lines.append(f"**Content Types Hit:** {', '.join(result['content_types_hit'])}")

    lines.append("")

    entities = ", ".join(result["selected_entities"]) if result["selected_entities"] else "None"
    sections = ", ".join(result["selected_sections"]) if result["selected_sections"] else "None"
    lines.append(f"**Selection:** Entities: [{entities}] | Sections: [{sections}]")

    cd_parts = [
        f"Loaded: {'Yes' if result['companion_loaded'] else 'No'}",
        f"Deep link: {'Yes' if result['companion_has_deep_link'] else 'No'}",
        f"Assets: {'Yes' if result['companion_has_assets'] else 'No'}",
        f"Demos: {'Yes' if result['companion_has_demo_links'] else 'No'}",
        f"Client stories: {'Yes' if result['companion_has_client_stories'] else 'No'}",
        f"KX docs: {'Yes' if result['companion_has_kx_docs'] else 'No'}",
        f"Contacts: {'Yes' if result['companion_has_contacts'] else 'No'}",
    ]
    lines.append(f"**Companion Data:** {' | '.join(cd_parts)}")

    lines.append(
        f"**Optimization:** Original sim: {result['original_query_top_sim']:.1f}% | "
        f"Optimized sim: {result['optimized_query_top_sim']:.1f}% | "
        f"Delta: {result['optimization_delta']:+.1f}%"
    )

    if result["sub_queries"]:
        lines.append(f"**Sub-queries:** {result['sub_queries']}")

    if not passed:
        lines.append("")
        lines.append(f"**Root Cause:** {derive_root_cause(result, tc)}")

    if result.get("synthesis_response"):
        lines.append("")
        lines.append("**Synthesis Response:**")
        for line in result["synthesis_response"].split("\n"):
            lines.append(f"> {line}")

    lines.append("")
    return "\n".join(lines)


def render_multi_turn(scenario: dict) -> str:
    """Render one multi-turn scenario as markdown."""
    turns = scenario["turns"]
    total = len(turns)
    hits = sum(1 for t in turns if t["hit"])

    lines = [
        f"### {scenario['scenario'].replace('_', ' ').title()} ({hits}/{total})",
        "",
        f"**Description:** {scenario['description']}",
        "",
    ]

    for t in turns:
        status = "PASS" if t["hit"] else "FAIL"
        lines.append(f"**Turn {t['turn']}** [{status}]: {t['description']}")
        lines.append(f"- **Raw query:** {t['raw_query']}")
        lines.append(f"- **Enriched query:** {t['enriched_query']}")

        if t.get("expected_solutions"):
            lines.append(f"- **Expected solutions:** {t['expected_solutions']}")
        if t.get("expected_assets"):
            lines.append(f"- **Expected assets:** {t['expected_assets']}")

        found = []
        if t.get("found_solutions"):
            found.extend(t["found_solutions"])
        if t.get("found_assets"):
            found.extend(t["found_assets"])
        lines.append(f"- **Found:** {', '.join(found) if found else 'None'}")

        if t.get("top_entity"):
            lines.append(f"- **Top entity:** {t['top_entity']} ({t['top_confidence']:.1f}%)")

        lines.append("")

    return "\n".join(lines)


def compute_summary_stats(results: list[dict], lookup: dict[str, TestCase]) -> str:
    """Compute and render aggregate summary statistics."""
    lines = ["## Summary Statistics", ""]

    # Category hit rates
    lines.append("### Category Hit Rates")
    lines.append("")
    lines.append("| Category | Hit Rate | Avg Top Similarity |")
    lines.append("|----------|----------|-------------------|")

    by_cat: dict[str, list[dict]] = defaultdict(list)
    for r in results:
        tc = lookup.get(r["query"])
        cat = tc.category if tc else r["category"]
        by_cat[cat].append(r)

    for cat_key, cat_label in CATEGORY_ORDER:
        cases = by_cat.get(cat_key, [])
        if not cases:
            continue
        if cat_key == "negative":
            hits = sum(1 for r in cases if r["correctly_rejected"])
        else:
            hits = sum(
                1 for r in cases
                if (tc := lookup.get(r["query"])) and compute_pass_fail(r, tc)
            )
        avg_sim = sum(r["top_similarity"] for r in cases) / len(cases)
        lines.append(f"| {cat_label} | {hits}/{len(cases)} | {avg_sim:.1f}% |")

    lines.append("")

    # Companion completeness
    pos_with_chunks = [
        r for r in results
        if ((tc := lookup.get(r["query"])) and tc.should_match or tc is None) and r["total_chunks"] > 0
    ]
    if pos_with_chunks:
        n = len(pos_with_chunks)
        lines.append("### Companion Data Completeness")
        lines.append("")
        lines.append(f"Base: {n} positive cases with chunks")
        lines.append("")
        lines.append("| Metric | Rate |")
        lines.append("|--------|------|")
        for field_name, label in [
            ("companion_loaded", "Loaded"),
            ("companion_has_deep_link", "Has deep link"),
            ("companion_has_assets", "Has assets"),
            ("companion_has_kx_docs", "Has KX docs"),
            ("companion_has_demo_links", "Has demo links"),
            ("companion_has_client_stories", "Has client stories"),
            ("companion_has_contacts", "Has contacts"),
        ]:
            count = sum(1 for r in pos_with_chunks if r[field_name])
            pct = 100 * count // n
            lines.append(f"| {label} | {count}/{n} ({pct}%) |")
        lines.append("")

    # Optimization impact
    with_delta = [r for r in results if r["optimization_delta"] != 0 and r["total_chunks"] > 0]
    improved = [r for r in with_delta if r["optimization_delta"] > 0]
    regressed = [r for r in with_delta if r["optimization_delta"] < 0]
    lines.append("### Query Optimization Impact")
    lines.append("")
    lines.append(f"- Improved: {len(improved)} cases")
    lines.append(f"- Regressed: {len(regressed)} cases")
    if improved:
        avg_delta = sum(r["optimization_delta"] for r in improved) / len(improved)
        best = max(improved, key=lambda r: r["optimization_delta"])
        lines.append(f"- Average improvement: +{avg_delta:.1f}%")
        lines.append(f"- Largest: +{best['optimization_delta']:.1f}% ({best['query'][:80]})")
    lines.append("")

    return "\n".join(lines)


def generate():
    """Main generation function."""
    report = load_report()
    single_turn = report["single_turn"]
    multi_turn = report["multi_turn"]

    lookup = build_test_case_lookup(ALL_CASES)

    # Overall stats — use test case definitions for should_match (may differ from JSON)
    positive = [r for r in single_turn if (tc := lookup.get(r["query"])) and tc.should_match or tc is None]
    negative = [r for r in single_turn if (tc := lookup.get(r["query"])) and not tc.should_match]

    pos_hits = sum(1 for r in positive if (tc := lookup.get(r["query"])) and compute_pass_fail(r, tc))
    neg_hits = sum(1 for r in negative if r["correctly_rejected"])

    mt_turns = sum(len(s["turns"]) for s in multi_turn)
    mt_hits = sum(sum(1 for t in s["turns"] if t["hit"]) for s in multi_turn)

    lines = [
        "# ARC Retrieval Evaluation — Detailed Test Case Appendix",
        "",
        f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "**Source:** `output/eval_comprehensive_report.json`",
        "",
        "## Overview",
        "",
        f"- **Single-turn test cases:** {len(single_turn)}",
        f"- **Positive hit rate:** {pos_hits}/{len(positive)} ({100 * pos_hits / len(positive):.0f}%)",
        f"- **Negative rejection rate:** {neg_hits}/{len(negative)} ({100 * neg_hits / len(negative):.0f}%)",
        f"- **Multi-turn scenarios:** {len(multi_turn)} ({mt_turns} total turns, {mt_hits}/{mt_turns} hits)",
        "",
        "---",
        "",
        "## Table of Contents",
        "",
    ]
    for _, cat_label in CATEGORY_ORDER:
        anchor = cat_label.lower().replace(" ", "-")
        lines.append(f"- [{cat_label}](#{anchor})")
    lines.extend([
        "- [Multi-Turn Scenarios](#multi-turn-scenarios)",
        "- [Summary Statistics](#summary-statistics)",
        "",
        "---",
        "",
    ])

    # Single-turn by category — use test case definitions for category (may differ from JSON)
    by_cat: dict[str, list[dict]] = defaultdict(list)
    for r in single_turn:
        tc = lookup.get(r["query"])
        cat = tc.category if tc else r["category"]
        by_cat[cat].append(r)

    for cat_key, cat_label in CATEGORY_ORDER:
        cases = by_cat.get(cat_key, [])
        if not cases:
            continue

        if cat_key == "negative":
            hits = sum(1 for r in cases if r["correctly_rejected"])
            rate_label = "rejection"
        else:
            hits = sum(
                1 for r in cases
                if (tc := lookup.get(r["query"])) and compute_pass_fail(r, tc)
            )
            rate_label = "hit"

        avg_sim = sum(r["top_similarity"] for r in cases) / len(cases)
        lines.append(f"## {cat_label} ({hits}/{len(cases)} {rate_label} rate, avg top sim: {avg_sim:.1f}%)")
        lines.append("")

        for r in cases:
            tc = lookup.get(r["query"])
            if tc:
                passed = compute_pass_fail(r, tc)
            else:
                passed = r["solution_hit"] or r["asset_hit"]
            lines.append(render_single_turn(r, tc, passed))

        lines.extend(["---", ""])

    # Multi-turn
    lines.extend(["## Multi-Turn Scenarios", ""])
    total_turns = sum(len(s["turns"]) for s in multi_turn)
    total_hits = sum(sum(1 for t in s["turns"] if t["hit"]) for s in multi_turn)
    lines.append(f"**Overall:** {total_hits}/{total_turns} turns passed across {len(multi_turn)} scenarios")
    lines.append("")

    for scenario in multi_turn:
        lines.append(render_multi_turn(scenario))
        lines.extend(["---", ""])

    # Summary stats
    lines.append(compute_summary_stats(single_turn, lookup))

    content = "\n".join(lines)
    OUTPUT_FILE.write_text(content)
    print(f"Generated {OUTPUT_FILE} ({len(content):,} chars, {content.count(chr(10)):,} lines)")


if __name__ == "__main__":
    generate()
