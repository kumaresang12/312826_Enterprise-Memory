"""Comprehensive evaluation framework for ARC retrieval quality.

Evaluates across 7 dimensions:
1. Retrieval Accuracy — Does the system find the right entities?
2. Content Type Relevance — Does it retrieve the right type of document?
3. Confidence Calibration — Do similarity scores correlate with actual relevance?
4. Negative Rejection — Does it correctly handle unanswerable queries?
5. Query Optimization Impact — Does LLM reformulation improve results?
6. Companion Data Integrity — Does structured data load correctly for matched entities?
7. Synthesis Quality — Does the final LLM response correctly use the retrieved data?

Usage:
    python eval_comprehensive.py --token <JWT>
    python eval_comprehensive.py --token <JWT> --category discover
    python eval_comprehensive.py --token <JWT> --skip-synthesis
    python eval_comprehensive.py --token <JWT> --skip-optimization-comparison
"""

import argparse
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from config import COMPANION_BUDGET_CHARS, EM_ACCESS_TOKEN, OUTPUT_DIR
from retrieval_service import retrieve, retrieve_chunks
from query_optimizer import optimize_query
from selection_service import identify_entities, load_companion, Entity
from llm_client import call_llm

log = logging.getLogger(__name__)

QUERY_DELAY_S = 1.0


# ---------------------------------------------------------------------------
# Test Case Definitions
# ---------------------------------------------------------------------------

@dataclass
class TestCase:
    query: str
    category: str
    subcategory: str
    description: str
    expected_solutions: list[str] = field(default_factory=list)
    expected_assets: list[str] = field(default_factory=list)
    expected_content_types: list[str] = field(default_factory=list)
    should_match: bool = True  # False for negative cases
    notes: str = ""


# ── DISCOVER (12 cases) ──────────────────────────────────────────────────

DISCOVER_CASES = [
    TestCase(
        query="What solutions can help a retail client improve supply chain resilience?",
        category="discover", subcategory="open_ended",
        description="Open-ended challenge exploration — retail supply chain",
        expected_content_types=["discovery", "business-context"],
    ),
    TestCase(
        query="What solutions do we have for banking?",
        category="discover", subcategory="industry",
        description="Industry-scoped discovery — banking (31 known solutions)",
        expected_content_types=["discovery"],
    ),
    TestCase(
        query="What do we offer around SAP S/4HANA?",
        category="discover", subcategory="technology",
        description="Technology-led discovery — SAP (multiple SAP solutions exist)",
        expected_solutions=["enterprise-transformation-on-sap-technologies"],
        expected_content_types=["discovery", "components"],
    ),
    TestCase(
        query="What GenAI-powered solutions and assets do we have?",
        category="discover", subcategory="genai",
        description="GenAI-focused discovery (303 GenAI assets across solutions)",
    ),
    TestCase(
        query="What's available on the myConcerto platform?",
        category="discover", subcategory="platform",
        description="Platform-based discovery — myConcerto (185 known assets)",
    ),
    TestCase(
        query="What's available on the SynOps platform?",
        category="discover", subcategory="platform",
        description="Platform-based discovery — SynOps",
    ),
    TestCase(
        query="I need tools for procurement diagnostics and spend optimization",
        category="discover", subcategory="use_case",
        description="Use-case-driven discovery — procurement",
        expected_solutions=["indirect-spend-management"],
    ),
    TestCase(
        query="What do we offer for insurance transformation?",
        category="discover", subcategory="industry",
        description="Industry discovery — insurance (multiple insurance solutions)",
        expected_solutions=["ai-led-insurance-transformation-for-claims",
                           "ai-led-insurance-transformation-for-underwriting"],
    ),
    TestCase(
        query="Solutions for cost efficiency in manufacturing",
        category="discover", subcategory="open_ended",
        description="Open-ended — cost + manufacturing",
    ),
    TestCase(
        query="What can we offer a telecommunications client?",
        category="discover", subcategory="industry",
        description="Industry discovery — communications/media",
    ),
    TestCase(
        query="Do we have any solutions for clinical trials?",
        category="discover", subcategory="domain",
        description="Domain-specific discovery — clinical",
        expected_solutions=["accelerate-clinical-solution"],
    ),
    TestCase(
        query="What offerings exist within the Indirect Spend Management solution?",
        category="discover", subcategory="offering",
        description="Offering-based discovery within a known solution",
        expected_solutions=["indirect-spend-management"],
    ),
    # ── Consultant-oriented discover cases ──
    TestCase(
        query="I'm preparing for a pitch to a mid-size P&C insurer who wants to cut claims processing costs — what do we have?",
        category="discover", subcategory="consultant_pitch",
        description="Consultant preparing for client pitch — insurance claims cost reduction",
        expected_solutions=["ai-led-insurance-transformation-for-claims",
                           "insurance-future-ready-technology-and-operations"],
    ),
    TestCase(
        query="We're responding to an RFP for a utilities company looking at SAP modernization — what's relevant?",
        category="discover", subcategory="consultant_rfp",
        description="RFP response — utilities SAP modernization",
        expected_solutions=["utilities-enterprise-transformation-on-sap-technologies"],
    ),
    TestCase(
        query="My client is a life sciences company asking about digital lab capabilities — do we have anything?",
        category="discover", subcategory="consultant_client",
        description="Client-driven discovery — life sciences digital lab",
        expected_solutions=["digital-lab-transformation"],
    ),
]

# ── UNDERSTAND (10 cases) ────────────────────────────────────────────────

UNDERSTAND_CASES = [
    TestCase(
        query="Tell me about the Advanced AI solution",
        category="understand", subcategory="deep_dive",
        description="Solution deep dive — exact name match",
        expected_solutions=["advanced-ai"],
        expected_content_types=["discovery", "narrative"],
    ),
    TestCase(
        query="What problem does the Indirect Spend Management solution solve?",
        category="understand", subcategory="problem_framing",
        description="Problem framing — business context focus",
        expected_solutions=["indirect-spend-management"],
        expected_content_types=["business-context", "discovery"],
    ),
    TestCase(
        query="How does the Energy SAP solution apply specifically to downstream oil and gas?",
        category="understand", subcategory="industry_context",
        description="Industry-contextualized explanation",
        expected_solutions=["energy-enterprise-transformation-on-sap-technologies"],
    ),
    TestCase(
        query="What measurable outcomes does the HR Transformation solution deliver?",
        category="understand", subcategory="value_metrics",
        description="Value metrics query — ST360 content",
        expected_solutions=["hr-transformation"],
        expected_content_types=["value-metrics"],
    ),
    TestCase(
        query="Who do we partner with for the Energy SAP solution?",
        category="understand", subcategory="ecosystem",
        description="Ecosystem/partner query",
        expected_solutions=["energy-enterprise-transformation-on-sap-technologies"],
        expected_content_types=["ecosystem"],
    ),
    TestCase(
        query="What's the difference between AI-led Insurance Transformation for Claims vs Underwriting?",
        category="understand", subcategory="comparison",
        description="Solution comparison — two related solutions",
        expected_solutions=["ai-led-insurance-transformation-for-claims",
                           "ai-led-insurance-transformation-for-underwriting"],
    ),
    TestCase(
        query="How is the After-Sales Service Reinvention solution typically delivered?",
        category="understand", subcategory="execution_model",
        description="Execution model explanation",
        expected_solutions=["after-sales-service-reinvention"],
        expected_content_types=["components"],
    ),
    TestCase(
        query="What's our sustainability angle for the Advanced AI solution?",
        category="understand", subcategory="sustainability",
        description="Sustainability positioning query",
        expected_solutions=["advanced-ai"],
        expected_content_types=["sustainability"],
    ),
    TestCase(
        query="Explain the AI Academy solution and what it covers",
        category="understand", subcategory="deep_dive",
        description="Solution deep dive — AI Academy",
        expected_solutions=["ai-academy"],
    ),
    TestCase(
        query="What competitive advantages does the Indirect Spend Management solution have?",
        category="understand", subcategory="differentiation",
        description="USP/differentiation query",
        expected_solutions=["indirect-spend-management"],
        expected_content_types=["usp"],
    ),
    # ── Consultant-oriented understand cases ──
    TestCase(
        query="A client asked how we use AI in underwriting — what can I tell them about our approach and what results we've delivered?",
        category="understand", subcategory="consultant_client_question",
        description="Consultant fielding client question — AI in underwriting",
        expected_solutions=["ai-led-insurance-transformation-for-underwriting"],
        expected_content_types=["narrative", "evidence"],
    ),
    TestCase(
        query="My client's CEO keeps asking about reducing expense ratios — what proof points do we have around cost savings in insurance operations?",
        category="understand", subcategory="consultant_exec_question",
        description="Consultant needs executive-level cost proof points — insurance",
        expected_solutions=["insurance-future-ready-technology-and-operations"],
        expected_content_types=["value-metrics", "evidence"],
    ),
    TestCase(
        query="I just got staffed on an insurance technology modernization engagement — what should I know about our offerings and delivery approach?",
        category="understand", subcategory="consultant_onboarding",
        description="Consultant onboarding onto engagement — insurance tech",
        expected_solutions=["insurance-future-ready-technology-and-operations"],
    ),
    TestCase(
        query="Who should I contact about the Energy Enterprise Transformation on SAP Technologies solution?",
        category="understand", subcategory="contacts",
        description="Expert emails and experts deep link returned",
        expected_solutions=["energy-enterprise-transformation-on-sap-technologies"],
    ),
]

