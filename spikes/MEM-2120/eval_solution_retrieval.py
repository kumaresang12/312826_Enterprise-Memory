"""Solution retrieval evaluation for MEM-2544.

Tests how well the system selects the correct solution given a user query
and a pre-selected Standard Approach. Mirrors the MEM-2543 evaluation
pattern with test cases split into single-match, ambiguous, and no-match.

Usage:
    # Phase 1 only (vector retrieval)
    python eval_solution_retrieval.py --approach baseline --token <JWT>

    # Phase 3 (vector + LLM selection)
    python eval_solution_retrieval.py --approach two-phase --token <JWT> --openai-key <KEY>

    # Both approaches
    python eval_solution_retrieval.py --approach all --token <JWT> --openai-key <KEY>
"""

import argparse
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

from config import (
    EM_ACCESS_TOKEN,
    LLM_API_KEY,
    OUTPUT_DIR,
    SA_SUMMARIES_DIR,
)
from llm_client import call_llm
from solution_selection_service import (
    CANDIDATE_LIMIT,
    RETRIEVAL_FETCH_K,
    SYSTEM_PROMPT,
    RankedSolution,
    build_search_query,
    build_selection_prompt,
    deduplicate_candidates,
    parse_llm_response,
    retrieve_chunks,
)

log = logging.getLogger(__name__)

QUERY_DELAY_S = 0.5


def _load_sa_summary(sa_slug: str) -> str:
    """Load SA summary text for LLM prompt context."""
    filepath = SA_SUMMARIES_DIR / f"{sa_slug}.txt"
    if filepath.exists():
        return filepath.read_text(encoding="utf-8")
    return f"Standard Approach: {sa_slug.replace('-', ' ').title()}"


# ---------------------------------------------------------------------------
# Test case data structures
# ---------------------------------------------------------------------------


@dataclass
class SolutionMatchCase:
    query: str
    sa_slug: str
    expected_solution_slug: str


@dataclass
class AmbiguousCase:
    query: str
    sa_slug: str
    expected_solution_slugs: list[str]


@dataclass
class NoMatchCase:
    query: str
    sa_slug: str


# ---------------------------------------------------------------------------
# Test cases
#
# Each query is paired with a pre-selected SA (given, not tested) and the
# expected solution(s). These are based on known SA → solution relationships
# visible in the STMethods data and solution naming conventions.
# ---------------------------------------------------------------------------

