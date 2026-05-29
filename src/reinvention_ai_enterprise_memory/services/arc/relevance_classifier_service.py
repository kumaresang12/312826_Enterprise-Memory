"""
ARC Pipeline — Relevance Classifier

Determines whether a user query is relevant to the ARC knowledge base
before triggering the expensive retrieval pipeline.  The classifier uses
a two-stage approach:

  Stage 1 – Heuristic fast-path (keyword/regex, no LLM).
  Stage 2 – LLM classification via LiteLLM proxy (only when heuristic is
             inconclusive).

The routing decision:
  RELEVANT   → proceed with ARC retrieval pipeline
  NOT_RELEVANT → skip ARC; caller should fall back to plain LLM answer
"""

from __future__ import annotations

import logging
import re
from typing import Literal

from src.reinvention_ai_enterprise_memory.core.processors import LiteLLMEmbeddingService

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# System prompt fed to the LLM when the heuristic is inconclusive
# ---------------------------------------------------------------------------

RELEVANCE_SYSTEM_PROMPT = """You are a classifier that determines whether a user query could be answered by Accenture's enterprise solution knowledge base (ARC).
 
ARC contains information about:
- 147 Accenture solutions (e.g., Energy Enterprise Transformation on SAP Technologies, Advanced AI, HR Transformation, Indirect Spend Management)
- ~1,560 delivery assets and tools (e.g., GenWizard for SAP, Transformation GPS, AI Refinery, myConcerto platform assets)
- Supporting content per solution: client stories, competitive positioning, ecosystem partnerships, sustainability positioning, value metrics, implementation approaches, KX (Knowledge Exchange) documents, expert contacts
- Organized by industries: Banking, Energy, Insurance, Retail, Health, Life Sciences, Automotive, Aerospace & Defense, Chemicals, Utilities, and more
- Organized by platforms: myConcerto, SynOps, myWizard, myDiagnostic, mySecurity, AI Navigator
 
ARC does NOT contain:
- General knowledge (how technologies work, definitions, history)
- Competitor information (Deloitte, PwC, IBM strategies)
- Corporate information (CEO names, earnings, stock price, office locations)
- Internal HR data (employee satisfaction, headcount, salary bands)
- Real-time data (weather, news, current events)
- Technical documentation (how to configure systems, code examples, API docs)
 
Classify the query as RELEVANT or NOT_RELEVANT.
 
A query is RELEVANT if it asks about:
- Accenture solutions, offerings, or capabilities
- Delivery tools, assets, or platforms
- Industry-specific solutions or approaches
- Advisory/business guidance about those solutions (e.g., benefits, differentiators, approach, pricing, implementation, roadmap, outcomes)
- Client stories, proof points, or engagement references
- Competitive differentiation or unique selling points (including comparisons against competitors when asking about Accenture positioning)
- Sustainability, ecosystem, or partnership positioning
- Proposal preparation, solution discovery, or delivery planning
- Value metrics or measurable outcomes of solutions
- KX (Knowledge Exchange) documents or thought leadership materials
- Expert contacts or solution owners
 
A query is NOT_RELEVANT if it asks about:
- Topics clearly outside Accenture's solution portfolio
- General knowledge questions
- Competitor-specific information
- Corporate/HR/financial data
- Technical how-to questions unrelated to Accenture solutions

Decision policy:
1) Prefer RELEVANT when the user asks about Accenture offerings, assets, delivery approach, proof points, pricing, roadmap, platform capabilities, or comparative positioning of our solutions.
2) Prefer RELEVANT for broad consulting/advisory phrasing if the intent is still about enterprise offerings and value realization.
3) Prefer NOT_RELEVANT only when the request is clearly outside ARC scope (general knowledge, corporate facts, internal commercial data, source code requests, competitor-only asks without our context).
4) If a query contains both a business leader role (for example "CEO") and a solution/value question, treat it as RELEVANT.

Examples:
- RELEVANT: "What are the benefits of cloud computing for financial service providers?"
- RELEVANT: "I'm putting together a competitive positioning slide for insurance claims - what sets us apart from Deloitte and EY?"
- RELEVANT: "What is the pricing for the Transformation GPS asset?"
- RELEVANT: "My client's CEO keeps asking about reducing expense ratios - what proof points do we have around cost savings in insurance operations?"
- RELEVANT: "Best practices for improving candidate experience during interviews?"
- RELEVANT: "Tell me about the Advanced AI solution"
- RELEVANT: "How many GenAI-powered assets does the Energy SAP solution have and what platforms are they on?"
- RELEVANT: "Who are the key contacts or experts I should reach out to for the Energy SAP solution?"
- RELEVANT: "What are the key benefits of using BCW for an insurance company?"
- NOT_RELEVANT: "Who is the CEO of Accenture?"
- NOT_RELEVANT: "Can you pull up the SOW we signed with Allianz last quarter?"
- NOT_RELEVANT: "What PwC solutions compete with our supply chain offerings?"
- NOT_RELEVANT: "Show me the source code for the GenWizard platform"
- NOT_RELEVANT: "What happened in the Q3 2025 earnings call?"
 
Output ONLY one word: RELEVANT or NOT_RELEVANT"""