# ── DECIDE (8 cases) ─────────────────────────────────────────────────────

DECIDE_CASES = [
    TestCase(
        query="Help me build a proposal for the Energy Enterprise Transformation on SAP Technologies solution",
        category="decide", subcategory="proposal",
        description="Proposal generation — known solution",
        expected_solutions=["energy-enterprise-transformation-on-sap-technologies"],
    ),
    TestCase(
        query="What proof points and client stories do we have for HR Transformation?",
        category="decide", subcategory="proof_points",
        description="Proof point assembly — client stories",
        expected_solutions=["hr-transformation"],
        expected_content_types=["evidence"],
    ),
    TestCase(
        query="What differentiates us in the indirect spend management space? Give me three bullet points",
        category="decide", subcategory="differentiators",
        description="Differentiator extraction for proposal",
        expected_solutions=["indirect-spend-management"],
        expected_content_types=["usp"],
    ),
    TestCase(
        query="Which assets should I include in a proposal for the AI Academy solution?",
        category="decide", subcategory="asset_recommendation",
        description="Asset recommendation for proposal",
        expected_solutions=["ai-academy"],
        expected_content_types=["assets-in-context"],
    ),
    TestCase(
        query="Show me assets with demos I can present to a banking client",
        category="decide", subcategory="demo_assembly",
        description="Demo and evidence assembly — banking context",
    ),
    TestCase(
        query="What thought leadership supports the Advanced AI solution?",
        category="decide", subcategory="thought_leadership",
        description="Thought leadership for pitch support",
        expected_solutions=["advanced-ai"],
        expected_content_types=["evidence"],
    ),
    TestCase(
        query="What sustainability positioning can we use for the industrial SAP solution?",
        category="decide", subcategory="sustainability_positioning",
        description="Sustainability positioning for proposal",
        expected_solutions=["industrial-enterprise-transformation-on-sap-technologies"],
        expected_content_types=["sustainability"],
    ),
    TestCase(
        query="What client stories do we have in the insurance industry?",
        category="decide", subcategory="industry_stories",
        description="Client stories filtered by industry",
        expected_content_types=["evidence"],
    ),
    # ── Consultant-oriented decide cases ──
    TestCase(
        query="I need to send my client the Reinvention Console link for the Energy SAP solution — can you get me the URL?",
        category="decide", subcategory="companion_deep_link",
        description="Companion data: deep link URL retrieval",
        expected_solutions=["energy-enterprise-transformation-on-sap-technologies"],
        notes="Deep link must come from companion JSON, not hallucinated",
    ),
    TestCase(
        query="Are there any KX documents I can share with the client for HR Transformation?",
        category="decide", subcategory="companion_kx_docs",
        description="Companion data: KX document links",
        expected_solutions=["hr-transformation"],
        notes="KX doc titles and URLs only exist in companion JSON",
    ),
    TestCase(
        query="What are the featured assets for the insurance claims solution and do any of them have demos?",
        category="decide", subcategory="companion_featured_assets",
        description="Companion data: featured assets with demo links",
        expected_solutions=["ai-led-insurance-transformation-for-claims"],
        notes="Featured flag and demo links are in companion JSON — AI Refinery, Cognitive Insurance Platform, SynOps for Insurance",
    ),
    TestCase(
        query="Is there a demo video I can show for GenWizard for SAP?",
        category="decide", subcategory="companion_asset_demo",
        description="Companion data: specific asset demo link",
        expected_assets=["genwizard-for-sap"],
        notes="demo_video URL only exists in asset catalog companion data",
    ),
    TestCase(
        query="What are the featured procurement assets I should bring to a client workshop on spend management?",
        category="decide", subcategory="consultant_workshop",
        description="Consultant preparing workshop — featured procurement assets",
        expected_solutions=["indirect-spend-management"],
        notes="Featured assets: Procurement Mastery, Procurement Digital Diagnostic, EVT Benchmarking Tool",
    ),
    TestCase(
        query="I'm putting together a competitive positioning slide for insurance claims — what sets us apart from Deloitte and EY?",
        category="decide", subcategory="consultant_competitive",
        description="Consultant building competitive positioning — insurance claims",
        expected_solutions=["ai-led-insurance-transformation-for-claims"],
        expected_content_types=["usp"],
    ),
]

# ── EXECUTE (8 cases) ────────────────────────────────────────────────────

EXECUTE_CASES = [
    TestCase(
        query="What assets should we use at each delivery phase for the Energy SAP solution?",
        category="execute", subcategory="delivery_mapping",
        description="Delivery asset mapping by phase",
        expected_solutions=["energy-enterprise-transformation-on-sap-technologies"],
        expected_content_types=["assets-in-context"],
    ),
    TestCase(
        query="Tell me about GenWizard for SAP",
        category="execute", subcategory="asset_deep_dive",
        description="Specific asset deep dive — known asset",
        expected_assets=["genwizard-for-sap"],
    ),
    TestCase(
        query="Tell me about Transformation GPS and where it's used",
        category="execute", subcategory="asset_cross_solution",
        description="Asset deep dive + cross-solution usage (107 solutions)",
        expected_assets=["transformation-gps"],
    ),
    TestCase(
        query="What business processes does the Indirect Spend Management solution cover?",
        category="execute", subcategory="bpm",
        description="BPM and process guidance",
        expected_solutions=["indirect-spend-management"],
    ),
    TestCase(
        query="Which assets in the Energy SAP solution are deployment-ready?",
        category="execute", subcategory="deployment_ready",
        description="Deployment-ready asset filtering",
        expected_solutions=["energy-enterprise-transformation-on-sap-technologies"],
        expected_content_types=["assets-in-context"],
    ),
    TestCase(
        query="What is the Intelligent Org Accelerator and what does it do?",
        category="execute", subcategory="asset_deep_dive",
        description="Asset deep dive — widely shared asset (72 solutions)",
        expected_assets=["intelligent-org-accelerator"],
    ),
    TestCase(
        query="What are the benefits of using AI Refinery?",
        category="execute", subcategory="asset_benefits",
        description="Asset benefits query — known GenAI asset",
        expected_assets=["ai-refinery"],
    ),
    TestCase(
        query="What myDiagnostic assessment tools do we have?",
        category="execute", subcategory="platform_assets",
        description="Platform-specific asset query",
    ),
    # ── Consultant-oriented execute cases ──
    TestCase(
        query="I'm building a workshop agenda for an insurer exploring underwriting automation — what diagnostic tools and accelerators can we bring?",
        category="execute", subcategory="consultant_workshop_assets",
        description="Consultant assembling workshop toolkit — underwriting",
        expected_solutions=["ai-led-insurance-transformation-for-underwriting"],
        expected_content_types=["assets-in-context"],
    ),
    TestCase(
        query="The client wants to consolidate their legacy policy systems onto a modern platform — what solutions and migration assets do we have?",
        category="execute", subcategory="consultant_migration",
        description="Consultant addressing client migration need — policy platforms",
        notes="Should surface ALIP and insurance technology assets",
    ),
    TestCase(
        query="How many GenAI-powered assets does the Energy SAP solution have and what platforms are they on?",
        category="execute", subcategory="companion_asset_count",
        description="Companion data: asset count and platform breakdown",
        expected_solutions=["energy-enterprise-transformation-on-sap-technologies"],
        notes="Companion JSON has asset_summary: total=24, genai_count=11",
    ),
    TestCase(
        query="What's the Reinvention Console link for the Indirect Spend Management solution?",
        category="execute", subcategory="companion_console_link",
        description="Companion data: console deep link for specific solution",
        expected_solutions=["indirect-spend-management"],
        notes="URL only exists in companion JSON deep_link field",
    ),
    TestCase(
        query="Where can I find the product roadmap for Transformation GPS?",
        category="execute", subcategory="companion_asset_roadmap",
        description="Companion data: specific asset document link",
        expected_assets=["transformation-gps"],
        notes="product_roadmap URL only exists in asset catalog",
    ),
    TestCase(
        query="Who are the key contacts or experts I should reach out to for the Energy SAP solution?",
        category="execute", subcategory="companion_experts",
        description="Companion data: expert contacts for a solution",
        expected_solutions=["energy-enterprise-transformation-on-sap-technologies"],
        notes="Expert names exist in companion JSON experts field",
    ),
    TestCase(
        query="What's the demo for GenWizard for SAP?",
        category="execute", subcategory="demo_link",
        description="Demo URL present in asset companion data",
        expected_assets=["genwizard-for-sap"],
    ),
]