SINGLE_MATCH_CASES: list[SolutionMatchCase] = [
    # SAP industry variants — confusable set
    SolutionMatchCase(
        "We need to transform our SAP ERP systems for our energy and oil & gas business",
        "sap-core",
        "energy-enterprise-transformation-on-sap-technologies",
    ),
    SolutionMatchCase(
        "We're implementing SAP S/4HANA for our utilities and power distribution company",
        "sap-core",
        "utilities-enterprise-transformation-on-sap-technologies",
    ),
    SolutionMatchCase(
        "We need SAP transformation for our mining and natural resources operations",
        "sap-core",
        "mining-enterprise-transformation-on-sap-technologies",
    ),
    SolutionMatchCase(
        "Our retail business needs to implement SAP S/4HANA for merchandising and supply chain",
        "sap-core",
        "retail-enterprise-transformation-on-sap-technologies",
    ),
    SolutionMatchCase(
        "We need SAP ERP implementation for our chemicals manufacturing operations",
        "sap-core",
        "chemicals-enterprise-transformation-on-sap-technologies",
    ),
    # Cost & Productivity
    SolutionMatchCase(
        "We need to reduce costs and improve operational productivity across our procurement and back-office functions",
        "cost-productivity-reinvention",
        "cost-productivity-reinvention",
    ),
    SolutionMatchCase(
        "We need to optimize our retail frontline workforce scheduling, improve associate productivity, and reduce store turnover",
        "art-reinvention",
        "frontline-workforce-management-for-retail",
    ),
    # Supply chain
    SolutionMatchCase(
        "We need autonomous fulfillment capabilities for our warehouse and transportation logistics",
        "journey-reinvented-operations",
        "autonomous-fulfillment",
    ),
    SolutionMatchCase(
        "We want to optimize our indirect procurement spend management with digital tools",
        "cost-productivity-reinvention",
        "indirect-spend-management",
    ),
    # Data & AI
    SolutionMatchCase(
        "We need to establish a modern data foundation and data strategy to power AI-driven analytics and insights across the enterprise",
        "data-platform-modernization",
        "data-services",
    ),
    SolutionMatchCase(
        "We need to scale generative AI adoption across our enterprise with a comprehensive AI strategy and agentic solutions",
        "generative-ai-agent-delivery",
        "advanced-ai",
    ),
    # Industry-specific
    SolutionMatchCase(
        "We need to accelerate our clinical trials and improve patient recruitment for drug development",
        "art-reinvention",
        "accelerate-clinical-solution",
    ),
    SolutionMatchCase(
        "We want to transform our banking operations with intelligent automation and AI",
        "journey-reinvented-operations",
        "reimagine-banking-operations",
    ),
    SolutionMatchCase(
        "We need to transform our insurance underwriting with AI and automation",
        "journey-reinvented-operations",
        "ai-led-insurance-transformation-for-underwriting",
    ),
    # Talent & HR
    SolutionMatchCase(
        "We need a comprehensive talent transformation program to reskill our workforce",
        "art-reinvention",
        "talent-transformation",
    ),
    # Oracle
    SolutionMatchCase(
        "We're implementing Oracle Fusion Cloud ERP for our enterprise",
        "oracle-fusion-transformation",
        "enterprise-transformation-on-oracle",
    ),
    # Cybersecurity
    SolutionMatchCase(
        "We need to strengthen our cybersecurity posture and implement threat detection",
        "continuous-threat-exposure-management-ctem",
        "cybersecurity",
    ),
    # Application transformation
    SolutionMatchCase(
        "We want to modernize our legacy applications and move them to the cloud",
        "application-migration-modernization-replatforming",
        "application-transformation",
    ),
    # HR
    SolutionMatchCase(
        "We need to transform our HR processes and implement a new HR platform",
        "art-reinvention",
        "hr-transformation",
    ),
    # Payments
    SolutionMatchCase(
        "We need to modernize our payments infrastructure for real-time processing",
        "journey-reinvented-operations",
        "payments-transformation",
    ),
    # Sustainability
    SolutionMatchCase(
        "We want to develop a comprehensive sustainability strategy with measurable targets",
        "transformation-strategy-integrated-roadmap",
        "sustainability-strategy",
    ),
    # Responsible AI
    SolutionMatchCase(
        "We need to implement responsible AI governance and ethical AI frameworks",
        "responsible-ai",
        "responsible-ai",
    ),
    # Life sciences
    SolutionMatchCase(
        "Our life sciences company needs SAP S/4HANA for pharmaceutical manufacturing and distribution",
        "sap-core",
        "life-sciences-enterprise-transformation-on-sap-technologies",
    ),
    # Digital commerce
    SolutionMatchCase(
        "We want to grow our digital commerce and e-commerce capabilities for our consumer goods business",
        "ecommerce-implementation",
        "grow-digital-commerce-for-consumer-goods-retail-and-travel",
    ),
    # Salesforce
    SolutionMatchCase(
        "We want to create personalized customer experiences using Salesforce CRM and marketing cloud",
        "salesforce-value-transformation-delivery",
        "personalized-experiences-on-salesforce",
    ),
]