# ---------------------------------------------------------------------------
# Keyword / regex sets used by the heuristic fast-path
# ---------------------------------------------------------------------------

_ARC_KEYWORDS = {
    "accenture",
    "arc",
    "solution",
    "solutions",
    "offering",
    "offerings",
    "asset",
    "assets",
    "genwizard",
    "transformation gps",
    "ai refinery",
    "myconcerto",
    "synops",
    "mywizard",
    "mydiagnostic",
    "mysecurity",
    "ai academy",
    "reinvention console",
    "kx",
    "sap s/4hana",
    "s/4hana",
    "indirect spend management",
    "hr transformation",
    "insurance",
    "underwriting",
    "claims",
}

_STRONG_ARC_KEYWORDS = {
    "genwizard",
    "transformation gps",
    "ai refinery",
    "myconcerto",
    "synops",
    "mywizard",
    "mydiagnostic",
    "mysecurity",
    "ai academy",
    "reinvention console",
    "sap",
    "s/4hana",
    "indirect spend management",
    "hr transformation",
    "underwriting",
    "claims",
    "insurance",
    "banking",
    "energy",
    "utilities",
}

_ARC_INTENT_HINTS = {
    "what do we have",
    "what can we offer",
    "what do we offer",
    "proof points",
    "client stories",
    "differentiates",
    "differentiator",
    "proposal",
    "roadmap",
    "demo",
    "pricing",
    "features",
    "benefits",
    "who are the experts",
}

_NON_ARC_PATTERNS = [
    re.compile(r"\bweather\b", re.IGNORECASE),
    re.compile(r"\bcapital of\b", re.IGNORECASE),
    re.compile(r"\bbox office\b", re.IGNORECASE),
    re.compile(r"\bceo of accenture\b", re.IGNORECASE),
    re.compile(r"\b(earnings|stock price|market cap)\b", re.IGNORECASE),
    re.compile(r"\b(headcount|salary band|employee satisfaction)\b", re.IGNORECASE),
    re.compile(r"\bq\d\s*\d{4}\b", re.IGNORECASE),
    re.compile(r"\bwrite a python function\b", re.IGNORECASE),
    re.compile(r"\bsource code\b", re.IGNORECASE),
    re.compile(r"\bbilling rate\b", re.IGNORECASE),
    re.compile(r"\bsow\b", re.IGNORECASE),
    re.compile(r"\bspace exploration\b", re.IGNORECASE),
    re.compile(r"\bhow do (neural networks|transformers) work\b", re.IGNORECASE),
    re.compile(r"\bsummarize the french revolution\b", re.IGNORECASE),
]

_COMPETITOR_TERMS = {"deloitte", "pwc", "ey", "ibm", "mckinsey", "bain", "bcg"}

_COMPETITIVE_POSITIONING_HINTS = {
    "sets us apart",
    "set us apart",
    "different from competitors",
    "competitive positioning",
    "differentiate us",
    "what sets us apart",
}

# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------