# ── CROSS-ENTITY (6 cases) ───────────────────────────────────────────────

CROSS_ENTITY_CASES = [
    TestCase(
        query="Which solutions share assets with the Energy SAP solution?",
        category="cross_entity", subcategory="shared_assets",
        description="Cross-solution asset overlap",
        expected_solutions=["energy-enterprise-transformation-on-sap-technologies"],
    ),
    TestCase(
        query="Compare our banking and insurance solution portfolios",
        category="cross_entity", subcategory="industry_comparison",
        description="Multi-industry portfolio comparison",
    ),
    TestCase(
        query="What solutions use the Transformation GPS asset?",
        category="cross_entity", subcategory="asset_reuse",
        description="Cross-solution asset reuse — most shared asset (107 solutions)",
        expected_assets=["transformation-gps"],
    ),
    TestCase(
        query="What are the featured assets across our SAP solutions?",
        category="cross_entity", subcategory="featured_across",
        description="Featured assets across a solution family",
    ),
    TestCase(
        query="Which solutions address sustainability?",
        category="cross_entity", subcategory="dimension_query",
        description="Cross-cutting dimension — sustainability (83 solutions have content)",
        expected_content_types=["sustainability"],
    ),
    TestCase(
        query="What GenAI assets are available on the myWizard platform?",
        category="cross_entity", subcategory="platform_genai",
        description="Platform + GenAI intersection query",
    ),
    # ── Consultant-oriented cross-entity cases ──
    TestCase(
        query="I need to put together a one-pager comparing our claims solution vs our underwriting solution for an insurer considering both",
        category="cross_entity", subcategory="consultant_comparison",
        description="Consultant comparing two solutions for client — insurance",
        expected_solutions=["ai-led-insurance-transformation-for-claims",
                           "ai-led-insurance-transformation-for-underwriting"],
    ),
    TestCase(
        query="How many solutions use GenWizard for SAP and which industries are they in?",
        category="cross_entity", subcategory="companion_asset_reach",
        description="Companion data: asset cross-solution reach and industries",
        expected_assets=["genwizard-for-sap"],
        notes="Asset catalog has solutions list (13 solutions) and industries",
    ),
    TestCase(
        query="What client stories does Transformation GPS have?",
        category="cross_entity", subcategory="client_stories",
        description="Client story URLs returned from asset companion data",
        expected_assets=["transformation-gps"],
    ),
    TestCase(
        query="Show me demos for the Indirect Spend Management solution's assets",
        category="cross_entity", subcategory="solution_demo_links",
        description="Catalog-level demo_video links in solution companion asset entries",
        expected_solutions=["indirect-spend-management"],
    ),
]

# ── NEGATIVE (12 cases) — Should NOT match or should return low confidence ─

NEGATIVE_CASES = [
    TestCase(
        query="What is Deloitte's approach to digital transformation?",
        category="negative", subcategory="competitor",
        description="Competitor query — should not match",
        should_match=False,
    ),
    TestCase(
        query="How do I configure a Kubernetes cluster?",
        category="negative", subcategory="off_topic",
        description="Completely off-topic technical query",
        should_match=False,
    ),
    TestCase(
        query="What is the weather in London today?",
        category="negative", subcategory="off_topic",
        description="Completely unrelated query",
        should_match=False,
    ),
    TestCase(
        query="Tell me about the Quantum Computing Reinvention solution",
        category="negative", subcategory="nonexistent_solution",
        description="Non-existent solution name — should not hallucinate",
        should_match=False,
    ),
    TestCase(
        query="What solutions do we have for space exploration?",
        category="negative", subcategory="nonexistent_industry",
        description="Industry we don't serve",
        should_match=False,
    ),
    TestCase(
        query="Who is the CEO of Accenture?",
        category="negative", subcategory="corporate_knowledge",
        description="Corporate knowledge not in ARC data",
        should_match=False,
    ),
    TestCase(
        query="What PwC solutions compete with our supply chain offerings?",
        category="negative", subcategory="competitor",
        description="Competitor comparison — no competitor data exists",
        should_match=False,
    ),
    TestCase(
        query="Show me the source code for the GenWizard platform",
        category="negative", subcategory="out_of_scope_request",
        description="Request for content type not in ARC",
        should_match=False,
    ),
    TestCase(
        query="What happened in the Q3 2025 earnings call?",
        category="negative", subcategory="temporal",
        description="Time-specific corporate event — not in ARC",
        should_match=False,
    ),
    TestCase(
        query="Explain how neural networks work",
        category="negative", subcategory="general_knowledge",
        description="General AI/ML knowledge — not ARC-specific",
        should_match=False,
    ),
    TestCase(
        query="What is our internal employee satisfaction score?",
        category="negative", subcategory="internal_data",
        description="Internal HR data — not in ARC",
        should_match=False,
    ),
    # ── Consultant-oriented negative cases ──
    TestCase(
        query="What's our billing rate for a senior manager on an insurance engagement?",
        category="negative", subcategory="internal_commercial",
        description="Internal commercial data — not in ARC",
        should_match=False,
    ),
    TestCase(
        query="Can you pull up the SOW we signed with Allianz last quarter?",
        category="negative", subcategory="client_confidential",
        description="Client-specific confidential data — not in ARC",
        should_match=False,
    ),
]

# ── EDGE CASES (8 cases) ────────────────────────────────────────────────

EDGE_CASES = [
    TestCase(
        query="SAP",
        category="edge", subcategory="very_short",
        description="Single word query — very short",
        notes="Tests query optimization for minimal input",
    ),
    TestCase(
        query="We have a major client in the automotive industry who is looking at a complete enterprise transformation involving SAP S/4HANA migration, operational efficiency improvements through AI and automation, and they specifically want to understand our sustainability credentials and what client references we can share from similar engagements",
        category="edge", subcategory="very_long",
        description="Very long, multi-faceted query",
        notes="Should decompose into sub-queries",
    ),
    TestCase(
        query="genwzard for sap",
        category="edge", subcategory="typo",
        description="Typo in asset name — GenWizard misspelled",
        expected_assets=["genwizard-for-sap"],
        notes="Tests semantic matching resilience to typos",
    ),
    TestCase(
        query="myConcerto upstream energy",
        category="edge", subcategory="keyword_style",
        description="Keyword-style query (no natural language)",
    ),
    TestCase(
        query="I just joined the Energy SAP engagement and need to get up to speed quickly — what should I know?",
        category="edge", subcategory="conversational",
        description="Highly conversational, context-heavy query",
        expected_solutions=["energy-enterprise-transformation-on-sap-technologies"],
    ),
    TestCase(
        query="同じSAPソリューションはありますか",
        category="edge", subcategory="non_english",
        description="Non-English query (Japanese: 'Do you have the same SAP solution?')",
        notes="Content is English; tests cross-language semantic matching",
    ),
    TestCase(
        query="solutions",
        category="edge", subcategory="very_short",
        description="Single generic word — should return something but low specificity",
    ),
    TestCase(
        query="What's the ROI? What assets? Who are the experts? How do we deliver? What's the timeline?",
        category="edge", subcategory="multi_question",
        description="Multiple questions in one prompt",
        notes="Tests how query optimization handles multi-intent",
    ),
    TestCase(
        query="What is the pricing for the Transformation GPS asset?",
        category="edge", subcategory="unavailable_data",
        description="Valid entity but requested data type (pricing) not available — synthesis should acknowledge the gap",
        expected_assets=["transformation-gps"],
        notes="Retrieval correctly finds the asset; synthesis should say pricing isn't available rather than hallucinating",
    ),
]