AMBIGUOUS_CASES: list[AmbiguousCase] = [
    AmbiguousCase(
        "We need SAP transformation for our industrial business",
        "sap-core",
        [
            "industrial-enterprise-transformation-on-sap-technologies",
            "enterprise-transformation-on-sap-technologies",
        ],
    ),
    AmbiguousCase(
        "We want to transform our supply chain with digital capabilities",
        "journey-reinvented-operations",
        [
            "autonomous-supply-chain",
            "autonomous-fulfillment",
            "direct-materials-supply-chain",
        ],
    ),
    AmbiguousCase(
        "We need a data and AI transformation for our business",
        "data-platform-modernization",
        [
            "data-services",
            "advanced-ai",
        ],
    ),
    AmbiguousCase(
        "We need to transform our marketing and customer experience",
        "art-reinvention",
        [
            "marketing-content-activation",
            "personalized-experiences-on-salesforce",
        ],
    ),
    AmbiguousCase(
        "We want to improve our finance operations with intelligent automation",
        "journey-reinvented-operations",
        [
            "intelligent-finance-operations",
            "cost-productivity-reinvention",
        ],
    ),
    AmbiguousCase(
        "We need to implement sustainability reporting and analytics across our operations",
        "transformation-strategy-integrated-roadmap",
        [
            "sustainability-measurement-analytics-performance",
            "sustainability-strategy",
            "sustainable-value-chain",
        ],
    ),
    AmbiguousCase(
        "We want to transform our talent management and workforce skills for the digital age",
        "art-reinvention",
        [
            "talent-transformation",
            "talent-transformation-for-technology",
        ],
    ),
]

NO_MATCH_CASES: list[NoMatchCase] = [
    NoMatchCase(
        "We need to plan a corporate team-building retreat in the mountains",
        "art-reinvention",
    ),
    NoMatchCase(
        "We want to redesign our company logo and visual brand identity",
        "transformation-strategy-integrated-roadmap",
    ),
    NoMatchCase(
        "We need legal advice on international patent filing procedures",
        "responsible-ai",
    ),
    NoMatchCase(
        "We want to produce a documentary film about our company history",
        "generative-ai-agent-delivery",
    ),
    NoMatchCase(
        "We need catering services for our annual shareholder meeting",
        "cost-productivity-reinvention",
    ),
]

# Confusable groups for the report
SIMILAR_SOLUTION_GROUPS = {
    "SAP Industry Variants": [
        "energy-enterprise-transformation-on-sap-technologies",
        "utilities-enterprise-transformation-on-sap-technologies",
        "mining-enterprise-transformation-on-sap-technologies",
        "retail-enterprise-transformation-on-sap-technologies",
        "chemicals-enterprise-transformation-on-sap-technologies",
        "industrial-enterprise-transformation-on-sap-technologies",
        "comms-media-enterprise-transformation-on-sap-technologies",
        "life-sciences-enterprise-transformation-on-sap-technologies",
        "enterprise-transformation-on-sap-technologies",
    ],
    "Cost & Productivity": [
        "cost-productivity-reinvention",
        "indirect-spend-management",
    ],
    "Supply Chain": [
        "autonomous-supply-chain",
        "autonomous-fulfillment",
        "direct-materials-supply-chain",
        "customer-centric-supply-chain-ccsc-for-retail",
    ],
}


# ---------------------------------------------------------------------------
# Retrieval and evaluation
# ---------------------------------------------------------------------------


@dataclass
class QueryResult:
    query: str
    sa_slug: str
    ranked_solutions: list[RankedSolution] = field(default_factory=list)
    llm_selection: str | None = None
    phase1_ranked: list[RankedSolution] = field(default_factory=list)


def _llm_select(
    query: str,
    sa_slug: str,
    candidates: list[RankedSolution],
    openai_key: str,
) -> str | None:
    """Use LLM to select best solution from candidates, reusing service logic."""
    sa_summary = _load_sa_summary(sa_slug)
    candidate_slugs = [c.slug for c in candidates]
    user_prompt, valid_slugs = build_selection_prompt(query, sa_summary, candidate_slugs)
    if not valid_slugs:
        return None
    raw = call_llm(SYSTEM_PROMPT, user_prompt, temperature=0.0, max_tokens=100, api_key=openai_key)
    return parse_llm_response(raw, valid_slugs)


