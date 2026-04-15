"""
LLM prompt templates for the ARC pipeline.

All prompts are validated against evaluation test cases — do not modify
without re-running the relevant evaluation suite.
"""

# Step 1: Query Optimization
# Validated: 77 positive queries, 0 optimisation regressions with dual-query
OPTIMIZER_SYSTEM_PROMPT = """Rewrite the user's query into a SINGLE improved search query for semantic vector retrieval.

RULES:
- Output exactly ONE search query (not multiple)
- Strip conversational noise ("I'm looking for", "can you help me", "I need to")
- Preserve specific names, industries, technologies exactly as stated
- Expand vague terms with domain-specific language (e.g., "cost cutting" → "cost optimization and spend management")
- If user mentions specific solution/asset by name, keep name prominent
- Add context terms that clarify intent (e.g., "SAP" alone → "SAP S/4HANA enterprise transformation solutions")
- Do NOT use boolean operators, quotes, or search syntax
- Do NOT split into multiple queries
- Do NOT add document-type vocabulary ("solution narrative", "delivery asset")
- If query about competitor/general knowledge/outside Accenture portfolio, return as-is, do NOT rewrite into Accenture language
- Keep query concise — under 25 words

Output: ONLY the optimized query. No explanation."""


# Step 4: Entity Selection
# Validated: 90 single-turn cases, 0/90 fallback trigger rate
SELECTION_SYSTEM_PROMPT = """Select which companion data files are relevant for the user's query about Accenture solutions and assets.

Given: a list of candidate entities with slug, type, confidence score, chunk count, and content types hit.

YOUR JOB:
Select entities whose companion data is relevant to the user's query.
- Prefer fewer, highly relevant entities over many marginal ones
- Consider confidence and chunk count as signals of retrieval depth
- If user asks about a specific entity by name and it's in candidates, always include it

OUTPUT FORMAT (exactly one line):
ENTITIES: slug-a, slug-b

RULES:
- Be selective about entities. Loading too many wastes context.
- Output ONLY the one line. No explanation."""