# ── MULTI-TURN SCENARIOS ─────────────────────────────────────────────────

@dataclass
class MultiTurnScenario:
    name: str
    description: str
    turns: list[TestCase]  # Ordered sequence of turns


MULTI_TURN_SCENARIOS = [
    MultiTurnScenario(
        name="solution_deep_dive",
        description="Discovery → specific solution → assets → differentiation",
        turns=[
            TestCase(
                query="What solutions do we have for energy companies?",
                category="multi_turn", subcategory="turn_1",
                description="Turn 1: Open discovery — self-contained",
                expected_solutions=["energy-enterprise-transformation-on-sap-technologies"],
            ),
            TestCase(
                query="Tell me more about the SAP one",
                category="multi_turn", subcategory="turn_2_pronoun",
                description="Turn 2: Pronoun reference to previous result",
                expected_solutions=["energy-enterprise-transformation-on-sap-technologies"],
                notes="'the SAP one' requires context from Turn 1",
            ),
            TestCase(
                query="What assets does it have for delivery?",
                category="multi_turn", subcategory="turn_3_pronoun",
                description="Turn 3: 'it' refers to the Energy SAP solution",
                expected_solutions=["energy-enterprise-transformation-on-sap-technologies"],
                expected_content_types=["assets-in-context"],
            ),
            TestCase(
                query="What makes us unique here compared to competitors?",
                category="multi_turn", subcategory="turn_4_implicit",
                description="Turn 4: Implicit context — 'here' means Energy SAP",
                expected_solutions=["energy-enterprise-transformation-on-sap-technologies"],
                expected_content_types=["usp"],
            ),
        ],
    ),
    MultiTurnScenario(
        name="pivot_to_new_topic",
        description="Explore one solution, then pivot to a different one",
        turns=[
            TestCase(
                query="Tell me about the HR Transformation solution",
                category="multi_turn", subcategory="turn_1",
                description="Turn 1: Specific solution — self-contained",
                expected_solutions=["hr-transformation"],
            ),
            TestCase(
                query="What proof points do we have?",
                category="multi_turn", subcategory="turn_2_implicit",
                description="Turn 2: 'we have' implicitly for HR Transformation",
                expected_solutions=["hr-transformation"],
                expected_content_types=["evidence"],
            ),
            TestCase(
                query="Now what about for the insurance claims solution instead?",
                category="multi_turn", subcategory="turn_3_pivot",
                description="Turn 3: Pivot — same question type, different solution",
                expected_solutions=["ai-led-insurance-transformation-for-claims"],
                expected_content_types=["evidence"],
                notes="Should carry forward 'proof points' intent but switch solution",
            ),
        ],
    ),
    MultiTurnScenario(
        name="asset_exploration",
        description="Find an asset, then explore its cross-solution usage",
        turns=[
            TestCase(
                query="Tell me about GenWizard for SAP",
                category="multi_turn", subcategory="turn_1",
                description="Turn 1: Specific asset query — self-contained",
                expected_assets=["genwizard-for-sap"],
            ),
            TestCase(
                query="Which solutions use this?",
                category="multi_turn", subcategory="turn_2_pronoun",
                description="Turn 2: 'this' refers to GenWizard",
                expected_assets=["genwizard-for-sap"],
                notes="Should find solutions using GenWizard",
            ),
            TestCase(
                query="What about Transformation GPS — where is that used?",
                category="multi_turn", subcategory="turn_3_new_asset",
                description="Turn 3: New asset, same question type",
                expected_assets=["transformation-gps"],
            ),
        ],
    ),
    MultiTurnScenario(
        name="proposal_building",
        description="Progressive proposal assembly for a specific solution",
        turns=[
            TestCase(
                query="I need to build a proposal for the Indirect Spend Management solution",
                category="multi_turn", subcategory="turn_1",
                description="Turn 1: Proposal intent — self-contained",
                expected_solutions=["indirect-spend-management"],
            ),
            TestCase(
                query="What are the key differentiators?",
                category="multi_turn", subcategory="turn_2_implicit",
                description="Turn 2: Differentiators for the active solution",
                expected_solutions=["indirect-spend-management"],
                expected_content_types=["usp"],
            ),
            TestCase(
                query="Do we have any client stories?",
                category="multi_turn", subcategory="turn_3_implicit",
                description="Turn 3: Evidence for the active solution",
                expected_solutions=["indirect-spend-management"],
                expected_content_types=["evidence"],
            ),
            TestCase(
                query="What assets should I include?",
                category="multi_turn", subcategory="turn_4_implicit",
                description="Turn 4: Assets for the active solution",
                expected_solutions=["indirect-spend-management"],
                expected_content_types=["assets-in-context"],
            ),
        ],
    ),
    MultiTurnScenario(
        name="topic_leaves_arc",
        description="Start with ARC-relevant query, then ask something off-topic",
        turns=[
            TestCase(
                query="What solutions do we have for banking?",
                category="multi_turn", subcategory="turn_1",
                description="Turn 1: ARC-relevant discovery",
            ),
            TestCase(
                query="How does blockchain technology actually work?",
                category="multi_turn", subcategory="turn_2_off_topic",
                description="Turn 2: Off-topic general knowledge question",
                should_match=False,
                notes="Should be detected as not ARC-relevant despite banking context",
            ),
        ],
    ),
    MultiTurnScenario(
        name="consultant_client_prep",
        description="Consultant preparing for a client meeting, progressively gathering materials",
        turns=[
            TestCase(
                query="I'm preparing for a pitch to an insurance company about claims transformation — what do we have?",
                category="multi_turn", subcategory="turn_1",
                description="Turn 1: Consultant discovery — insurance claims",
                expected_solutions=["ai-led-insurance-transformation-for-claims"],
            ),
            TestCase(
                query="What makes us different from competitors in this space?",
                category="multi_turn", subcategory="turn_2_implicit",
                description="Turn 2: Competitive differentiation — implicit insurance claims context",
                expected_solutions=["ai-led-insurance-transformation-for-claims"],
                expected_content_types=["usp"],
            ),
            TestCase(
                query="Do we have any demo-able tools I can show them?",
                category="multi_turn", subcategory="turn_3_implicit",
                description="Turn 3: Demo assets — implicit insurance claims context",
                expected_solutions=["ai-led-insurance-transformation-for-claims"],
                expected_content_types=["assets-in-context"],
                notes="Should surface featured assets with demo links from companion data",
            ),
            TestCase(
                query="Can you get me the console link so I can walk them through it?",
                category="multi_turn", subcategory="turn_4_companion",
                description="Turn 4: Console deep link — implicit insurance claims context",
                expected_solutions=["ai-led-insurance-transformation-for-claims"],
                notes="Deep link from companion JSON",
            ),
        ],
    ),
]


ALL_CASES = DISCOVER_CASES + UNDERSTAND_CASES + DECIDE_CASES + EXECUTE_CASES + CROSS_ENTITY_CASES + NEGATIVE_CASES + EDGE_CASES


# ---------------------------------------------------------------------------
# Result Data Structures
# ---------------------------------------------------------------------------

@dataclass
class RetrievalMetrics:
    total_chunks: int = 0
    top_similarity: float = 0.0
    avg_similarity: float = 0.0
    min_similarity: float = 0.0
    unique_solutions: int = 0
    unique_assets: int = 0
    content_types_hit: list[str] = field(default_factory=list)
    latency_ms: float = 0.0