def retrieve_baseline(query: str, sa_slug: str, token: str) -> QueryResult:
    """Phase 1 only: vector retrieval."""
    sa_summary = _load_sa_summary(sa_slug)
    search_query = build_search_query(query, sa_slug, sa_summary)
    chunks = retrieve_chunks(search_query, token)
    ranked = deduplicate_candidates(chunks, top_k=10)
    return QueryResult(query=query, sa_slug=sa_slug, ranked_solutions=ranked)


def retrieve_two_phase(query: str, sa_slug: str, token: str, openai_key: str) -> QueryResult:
    """Phase 1 + Phase 3: vector retrieval + LLM selection."""
    sa_summary = _load_sa_summary(sa_slug)
    search_query = build_search_query(query, sa_slug, sa_summary)
    chunks = retrieve_chunks(search_query, token)
    ranked = deduplicate_candidates(chunks, top_k=10)
    candidates = ranked[:CANDIDATE_LIMIT]

    llm_pick = _llm_select(query, sa_slug, candidates, openai_key)

    return QueryResult(
        query=query,
        sa_slug=sa_slug,
        ranked_solutions=ranked,
        llm_selection=llm_pick,
        phase1_ranked=candidates,
    )


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


def _rank_of(result: QueryResult, expected: str) -> int | None:
    """1-based rank of expected slug in result, or None."""
    for i, sol in enumerate(result.ranked_solutions, 1):
        if sol.slug == expected:
            return i
    return None


def compute_single_metrics(results: list[QueryResult], cases: list[SolutionMatchCase]) -> dict:
    n = len(cases)
    recall_1 = recall_3 = recall_5 = 0
    mrr_sum = 0.0
    per_query = []

    for result, case in zip(results, cases):
        rank = _rank_of(result, case.expected_solution_slug)
        if rank is not None:
            if rank <= 1:
                recall_1 += 1
            if rank <= 3:
                recall_3 += 1
            if rank <= 5:
                recall_5 += 1
            mrr_sum += 1.0 / rank

        per_query.append({
            "query": case.query[:80],
            "sa_slug": case.sa_slug,
            "expected": case.expected_solution_slug,
            "rank": rank,
            "top1": result.ranked_solutions[0].slug if result.ranked_solutions else None,
            "top1_sim": result.ranked_solutions[0].similarity if result.ranked_solutions else 0,
        })

    return {
        "n": n,
        "recall_1": recall_1,
        "recall_3": recall_3,
        "recall_5": recall_5,
        "mrr": mrr_sum / n if n else 0,
        "per_query": per_query,
    }


def compute_two_phase_single_metrics(results: list[QueryResult], cases: list[SolutionMatchCase]) -> dict:
    phase1 = compute_single_metrics(results, cases)
    n = len(cases)

    llm_correct = 0
    candidate_present = 0
    llm_correct_when_present = 0

    per_query = []
    for result, case in zip(results, cases):
        phase1_slugs = [s.slug for s in (result.phase1_ranked or [])]
        present = case.expected_solution_slug in phase1_slugs
        if present:
            candidate_present += 1

        correct = result.llm_selection == case.expected_solution_slug
        if correct:
            llm_correct += 1
        if present and correct:
            llm_correct_when_present += 1

        # Compute vector rank for reporting
        rank = None
        for i, sol in enumerate(result.ranked_solutions, 1):
            if sol.slug == case.expected_solution_slug:
                rank = i
                break

        per_query.append({
            "query": case.query[:80],
            "sa_slug": case.sa_slug,
            "expected": case.expected_solution_slug,
            "llm_selected": result.llm_selection,
            "correct": correct,
            "candidate_present": present,
            "candidates": [s.slug for s in (result.phase1_ranked or [])],
            "rank": rank,
        })

    return {
        "phase1": phase1,
        "llm_accuracy": llm_correct / n if n else 0,
        "llm_accuracy_when_present": llm_correct_when_present / candidate_present if candidate_present else 0,
        "candidate_presence_rate": candidate_present / n if n else 0,
        "llm_correct": llm_correct,
        "candidate_present": candidate_present,
        "per_query": per_query,
    }


