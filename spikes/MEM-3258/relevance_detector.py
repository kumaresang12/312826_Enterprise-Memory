"""Determine whether a user query is relevant to ARC enterprise knowledge.

This is Step 0 in the retrieval flow — the gate that decides whether to
invoke ARC retrieval at all. In production, this would live in Integration
Hub's skill/system prompt. In the spike, we implement it as a standalone
module to prove the concept.

The detector uses a lightweight LLM call with knowledge of what ARC contains
to classify the query as relevant or not.
"""

import logging

from llm_client import call_llm

log = logging.getLogger(__name__)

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
- Client stories, proof points, or engagement references
- Competitive differentiation or unique selling points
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

Output ONLY one word: RELEVANT or NOT_RELEVANT"""


def is_arc_relevant(query: str, *, use_llm: bool = True) -> bool:
    """Determine if a query is relevant to ARC enterprise knowledge.

    Args:
        query: The user's query
        use_llm: If False, always returns True (bypass for testing)

    Returns:
        True if the query should trigger ARC retrieval, False otherwise.
    """
    if not use_llm:
        return True

    try:
        response = call_llm(
            RELEVANCE_SYSTEM_PROMPT,
            query,
            temperature=0.0,
            max_tokens=10,
        )
        decision = response.strip().upper()
        is_relevant = "RELEVANT" in decision and "NOT_RELEVANT" not in decision
        log.info("Relevance check: '%s' -> %s", query[:60], "RELEVANT" if is_relevant else "NOT_RELEVANT")
        return is_relevant
    except Exception as e:
        log.warning("Relevance detection failed: %s. Defaulting to relevant.", e)
        return True  # Fail open — don't block retrieval on classifier errors
