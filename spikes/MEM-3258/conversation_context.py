"""Conversation context manager for multi-turn chat support.

Maintains state across turns and enriches follow-up queries with context
from previous turns. In production, this would live in Integration Hub.
In the spike, we implement it to prove multi-turn works end-to-end.
"""

import logging

from llm_client import call_llm

log = logging.getLogger(__name__)


CONTEXT_ENRICHMENT_PROMPT = """You are resolving references in a follow-up message within a conversation about Accenture enterprise solutions.

Given the conversation history and the user's latest message, rewrite the latest message as a STANDALONE query that can be understood without any prior context.

Rules:
- Replace pronouns ("it", "this", "that", "them") with the specific entity they refer to
- Replace "this solution" / "the solution" with the actual solution name from context
- Replace "this asset" / "the asset" / "the tool" with the actual asset name from context
- If the user says "what about X instead" or "now for Y", carry forward the same question type but with the new subject
- If the user says "tell me more" or "go deeper", keep the same entity and ask for more detail
- If the latest message is already self-contained, return it as-is with minimal changes
- Keep the rewritten query natural and concise

Output ONLY the rewritten query. No explanation."""


class ConversationContext:
    """Maintains conversation state and enriches follow-up queries.

    Usage:
        ctx = ConversationContext()
        enriched = ctx.enrich("What solutions do we have for energy?")
        # ... run retrieval with enriched query ...
        ctx.add_turn("What solutions do we have for energy?", result)

        enriched = ctx.enrich("Tell me more about the SAP one")
        # enriched -> "Tell me more about the Energy Enterprise Transformation on SAP Technologies solution"
    """

    def __init__(self, max_history: int = 10):
        self.turns: list[dict] = []
        self.max_history = max_history
        self.active_solution: str | None = None
        self.active_asset: str | None = None

    def add_turn(self, query: str, result=None):
        """Record a completed turn with its retrieval result."""
        turn = {"query": query}

        if result and hasattr(result, "entities") and result.entities:
            top = result.entities[0]
            turn["top_entity_type"] = top.entity_type
            turn["top_entity_slug"] = top.slug
            if top.companion_data:
                turn["top_entity_name"] = top.companion_data.get("name", top.slug)
            else:
                turn["top_entity_name"] = top.slug

            # Update active context
            if top.entity_type == "solution":
                self.active_solution = turn["top_entity_name"]
            elif top.entity_type == "asset":
                self.active_asset = turn["top_entity_name"]

        self.turns.append(turn)
        if len(self.turns) > self.max_history:
            self.turns = self.turns[-self.max_history:]

    def enrich(self, query: str, *, use_llm: bool = True) -> str:
        """Enrich a query with conversation context.

        If this is the first turn or the query is self-contained, returns as-is.
        For follow-ups with pronouns/references, uses LLM to resolve them.
        """
        if not self.turns:
            return query

        # Build conversation history summary
        history_lines = []
        for t in self.turns[-5:]:  # Last 5 turns
            entity_info = ""
            if "top_entity_name" in t:
                entity_info = f" [Found: {t['top_entity_type']} '{t['top_entity_name']}']"
            history_lines.append(f"User: {t['query']}{entity_info}")

        history = "\n".join(history_lines)

        if not use_llm:
            # Simple heuristic: if query contains pronouns and we have active context, prepend it
            pronouns = {"it", "this", "that", "its", "them", "they"}
            query_words = set(query.lower().split())
            if query_words & pronouns and self.active_solution:
                return f"{query} (regarding {self.active_solution})"
            return query

        try:
            response = call_llm(
                CONTEXT_ENRICHMENT_PROMPT,
                f"Conversation history:\n{history}\n\nLatest message: {query}",
                temperature=0.0,
                max_tokens=200,
            )
            enriched = response.strip()
            if enriched:
                log.info("Context enrichment: '%s' -> '%s'", query[:50], enriched[:80])
                return enriched
        except Exception as e:
            log.warning("Context enrichment failed: %s. Using original query.", e)

        return query

    def reset(self):
        """Clear conversation state."""
        self.turns = []
        self.active_solution = None
        self.active_asset = None