def compute_ambiguous_metrics(results: list[QueryResult], cases: list[AmbiguousCase], two_phase: bool = False) -> dict:
    n = len(cases)
    coverage_5_sum = 0.0
    any_hit = 0
    llm_hit = 0

    per_query = []
    for result, case in zip(results, cases):
        top5 = {s.slug for s in result.ranked_solutions[:5]}
        expected = set(case.expected_solution_slugs)
        hits = expected & top5
        coverage = len(hits) / len(expected) if expected else 0
        coverage_5_sum += coverage
        if hits:
            any_hit += 1
        if two_phase and result.llm_selection in expected:
            llm_hit += 1

        per_query.append({
            "query": case.query[:80],
            "sa_slug": case.sa_slug,
            "expected": case.expected_solution_slugs,
            "hits_in_top5": list(hits),
            "coverage": coverage,
            "llm_selected": result.llm_selection if two_phase else None,
        })

    metrics = {
        "n": n,
        "coverage_5": coverage_5_sum / n if n else 0,
        "any_hit_rate": any_hit / n if n else 0,
        "per_query": per_query,
    }
    if two_phase:
        metrics["llm_hit_rate"] = llm_hit / n if n else 0

    return metrics


def compute_nomatch_metrics(results: list[QueryResult], cases: list[NoMatchCase], two_phase: bool = False) -> dict:
    n = len(cases)
    max_sims = []

    per_query = []
    for result, case in zip(results, cases):
        top1_sim = result.ranked_solutions[0].similarity if result.ranked_solutions else 0
        max_sims.append(top1_sim)
        rejected = result.llm_selection is None if two_phase else None

        per_query.append({
            "query": case.query[:80],
            "sa_slug": case.sa_slug,
            "top1": result.ranked_solutions[0].slug if result.ranked_solutions else None,
            "top1_sim": top1_sim,
            "llm_rejected": rejected,
        })

    metrics = {"n": n, "max_sims": max_sims, "per_query": per_query}
    if two_phase:
        rejections = sum(1 for r in results if r.llm_selection is None)
        metrics["llm_rejection_rate"] = rejections / n if n else 0

    return metrics


# ---------------------------------------------------------------------------
# Report generation
# ---------------------------------------------------------------------------