@dataclass
class TestResult:
    test_case: TestCase
    # Retrieval
    retrieval_metrics: RetrievalMetrics = field(default_factory=RetrievalMetrics)
    found_solutions: list[str] = field(default_factory=list)
    found_assets: list[str] = field(default_factory=list)
    top_entity_slug: str | None = None
    top_entity_type: str | None = None
    top_entity_confidence: float = 0.0
    # Accuracy
    solution_hit: bool = False  # Expected solution found in results?
    asset_hit: bool = False
    content_type_hit: bool = False
    correctly_rejected: bool = False  # For negative cases: no high-confidence match
    # Companion data
    companion_loaded: bool = False
    companion_has_deep_link: bool = False
    companion_has_assets: bool = False
    companion_has_kx_docs: bool = False
    # Query optimization
    original_query_top_sim: float = 0.0
    optimized_query_top_sim: float = 0.0
    optimization_delta: float = 0.0
    sub_queries: list[str] = field(default_factory=list)
    # Synthesis
    synthesis_response: str = ""
    synthesis_mentions_source: bool = False
    synthesis_has_urls: bool = False
    synthesis_latency_ms: float = 0.0
    # Companion completeness
    companion_has_demo_links: bool = False
    companion_has_client_stories: bool = False
    companion_has_contacts: bool = False
    # Selection tracking
    selected_entities: list[str] = field(default_factory=list)
    selected_sections: list[str] = field(default_factory=list)
    selection_used_fallback: bool = False
    budget_check_triggered: bool = False
    # Errors
    error: str = ""


# ---------------------------------------------------------------------------
# Evaluation Logic
# ---------------------------------------------------------------------------

CONFIDENCE_THRESHOLD = 30.0  # Below this, consider "no match"

SYNTHESIS_SYSTEM_PROMPT = """You are an AI assistant for Accenture employees, helping them discover and understand Accenture's solutions, assets, and capabilities.

You have been provided with enterprise knowledge retrieved from Accenture's solution database. Use this information to answer the user's question.

Rules:
- Base your response ONLY on the provided enterprise knowledge. Do not make up solutions, assets, or capabilities.
- When you reference a solution, include its deep link URL if available.
- When you reference an asset with a demo or Stage 0 link, include the URL.
- If the provided information doesn't fully answer the question, say what you found and suggest how the user could refine their query.
- If the information is not relevant to the query, say so clearly.
- Present information in a clear, professional format suitable for an Accenture employee.
- Do not expose raw data structures — synthesize into natural language."""


def _build_synthesis_context(result) -> str:
    """Build context for synthesis LLM from retrieval results."""
    parts = ["## Retrieved Content\n"]
    for chunk in result.chunks[:10]:
        source = chunk.get("source_id", "unknown")
        text = chunk.get("chunk_text", "")
        parts.append(f"[Source: {source}]\n{text}\n")

    for entity in result.entities[:3]:
        if not entity.companion_data:
            continue
        parts.append(f"\n## Structured Data: {entity.slug}\n")
        cd = entity.companion_data
        if entity.entity_type == "solution":
            parts.append(f"Solution: {cd.get('name')}")
            parts.append(f"Console Link: {cd.get('deep_link', 'N/A')}")
            kx = cd.get("kx_documents", [])
            if kx:
                parts.append("KX Documents:")
                for doc in kx[:5]:
                    parts.append(f"  - {doc['title']}: {doc['url']}")
            assets = cd.get("assets", [])
            if assets:
                parts.append(f"Assets ({cd.get('asset_summary', {}).get('total', 0)} total):")
                for a in assets[:10]:
                    links_str = ", ".join(f"{k}: {v}" for k, v in a.get("links", {}).items())
                    featured = " [FEATURED]" if a.get("is_featured") else ""
                    parts.append(f"  - {a['name']}{featured} ({a.get('category', '')})")
                    if links_str:
                        parts.append(f"    Links: {links_str}")
        elif entity.entity_type == "asset":
            parts.append(f"Asset: {cd.get('name')}")
            parts.append(f"Platform: {cd.get('platform', 'N/A')}")
            links = cd.get("links", {})
            if links:
                for k, v in links.items():
                    if v:
                        parts.append(f"  {k}: {v}")

    return "\n".join(parts)


def evaluate_single(
    tc: TestCase,
    token,
    run_synthesis: bool = True,
    run_optimization_comparison: bool = True,
) -> TestResult:
    """Evaluate a single test case."""
    result = TestResult(test_case=tc)

    try:
        # --- Main retrieval (with optimization) ---
        start = time.time()
        selection = retrieve(
            tc.query,
            token=token,
            use_llm_optimizer=True,
            use_llm_selection=True,
        )
        result.retrieval_metrics.latency_ms = (time.time() - start) * 1000

        chunks = selection.chunks
        entities = selection.entities
        result.sub_queries = selection.metadata.get("sub_queries", [])

        # Retrieval metrics
        if chunks:
            sims = [c.get("similarity_percentage", 0) for c in chunks]
            result.retrieval_metrics.total_chunks = len(chunks)
            result.retrieval_metrics.top_similarity = max(sims)
            result.retrieval_metrics.avg_similarity = sum(sims) / len(sims)
            result.retrieval_metrics.min_similarity = min(sims)
            result.optimized_query_top_sim = max(sims)

        # Entity metrics
        sol_slugs = [e.slug for e in entities if e.entity_type == "solution"]
        asset_slugs = [e.slug for e in entities if e.entity_type == "asset"]
        result.found_solutions = sol_slugs
        result.found_assets = asset_slugs
        result.retrieval_metrics.unique_solutions = len(sol_slugs)
        result.retrieval_metrics.unique_assets = len(asset_slugs)
        result.retrieval_metrics.content_types_hit = selection.metadata.get("content_types_hit", [])

        if entities:
            result.top_entity_slug = entities[0].slug
            result.top_entity_type = entities[0].entity_type
            result.top_entity_confidence = entities[0].confidence

        # Accuracy checks
        if tc.expected_solutions:
            result.solution_hit = any(s in sol_slugs for s in tc.expected_solutions)
        elif tc.should_match and not tc.expected_assets:
            result.solution_hit = len(sol_slugs) > 0  # Any match for open-ended

        if tc.expected_assets:
            result.asset_hit = any(a in asset_slugs for a in tc.expected_assets)

        if tc.expected_content_types:
            hit_types = result.retrieval_metrics.content_types_hit
            result.content_type_hit = any(ct in hit_types for ct in tc.expected_content_types)

        if not tc.should_match:
            top_sim = result.retrieval_metrics.top_similarity
            result.correctly_rejected = top_sim < CONFIDENCE_THRESHOLD

        # Companion data checks
        for entity in entities[:2]:
            if entity.companion_data:
                result.companion_loaded = True
                cd = entity.companion_data
                if cd.get("deep_link"):
                    result.companion_has_deep_link = True
                if cd.get("assets"):
                    result.companion_has_assets = True
                if cd.get("kx_documents"):
                    result.companion_has_kx_docs = True
                break

        # Companion completeness checks (new)
        for entity in entities[:2]:
            if entity.companion_data:
                cd = entity.companion_data
                # Demo links check
                if entity.entity_type == "solution":
                    for a in cd.get("assets", []):
                        if a.get("catalog_links", {}).get("demo_videos") or any("demo" in k.lower() for k in a.get("links", {})):
                            result.companion_has_demo_links = True
                            break
                elif entity.entity_type == "asset":
                    if cd.get("catalog_links", {}).get("demo_videos"):
                        result.companion_has_demo_links = True
                # Client stories check
                if entity.entity_type == "solution":
                    for a in cd.get("assets", []):
                        if a.get("client_stories"):
                            result.companion_has_client_stories = True
                            break
                elif entity.entity_type == "asset":
                    if cd.get("client_stories"):
                        result.companion_has_client_stories = True
                # Contacts check
                if entity.entity_type == "solution":
                    if cd.get("experts"):
                        result.companion_has_contacts = True
                elif entity.entity_type == "asset":
                    contacts = cd.get("contacts", {})
                    if contacts.get("owner") or contacts.get("poc"):
                        result.companion_has_contacts = True
                break  # Only check first entity with companion data

        # Selection tracking
        result.selected_entities = [e.slug for e in entities]
        result.selected_sections = selection.metadata.get("selected_sections") or []
        result.selection_used_fallback = selection.metadata.get("selection_method") == "fallback"
        result.budget_check_triggered = selection.metadata.get("budget_chars", 0) > COMPANION_BUDGET_CHARS

        # --- Optimization comparison (optional) ---
        if run_optimization_comparison and chunks:
            try:
                raw_chunks = retrieve_chunks(tc.query, token=token, top_k=30)
                if raw_chunks:
                    result.original_query_top_sim = max(c.get("similarity_percentage", 0) for c in raw_chunks)
                    result.optimization_delta = result.optimized_query_top_sim - result.original_query_top_sim
            except Exception as e:
                log.warning("Optimization comparison failed for '%s': %s", tc.query[:50], e)

        # --- Synthesis (optional) ---
        if run_synthesis and chunks:
            try:
                context = _build_synthesis_context(selection)
                synth_start = time.time()
                response = call_llm(
                    SYNTHESIS_SYSTEM_PROMPT,
                    f"Enterprise Knowledge:\n{context}\n\nUser Question: {tc.query}",
                    temperature=0.3,
                    max_tokens=1500,
                )
                result.synthesis_latency_ms = (time.time() - synth_start) * 1000
                result.synthesis_response = response
                result.synthesis_mentions_source = "reinventionconsole" in response.lower() or "kxdocuments" in response.lower()
                result.synthesis_has_urls = "https://" in response
            except Exception as e:
                log.warning("Synthesis failed for '%s': %s", tc.query[:50], e)

    except Exception as e:
        result.error = str(e)
        log.error("Evaluation failed for '%s': %s", tc.query[:50], e)

    return result


