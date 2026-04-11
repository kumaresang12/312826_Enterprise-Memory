"""LLM-based query optimization for retrieval."""

import logging

from llm_client import call_llm

log = logging.getLogger(__name__)

OPTIMIZER_SYSTEM_PROMPT = """You are optimizing a search query for semantic vector retrieval against an enterprise knowledge base about Accenture solutions, assets, and capabilities.

Your job is to rewrite the user's query into a SINGLE improved search query that will return the most relevant results. The retrieval system uses embedding similarity — not keyword matching — so focus on meaning, not exact phrases.

Rules:
- Output exactly ONE search query (not multiple)
- Strip conversational noise ("I'm looking for", "can you help me", "I need to")
- Preserve specific names, industries, and technologies exactly as stated
- Expand vague terms with domain-specific language (e.g., "cost cutting" → "cost optimization and spend management")
- If the user mentions a specific solution or asset by name, keep the name prominent
- Add context terms that clarify intent (e.g., "SAP" alone → "SAP S/4HANA enterprise transformation solutions")
- Do NOT use boolean operators, quotes, or search syntax — write natural language
- Do NOT split into multiple queries
- Do NOT add document-type vocabulary (like "solution narrative" or "delivery asset") — the embedding model handles semantic matching
- If the query is about a competitor, general knowledge, or a topic outside Accenture's solution portfolio, return the query as-is — do NOT rewrite it into Accenture language
- Keep the query concise — under 25 words

Output ONLY the optimized query. No explanation."""


def optimize_query(query: str, *, use_llm: bool = True, api_key: str = "") -> list[str]:
    """Optimize a user query for retrieval."""
    if not use_llm:
        return [query.strip()]

    try:
        response = call_llm(
            OPTIMIZER_SYSTEM_PROMPT,
            query,
            temperature=0.0,
            max_tokens=300,
            api_key=api_key,
        )
        queries = [line.strip() for line in response.strip().split("\n") if line.strip()]
        if not queries:
            log.warning("Query optimizer returned empty. Using original query.")
            return [query.strip()]
        log.info("Optimized query into %d sub-queries: %s", len(queries), queries)
        return queries[:3]
    except Exception as e:
        log.warning("Query optimization failed: %s. Using original query.", e)
        return [query.strip()]