def _generate_report(
    approach: str,
    single_metrics: dict,
    ambiguous_metrics: dict,
    nomatch_metrics: dict,
) -> str:
    """Generate markdown evaluation report."""
    lines = [
        f"# MEM-2544 Solution Retrieval Evaluation — {approach}",
        f"\nGenerated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        f"\n## Single-Match ({single_metrics.get('n', single_metrics.get('phase1', {}).get('n', 0))} queries)\n",
    ]

    if "phase1" in single_metrics:
        p1 = single_metrics["phase1"]
        lines.append(f"### Phase 1 (Vector Retrieval)")
        lines.append(f"- Recall@1: {p1['recall_1']}/{p1['n']} ({p1['recall_1']/p1['n']*100:.1f}%)")
        lines.append(f"- Recall@3: {p1['recall_3']}/{p1['n']} ({p1['recall_3']/p1['n']*100:.1f}%)")
        lines.append(f"- Recall@5: {p1['recall_5']}/{p1['n']} ({p1['recall_5']/p1['n']*100:.1f}%)")
        lines.append(f"- MRR: {p1['mrr']:.3f}")
        lines.append(f"\n### Phase 3 (LLM Selection)")
        lines.append(f"- LLM Accuracy: {single_metrics['llm_correct']}/{single_metrics.get('phase1',{}).get('n',0)} ({single_metrics['llm_accuracy']*100:.1f}%)")
        lines.append(f"- Candidate Presence Rate: {single_metrics['candidate_present']}/{single_metrics.get('phase1',{}).get('n',0)} ({single_metrics['candidate_presence_rate']*100:.1f}%)")
        cp = single_metrics['candidate_present']
        if cp > 0:
            lines.append(f"- LLM Accuracy (when present): {single_metrics['llm_accuracy_when_present']*100:.1f}%")
    else:
        lines.append(f"- Recall@1: {single_metrics['recall_1']}/{single_metrics['n']} ({single_metrics['recall_1']/single_metrics['n']*100:.1f}%)")
        lines.append(f"- Recall@3: {single_metrics['recall_3']}/{single_metrics['n']} ({single_metrics['recall_3']/single_metrics['n']*100:.1f}%)")
        lines.append(f"- Recall@5: {single_metrics['recall_5']}/{single_metrics['n']} ({single_metrics['recall_5']/single_metrics['n']*100:.1f}%)")
        lines.append(f"- MRR: {single_metrics['mrr']:.3f}")

    # Per-query details
    lines.append("\n### Per-Query Details\n")
    lines.append("| Query | SA | Expected | Result | Rank |")
    lines.append("|-------|-----|----------|--------|------|")
    pq_key = "per_query"
    for pq in single_metrics.get(pq_key, single_metrics.get("phase1", {}).get(pq_key, [])):
        expected = pq.get("expected", "")
        if "llm_selected" in pq:
            result_val = pq["llm_selected"] or "(none)"
            mark = "+" if pq.get("correct") else "-"
        else:
            result_val = pq.get("top1", "")
            mark = "+" if pq.get("rank") == 1 else "-"
        rank = pq.get("rank", "miss")
        lines.append(f"| {mark} {pq['query'][:50]}... | {pq['sa_slug']} | {expected} | {result_val} | {rank} |")

    # Ambiguous
    lines.append(f"\n## Ambiguous ({ambiguous_metrics['n']} queries)\n")
    lines.append(f"- Coverage@5: {ambiguous_metrics['coverage_5']*100:.1f}%")
    lines.append(f"- Any Hit Rate: {ambiguous_metrics['any_hit_rate']*100:.1f}%")
    if "llm_hit_rate" in ambiguous_metrics:
        lines.append(f"- LLM Hit Rate: {ambiguous_metrics['llm_hit_rate']*100:.1f}%")

    # No-match
    lines.append(f"\n## No-Match ({nomatch_metrics['n']} queries)\n")
    if "llm_rejection_rate" in nomatch_metrics:
        lines.append(f"- LLM Rejection Rate: {nomatch_metrics['llm_rejection_rate']*100:.1f}%")
    lines.append(f"- Max similarities: {[f'{s:.1f}' for s in nomatch_metrics['max_sims']]}")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main evaluation runner
# ---------------------------------------------------------------------------