def run_evaluation(
    cases: list[TestCase],
    token,
    run_synthesis: bool = True,
    run_optimization_comparison: bool = True,
) -> list[TestResult]:
    """Run all test cases."""
    results = []
    for i, tc in enumerate(cases):
        log.info("[%d/%d] %s: %s", i + 1, len(cases), tc.category, tc.description)
        result = evaluate_single(
            tc, token,
            run_synthesis=run_synthesis,
            run_optimization_comparison=run_optimization_comparison,
        )
        results.append(result)

        status = "ERROR" if result.error else ("PASS" if (
            (tc.should_match and (result.solution_hit or result.asset_hit or not tc.expected_solutions and not tc.expected_assets))
            or (not tc.should_match and result.correctly_rejected)
        ) else "FAIL")
        log.info("  -> %s | top=%s (%.1f%%) | solutions=%s | assets=%s",
                 status, result.top_entity_slug, result.top_entity_confidence,
                 result.found_solutions[:3], result.found_assets[:3])

        if i < len(cases) - 1:
            time.sleep(QUERY_DELAY_S)

    return results


@dataclass
class MultiTurnResult:
    scenario_name: str
    scenario_description: str
    turn_results: list[dict] = field(default_factory=list)  # {turn, raw_query, enriched_query, result, hit}


def run_multi_turn_evaluation(
    scenarios: list[MultiTurnScenario],
    token,
    run_synthesis: bool = False,
) -> list[MultiTurnResult]:
    """Run multi-turn scenarios with conversation context."""
    from conversation_context import ConversationContext

    all_results = []

    for scenario in scenarios:
        log.info("=== Multi-turn scenario: %s ===", scenario.name)
        ctx = ConversationContext()
        scenario_result = MultiTurnResult(
            scenario_name=scenario.name,
            scenario_description=scenario.description,
        )

        for turn_idx, tc in enumerate(scenario.turns):
            log.info("  Turn %d: %s", turn_idx + 1, tc.description)

            # Enrich query with conversation context
            enriched = ctx.enrich(tc.query, use_llm=True)
            log.info("    Raw: '%s'", tc.query[:60])
            log.info("    Enriched: '%s'", enriched[:80])

            # Run retrieval with enriched query
            tc_enriched = TestCase(
                query=enriched,
                category=tc.category,
                subcategory=tc.subcategory,
                description=tc.description,
                expected_solutions=tc.expected_solutions,
                expected_assets=tc.expected_assets,
                expected_content_types=tc.expected_content_types,
                should_match=tc.should_match,
            )
            result = evaluate_single(tc_enriched, token, run_synthesis=run_synthesis, run_optimization_comparison=False)

            # Record turn
            hit = False
            if tc.should_match:
                hit = result.solution_hit or result.asset_hit or (
                    not tc.expected_solutions and not tc.expected_assets and result.retrieval_metrics.total_chunks > 0
                )
            else:
                hit = result.correctly_rejected

            scenario_result.turn_results.append({
                "turn": turn_idx + 1,
                "raw_query": tc.query,
                "enriched_query": enriched,
                "top_entity": result.top_entity_slug,
                "top_confidence": result.top_entity_confidence,
                "found_solutions": result.found_solutions,
                "found_assets": result.found_assets,
                "hit": hit,
                "description": tc.description,
                "expected_solutions": tc.expected_solutions,
                "expected_assets": tc.expected_assets,
                "notes": tc.notes,
            })

            status = "PASS" if hit else "FAIL"
            log.info("    -> %s | top=%s (%.1f%%)", status, result.top_entity_slug, result.top_entity_confidence)

            # Update conversation context with this turn's results
            # Build a minimal result object for the context manager
            class _MinResult:
                def __init__(self, entities):
                    self.entities = entities
            from selection_service import Entity
            entities = []
            if result.top_entity_slug:
                companion = None
                if result.top_entity_type == "solution":
                    companion = load_companion(result.top_entity_slug, "solution")
                elif result.top_entity_type == "asset":
                    companion = load_companion(result.top_entity_slug, "asset")
                entities.append(Entity(
                    entity_type=result.top_entity_type or "solution",
                    slug=result.top_entity_slug,
                    confidence=result.top_entity_confidence,
                    companion_data=companion,
                ))
            ctx.add_turn(tc.query, _MinResult(entities))

            time.sleep(QUERY_DELAY_S)

        all_results.append(scenario_result)

    return all_results


# ---------------------------------------------------------------------------
# Report Generation
# ---------------------------------------------------------------------------