class RelevanceClassifierService:
    """Classify a query as RELEVANT or NOT_RELEVANT for ARC retrieval.

    Usage::

        classifier = RelevanceClassifierService()
        label = classifier.classify(
            query="Tell me about the Advanced AI solution",
            llm_service=embedding_service,
            llm_model=llm_model,
        )
        if label == "NOT_RELEVANT":
            # skip ARC pipeline
    """

    def classify(
        self,
        query: str,
        llm_service: LiteLLMEmbeddingService,
        llm_model: str,
    ) -> Literal["RELEVANT", "NOT_RELEVANT"]:
        """Classify *query* as RELEVANT or NOT_RELEVANT for the ARC pipeline.

        Stage 1 – Heuristic fast-path (no LLM call).
        Stage 2 – LLM call via *llm_service* when heuristic is inconclusive.

        Args:
            query: The raw user search query.
            llm_service: Initialised :class:`LiteLLMEmbeddingService` that
                already holds the correct tenant proxy URL and API key.
            llm_model: Model name from the tenant config (e.g. ``gpt-4o``).

        Returns:
            ``"RELEVANT"`` if the query is in scope for ARC, else
            ``"NOT_RELEVANT"``.
        """
        heuristic = self._heuristic_label(query)
        if heuristic is not None:
            logger.info(
                "ARC relevance heuristic result=%s for query: %.80s",
                heuristic,
                query,
            )
            return heuristic

        logger.info(
            "ARC relevance heuristic inconclusive — calling LLM for query: %.80s",
            query,
        )

        prompt = (
            f"{RELEVANCE_SYSTEM_PROMPT}\n\n"
            "Classify this user query. Output exactly one word: "
            "RELEVANT or NOT_RELEVANT.\n\n"
            f"Query: {query}"
        )

        try:
            raw = llm_service.generate_llm_response(
                prompt=prompt,
                model=llm_model,
                temperature=0.0,
                max_tokens=12,
            )
            label = self._normalize_label(raw)
        except Exception:
            logger.exception(
                "ARC relevance LLM call failed — defaulting to RELEVANT to avoid false negatives"
            )
            label = "RELEVANT"

        logger.info("ARC relevance LLM result=%s for query: %.80s", label, query)
        return label

    # ------------------------------------------------------------------
    # Static helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _heuristic_label(query: str) -> Literal["RELEVANT", "NOT_RELEVANT"] | None:
        """Return a label when a heuristic rule fires, otherwise ``None``."""
        text = RelevanceClassifierService._normalize_text(query)
        if not text:
            return None

        has_arc_keyword = any(k in text for k in _ARC_KEYWORDS)
        has_strong_arc_keyword = any(k in text for k in _STRONG_ARC_KEYWORDS)
        has_arc_intent = any(h in text for h in _ARC_INTENT_HINTS)
        has_competitor = any(c in text for c in _COMPETITOR_TERMS)
        has_acc_context = any(w in text for w in ("accenture", "our", "we", "us"))
        has_positioning_hint = any(h in text for h in _COMPETITIVE_POSITIONING_HINTS)
        has_non_arc_pattern = any(p.search(text) for p in _NON_ARC_PATTERNS)
        is_solution_explainer = bool(
            re.search(r"\b(tell me about|what is|explain)\b.*\bsolution\b", text)
        )

        # Hard negatives override ARC keyword hits.
        if has_non_arc_pattern:
            return "NOT_RELEVANT"

        # Comparative-positioning queries with explicit Accenture context stay in ARC.
        if has_competitor and has_acc_context and has_positioning_hint:
            return "RELEVANT"

        # Competitor-only queries (no Accenture framing) are outside ARC scope.
        if has_competitor and not (has_acc_context and has_positioning_hint):
            return "NOT_RELEVANT"

        # Generic "explain the solution" without a known ARC entity → outside scope.
        if is_solution_explainer and not has_strong_arc_keyword:
            return "NOT_RELEVANT"

        if has_arc_keyword or has_arc_intent:
            return "RELEVANT"

        return None

    @staticmethod
    def _normalize_text(query: str) -> str:
        text = (query or "").strip().lower()
        text = text.replace("\u2014", "-").replace("\u2013", "-")
        text = text.replace("\u2018", "'").replace("\u2019", "'")
        text = text.replace("\u201c", '"').replace("\u201d", '"')
        text = re.sub(r"\s+", " ", text)
        return text

    @staticmethod
    def to_routing_target(
        label: Literal["RELEVANT", "NOT_RELEVANT"],
    ) -> Literal["ARC", "LLM"]:
        """Convert a classifier label to a routing target string."""
        return "ARC" if label == "RELEVANT" else "LLM"

    @staticmethod
    def _normalize_label(raw: str) -> Literal["RELEVANT", "NOT_RELEVANT"]:
        text = (raw or "").strip().upper()
        if "NOT_RELEVANT" in text or text.startswith("NOT_RELE"):
            return "NOT_RELEVANT"
        if "RELEVANT" in text or text.startswith("RELE"):
            return "RELEVANT"
        raise ValueError(f"Unexpected classifier output: {raw!r}")