def run_evaluation(approach: str, token: str, openai_key: str = "") -> None:
    """Run evaluation and save results."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    two_phase = approach in ("two-phase", "all")

    # Single-match
    log.info("Running %d single-match queries...", len(SINGLE_MATCH_CASES))
    single_results = []
    for case in SINGLE_MATCH_CASES:
        if two_phase:
            result = retrieve_two_phase(case.query, case.sa_slug, token, openai_key)
        else:
            result = retrieve_baseline(case.query, case.sa_slug, token)
        single_results.append(result)
        time.sleep(QUERY_DELAY_S)

    # Ambiguous
    log.info("Running %d ambiguous queries...", len(AMBIGUOUS_CASES))
    ambiguous_results = []
    for case in AMBIGUOUS_CASES:
        if two_phase:
            result = retrieve_two_phase(case.query, case.sa_slug, token, openai_key)
        else:
            result = retrieve_baseline(case.query, case.sa_slug, token)
        ambiguous_results.append(result)
        time.sleep(QUERY_DELAY_S)

    # No-match
    log.info("Running %d no-match queries...", len(NO_MATCH_CASES))
    nomatch_results = []
    for case in NO_MATCH_CASES:
        if two_phase:
            result = retrieve_two_phase(case.query, case.sa_slug, token, openai_key)
        else:
            result = retrieve_baseline(case.query, case.sa_slug, token)
        nomatch_results.append(result)
        time.sleep(QUERY_DELAY_S)

    # Compute metrics
    if two_phase:
        single_metrics = compute_two_phase_single_metrics(single_results, SINGLE_MATCH_CASES)
    else:
        single_metrics = compute_single_metrics(single_results, SINGLE_MATCH_CASES)

    ambiguous_metrics = compute_ambiguous_metrics(ambiguous_results, AMBIGUOUS_CASES, two_phase=two_phase)
    nomatch_metrics = compute_nomatch_metrics(nomatch_results, NO_MATCH_CASES, two_phase=two_phase)

    # Generate report
    report = _generate_report(approach, single_metrics, ambiguous_metrics, nomatch_metrics)
    report_path = OUTPUT_DIR / f"eval_report_{approach}.md"
    report_path.write_text(report, encoding="utf-8")
    log.info("Report saved to %s", report_path)

    # Save raw results JSON
    raw_results = {
        "approach": approach,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "single_match": {
            "metrics": {k: v for k, v in single_metrics.items() if k != "per_query"},
            "per_query": single_metrics.get("per_query", single_metrics.get("phase1", {}).get("per_query", [])),
        },
        "ambiguous": ambiguous_metrics,
        "no_match": nomatch_metrics,
    }
    json_path = OUTPUT_DIR / f"eval_results_{approach}.json"
    json_path.write_text(json.dumps(raw_results, indent=2, default=str), encoding="utf-8")
    log.info("Raw results saved to %s", json_path)

    # Print summary
    if two_phase:
        p1 = single_metrics["phase1"]
        print(f"\n{'='*60}")
        print(f"MEM-2544 Evaluation — {approach}")
        print(f"{'='*60}")
        print(f"Single-match ({p1['n']} queries):")
        print(f"  Phase 1 Recall@1: {p1['recall_1']}/{p1['n']} ({p1['recall_1']/p1['n']*100:.1f}%)")
        print(f"  Phase 1 Recall@5: {p1['recall_5']}/{p1['n']} ({p1['recall_5']/p1['n']*100:.1f}%)")
        print(f"  Phase 3 LLM Accuracy: {single_metrics['llm_correct']}/{p1['n']} ({single_metrics['llm_accuracy']*100:.1f}%)")
        print(f"  Candidate Presence: {single_metrics['candidate_present']}/{p1['n']} ({single_metrics['candidate_presence_rate']*100:.1f}%)")
    else:
        print(f"\n{'='*60}")
        print(f"MEM-2544 Evaluation — {approach}")
        print(f"{'='*60}")
        print(f"Single-match ({single_metrics['n']} queries):")
        print(f"  Recall@1: {single_metrics['recall_1']}/{single_metrics['n']} ({single_metrics['recall_1']/single_metrics['n']*100:.1f}%)")
        print(f"  Recall@5: {single_metrics['recall_5']}/{single_metrics['n']} ({single_metrics['recall_5']/single_metrics['n']*100:.1f}%)")
        print(f"  MRR: {single_metrics['mrr']:.3f}")

    print(f"Ambiguous ({ambiguous_metrics['n']} queries):")
    print(f"  Coverage@5: {ambiguous_metrics['coverage_5']*100:.1f}%")
    if "llm_rejection_rate" in nomatch_metrics:
        print(f"No-match ({nomatch_metrics['n']} queries):")
        print(f"  LLM Rejection Rate: {nomatch_metrics['llm_rejection_rate']*100:.1f}%")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    parser = argparse.ArgumentParser(description="MEM-2544 Solution Retrieval Evaluation")
    parser.add_argument(
        "--approach",
        choices=["baseline", "two-phase", "all"],
        default="baseline",
        help="Evaluation approach",
    )
    parser.add_argument("--token", help="EM access token")
    parser.add_argument("--openai-key", help="LLM API key for two-phase")
    args = parser.parse_args()

    token = args.token or EM_ACCESS_TOKEN
    if not token:
        print("ERROR: No EM access token. Provide via .env or --token flag.")
        raise SystemExit(1)

    openai_key = args.openai_key or LLM_API_KEY

    if args.approach == "all":
        run_evaluation("baseline", token)
        run_evaluation("two-phase", token, openai_key)
    else:
        run_evaluation(args.approach, token, openai_key)


if __name__ == "__main__":
    main()