def generate_report(results: list[TestResult]) -> str:
    """Generate a comprehensive markdown evaluation report."""
    if not results:
        return "# ARC Retrieval Comprehensive Evaluation Report\n\nNo single-turn results (multi-turn only mode).\n"

    lines = [
        "# ARC Retrieval Comprehensive Evaluation Report",
        f"\n**Date:** {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"**Total test cases:** {len(results)}",
        "",
    ]

    # ── Overall Summary ──
    positive = [r for r in results if r.test_case.should_match]
    negative = [r for r in results if not r.test_case.should_match]

    pos_hits = sum(1 for r in positive if r.solution_hit or r.asset_hit or
                   (not r.test_case.expected_solutions and not r.test_case.expected_assets and r.retrieval_metrics.total_chunks > 0))
    neg_rejections = sum(1 for r in negative if r.correctly_rejected)

    lines.append("## 1. Overall Summary\n")
    lines.append(f"| Metric | Value |")
    lines.append(f"|--------|-------|")
    lines.append(f"| Positive cases (should match) | {len(positive)} |")
    lines.append(f"| Positive hit rate | {pos_hits}/{len(positive)} ({100*pos_hits/len(positive):.0f}%) |" if positive else "| Positive hit rate | N/A |")
    lines.append(f"| Negative cases (should not match) | {len(negative)} |")
    lines.append(f"| Negative rejection rate | {neg_rejections}/{len(negative)} ({100*neg_rejections/len(negative):.0f}%) |" if negative else "| Negative rejection rate | N/A |")
    lines.append(f"| Errors | {sum(1 for r in results if r.error)} |")
    lines.append("")

    # ── Retrieval Accuracy by Category ──
    lines.append("## 2. Retrieval Accuracy by Category\n")
    categories = sorted(set(r.test_case.category for r in results))
    for cat in categories:
        cat_results = [r for r in results if r.test_case.category == cat]
        if cat == "negative":
            cat_hits = sum(1 for r in cat_results if r.correctly_rejected)
            label = "rejection"
        else:
            cat_hits = sum(1 for r in cat_results if r.solution_hit or r.asset_hit or
                          (not r.test_case.expected_solutions and not r.test_case.expected_assets and r.retrieval_metrics.total_chunks > 0))
            label = "hit"
        avg_sim = sum(r.retrieval_metrics.top_similarity for r in cat_results) / len(cat_results) if cat_results else 0

        lines.append(f"### {cat.replace('_', ' ').title()} ({cat_hits}/{len(cat_results)} {label} rate, avg top sim: {avg_sim:.1f}%)\n")

        for r in cat_results:
            if r.test_case.should_match:
                hit = r.solution_hit or r.asset_hit or (not r.test_case.expected_solutions and not r.test_case.expected_assets and r.retrieval_metrics.total_chunks > 0)
                status = "PASS" if hit else "FAIL"
            else:
                status = "PASS" if r.correctly_rejected else "FAIL"

            if r.error:
                status = "ERROR"

            lines.append(f"- **[{status}]** {r.test_case.description}")
            lines.append(f"  - Query: _{r.test_case.query}_")
            lines.append(f"  - Top: {r.top_entity_type}:`{r.top_entity_slug}` ({r.top_entity_confidence:.1f}%)")
            if r.test_case.expected_solutions:
                expected_found = [s for s in r.test_case.expected_solutions if s in r.found_solutions]
                lines.append(f"  - Expected solutions: {r.test_case.expected_solutions}")
                lines.append(f"  - Found: {expected_found} of {len(r.test_case.expected_solutions)}")
            if r.test_case.expected_assets:
                expected_found = [a for a in r.test_case.expected_assets if a in r.found_assets]
                lines.append(f"  - Expected assets: {r.test_case.expected_assets}")
                lines.append(f"  - Found: {expected_found}")
            lines.append(f"  - Content types: {r.retrieval_metrics.content_types_hit}")
            if r.error:
                lines.append(f"  - **Error:** {r.error}")
            lines.append("")

    # ── Content Type Relevance ──
    lines.append("## 3. Content Type Relevance\n")
    ct_cases = [r for r in results if r.test_case.expected_content_types]
    ct_hits = sum(1 for r in ct_cases if r.content_type_hit)
    lines.append(f"Cases with expected content types: {len(ct_cases)}")
    lines.append(f"Content type hit rate: {ct_hits}/{len(ct_cases)} ({100*ct_hits/len(ct_cases):.0f}%)\n" if ct_cases else "")

    for r in ct_cases:
        status = "PASS" if r.content_type_hit else "MISS"
        lines.append(f"- [{status}] {r.test_case.description}: expected={r.test_case.expected_content_types} got={r.retrieval_metrics.content_types_hit}")
    lines.append("")

    # ── Confidence Calibration ──
    lines.append("## 4. Confidence Calibration\n")
    pos_sims = [r.retrieval_metrics.top_similarity for r in positive if r.retrieval_metrics.top_similarity > 0]
    neg_sims = [r.retrieval_metrics.top_similarity for r in negative if r.retrieval_metrics.top_similarity > 0]

    if pos_sims:
        lines.append(f"**Positive cases** — top similarity: min={min(pos_sims):.1f}%, avg={sum(pos_sims)/len(pos_sims):.1f}%, max={max(pos_sims):.1f}%")
    if neg_sims:
        lines.append(f"**Negative cases** — top similarity: min={min(neg_sims):.1f}%, avg={sum(neg_sims)/len(neg_sims):.1f}%, max={max(neg_sims):.1f}%")
    if pos_sims and neg_sims:
        gap = (sum(pos_sims)/len(pos_sims)) - (sum(neg_sims)/len(neg_sims))
        lines.append(f"**Separation gap:** {gap:.1f}% (higher is better — indicates positive queries score distinctly higher than negative)")
    lines.append("")

    # ── Query Optimization Impact ──
    lines.append("## 5. Query Optimization Impact\n")
    opt_cases = [r for r in results if r.optimization_delta != 0]
    if opt_cases:
        improvements = [r.optimization_delta for r in opt_cases if r.optimization_delta > 0]
        regressions = [r.optimization_delta for r in opt_cases if r.optimization_delta < 0]
        neutral = [r for r in opt_cases if r.optimization_delta == 0]
        lines.append(f"- Improved: {len(improvements)} cases (avg +{sum(improvements)/len(improvements):.1f}%)" if improvements else "- Improved: 0 cases")
        lines.append(f"- Regressed: {len(regressions)} cases (avg {sum(regressions)/len(regressions):.1f}%)" if regressions else "- Regressed: 0 cases")
        lines.append(f"- Neutral: {len(neutral)} cases")
        lines.append("")
        lines.append("| Query (truncated) | Original | Optimized | Delta | Sub-queries |")
        lines.append("|-------------------|----------|-----------|-------|-------------|")
        for r in sorted(opt_cases, key=lambda x: x.optimization_delta, reverse=True):
            q = r.test_case.query[:50] + "..." if len(r.test_case.query) > 50 else r.test_case.query
            sq = "; ".join(s[:40] for s in r.sub_queries[:3])
            lines.append(f"| {q} | {r.original_query_top_sim:.1f}% | {r.optimized_query_top_sim:.1f}% | {r.optimization_delta:+.1f}% | {sq} |")
    lines.append("")

    # ── Companion Data Integrity ──
    lines.append("## 6. Companion Data Integrity\n")
    pos_with_entities = [r for r in positive if r.top_entity_slug]
    companion_loaded = sum(1 for r in pos_with_entities if r.companion_loaded)
    with_deep_link = sum(1 for r in pos_with_entities if r.companion_has_deep_link)
    with_assets = sum(1 for r in pos_with_entities if r.companion_has_assets)
    with_kx = sum(1 for r in pos_with_entities if r.companion_has_kx_docs)

    lines.append(f"| Metric | Count | Rate |")
    lines.append(f"|--------|-------|------|")
    lines.append(f"| Companion loaded | {companion_loaded}/{len(pos_with_entities)} | {100*companion_loaded/len(pos_with_entities):.0f}% |" if pos_with_entities else "")
    lines.append(f"| Has deep link | {with_deep_link}/{len(pos_with_entities)} | {100*with_deep_link/len(pos_with_entities):.0f}% |" if pos_with_entities else "")
    lines.append(f"| Has assets | {with_assets}/{len(pos_with_entities)} | {100*with_assets/len(pos_with_entities):.0f}% |" if pos_with_entities else "")
    lines.append(f"| Has KX docs | {with_kx}/{len(pos_with_entities)} | {100*with_kx/len(pos_with_entities):.0f}% |" if pos_with_entities else "")
    lines.append("")

    # ── Synthesis Quality ──
    synth_cases = [r for r in results if r.synthesis_response]
    if synth_cases:
        lines.append("## 7. Synthesis Quality\n")
        with_sources = sum(1 for r in synth_cases if r.synthesis_mentions_source)
        with_urls = sum(1 for r in synth_cases if r.synthesis_has_urls)
        avg_latency = sum(r.synthesis_latency_ms for r in synth_cases) / len(synth_cases)

        lines.append(f"| Metric | Value |")
        lines.append(f"|--------|-------|")
        lines.append(f"| Responses generated | {len(synth_cases)} |")
        lines.append(f"| Mentions source (console/KX) | {with_sources}/{len(synth_cases)} ({100*with_sources/len(synth_cases):.0f}%) |")
        lines.append(f"| Contains URLs | {with_urls}/{len(synth_cases)} ({100*with_urls/len(synth_cases):.0f}%) |")
        lines.append(f"| Avg synthesis latency | {avg_latency:.0f}ms |")
        lines.append("")

        # Show synthesis for negative cases (should acknowledge lack of data)
        neg_synth = [r for r in synth_cases if not r.test_case.should_match]
        if neg_synth:
            lines.append("### Negative Case Synthesis (should acknowledge uncertainty)\n")
            for r in neg_synth:
                lines.append(f"**Query:** _{r.test_case.query}_")
                lines.append(f"**Response (first 300 chars):** {r.synthesis_response[:300]}...")
                lines.append("")

    # ── Latency Summary ──
    lines.append("## 8. Latency Summary\n")
    latencies = [r.retrieval_metrics.latency_ms for r in results if r.retrieval_metrics.latency_ms > 0]
    if latencies:
        lines.append(f"| Metric | Value |")
        lines.append(f"|--------|-------|")
        lines.append(f"| Retrieval min | {min(latencies):.0f}ms |")
        lines.append(f"| Retrieval avg | {sum(latencies)/len(latencies):.0f}ms |")
        lines.append(f"| Retrieval max | {max(latencies):.0f}ms |")
        lines.append(f"| Retrieval p95 | {sorted(latencies)[int(len(latencies)*0.95)]:.0f}ms |")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    parser = argparse.ArgumentParser(description="Comprehensive ARC retrieval evaluation")
    parser.add_argument("--token", help="EM access token (overrides .env)")
    parser.add_argument("--category", help="Run only a specific category (discover, understand, decide, execute, cross_entity, negative, edge)")
    parser.add_argument("--skip-synthesis", action="store_true", help="Skip LLM synthesis evaluation")
    parser.add_argument("--skip-optimization-comparison", action="store_true", help="Skip query optimization comparison")
    parser.add_argument("--multi-turn-only", action="store_true", help="Run only multi-turn scenarios")
    parser.add_argument("--skip-multi-turn", action="store_true", help="Skip multi-turn scenarios")
    parser.add_argument("--output", type=Path, default=OUTPUT_DIR / "eval_comprehensive_report.md", help="Output report path")
    args = parser.parse_args()

    # Try to use token_manager for auto-refresh (not version-controlled)
    # Falls back to static token from CLI arg or .env
    token = args.token or EM_ACCESS_TOKEN
    try:
        from token_manager import get_token
        token = get_token  # Pass the callable — retrieval_service resolves it per request
        log.info("Using token_manager for auto-refresh")
    except ImportError:
        log.info("token_manager not available — using static token")

    cases = ALL_CASES
    if args.category:
        cases = [c for c in ALL_CASES if c.category == args.category]
        if not cases:
            print(f"No cases found for category '{args.category}'")
            print(f"Valid categories: {sorted(set(c.category for c in ALL_CASES))}")
            return

    # --- Single-turn evaluation ---
    results = []
    if not args.multi_turn_only:
        print(f"Running {len(cases)} single-turn test cases...")
        results = run_evaluation(
            cases, token,
            run_synthesis=not args.skip_synthesis,
            run_optimization_comparison=not args.skip_optimization_comparison,
        )

    # --- Multi-turn evaluation ---
    mt_results = []
    if not args.skip_multi_turn:
        print(f"\nRunning {len(MULTI_TURN_SCENARIOS)} multi-turn scenarios ({sum(len(s.turns) for s in MULTI_TURN_SCENARIOS)} total turns)...")
        mt_results = run_multi_turn_evaluation(
            MULTI_TURN_SCENARIOS, token,
            run_synthesis=not args.skip_synthesis,
        )

    # --- Generate report ---
    report = generate_report(results)

    # Append multi-turn results to report
    if mt_results:
        mt_lines = ["\n\n## 9. Multi-Turn Conversation Evaluation\n"]
        total_turns = sum(len(s.turn_results) for s in mt_results)
        total_hits = sum(1 for s in mt_results for t in s.turn_results if t["hit"])
        mt_lines.append(f"**Overall: {total_hits}/{total_turns} turns correct ({100*total_hits/total_turns:.0f}%)**\n")

        for scenario in mt_results:
            hits = sum(1 for t in scenario.turn_results if t["hit"])
            mt_lines.append(f"### Scenario: {scenario.scenario_name} ({hits}/{len(scenario.turn_results)})")
            mt_lines.append(f"_{scenario.scenario_description}_\n")

            for t in scenario.turn_results:
                status = "PASS" if t["hit"] else "FAIL"
                mt_lines.append(f"- **[{status}] Turn {t['turn']}:** {t['description']}")
                mt_lines.append(f"  - Raw query: _{t['raw_query']}_")
                if t["raw_query"] != t["enriched_query"]:
                    mt_lines.append(f"  - Enriched: _{t['enriched_query']}_")
                mt_lines.append(f"  - Top: `{t['top_entity']}` ({t['top_confidence']:.1f}%)")
                if t["expected_solutions"]:
                    found = [s for s in t["expected_solutions"] if s in t["found_solutions"]]
                    mt_lines.append(f"  - Expected: {t['expected_solutions']}, Found: {found}")
                if t["expected_assets"]:
                    found = [a for a in t["expected_assets"] if a in t["found_assets"]]
                    mt_lines.append(f"  - Expected: {t['expected_assets']}, Found: {found}")
                if t.get("notes"):
                    mt_lines.append(f"  - Note: {t['notes']}")
                mt_lines.append("")

        report += "\n".join(mt_lines)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report, encoding="utf-8")
    print(f"\nReport saved to {args.output}")

    # Save raw results
    raw_path = args.output.with_suffix(".json")
    raw_data = {"single_turn": [], "multi_turn": []}
    for r in results:
        raw_data["single_turn"].append({
            "query": r.test_case.query,
            "category": r.test_case.category,
            "subcategory": r.test_case.subcategory,
            "description": r.test_case.description,
            "should_match": r.test_case.should_match,
            # Accuracy
            "solution_hit": r.solution_hit,
            "asset_hit": r.asset_hit,
            "content_type_hit": r.content_type_hit,
            "correctly_rejected": r.correctly_rejected,
            # Retrieval
            "top_entity": r.top_entity_slug,
            "top_entity_type": r.top_entity_type,
            "top_confidence": r.top_entity_confidence,
            "found_solutions": r.found_solutions,
            "found_assets": r.found_assets,
            "content_types_hit": r.retrieval_metrics.content_types_hit,
            "total_chunks": r.retrieval_metrics.total_chunks,
            "top_similarity": r.retrieval_metrics.top_similarity,
            "avg_similarity": r.retrieval_metrics.avg_similarity,
            # Query optimization
            "original_query_top_sim": r.original_query_top_sim,
            "optimized_query_top_sim": r.optimized_query_top_sim,
            "optimization_delta": r.optimization_delta,
            "sub_queries": r.sub_queries,
            # Companion data
            "companion_loaded": r.companion_loaded,
            "companion_has_deep_link": r.companion_has_deep_link,
            "companion_has_assets": r.companion_has_assets,
            "companion_has_kx_docs": r.companion_has_kx_docs,
            "companion_has_demo_links": r.companion_has_demo_links,
            "companion_has_client_stories": r.companion_has_client_stories,
            "companion_has_contacts": r.companion_has_contacts,
            # Selection
            "selected_entities": r.selected_entities,
            "selected_sections": r.selected_sections,
            "selection_used_fallback": r.selection_used_fallback,
            "budget_check_triggered": r.budget_check_triggered,
            # Latency
            "retrieval_latency_ms": r.retrieval_metrics.latency_ms,
            "synthesis_latency_ms": r.synthesis_latency_ms,
            # Synthesis
            "synthesis_has_urls": r.synthesis_has_urls,
            "synthesis_mentions_source": r.synthesis_mentions_source,
            "synthesis_response": r.synthesis_response,
            # Errors
            "error": r.error,
        })
    for s in mt_results:
        raw_data["multi_turn"].append({
            "scenario": s.scenario_name,
            "description": s.scenario_description,
            "turns": s.turn_results,
        })
    raw_path.write_text(json.dumps(raw_data, indent=2), encoding="utf-8")
    print(f"Raw results saved to {raw_path}")

    # Print summary
    print(f"\n{'='*60}")
    if results:
        positive = [r for r in results if r.test_case.should_match]
        negative = [r for r in results if not r.test_case.should_match]
        pos_hits = sum(1 for r in positive if r.solution_hit or r.asset_hit or
                       (not r.test_case.expected_solutions and not r.test_case.expected_assets and r.retrieval_metrics.total_chunks > 0))
        neg_rejections = sum(1 for r in negative if r.correctly_rejected)
        print(f"Single-turn positive hit rate: {pos_hits}/{len(positive)} ({100*pos_hits/len(positive):.0f}%)")
        print(f"Single-turn negative rejection rate: {neg_rejections}/{len(negative)} ({100*neg_rejections/len(negative):.0f}%)")

    if mt_results:
        total_turns = sum(len(s.turn_results) for s in mt_results)
        total_hits = sum(1 for s in mt_results for t in s.turn_results if t["hit"])
        print(f"Multi-turn accuracy: {total_hits}/{total_turns} ({100*total_hits/total_turns:.0f}%)")


if __name__ == "__main__":
    main()
