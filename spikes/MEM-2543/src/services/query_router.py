"""Query router: determines expansion approach based on query characteristics.

Routes queries to forward, backward, or hybrid expansion:
- Queries naming specific deliverables or outcomes → backward
- Broad engagement queries → forward
- Mixed queries (broad + specific outcome) → hybrid
"""

import logging
import re

import networkx as nx

from src.services.llm_service import complete_json

logger = logging.getLogger(__name__)


class QueryRoute:
    """Result of query routing."""

    def __init__(
        self,
        mode: str,  # "forward", "backward", "hybrid"
        target_deliverable_nid: int | None = None,
        rationale: str = "",
    ) -> None:
        self.mode = mode
        self.target_deliverable_nid = target_deliverable_nid
        self.rationale = rationale

    def __repr__(self) -> str:
        return f"QueryRoute(mode={self.mode!r}, target={self.target_deliverable_nid})"


def route_query(
    query: str,
    G: nx.MultiDiGraph,
    use_llm: bool = True,
) -> QueryRoute:
    """Determine which expansion approach to use.

    Args:
        query: User's natural-language query.
        G: The knowledge graph.
        use_llm: If True, use LLM for classification. Otherwise, keyword heuristic.

    Returns:
        QueryRoute with mode and optional target deliverable.
    """
    if use_llm:
        route = _llm_route(query, G)
        if route:
            return route

    return _heuristic_route(query, G)


def _heuristic_route(query: str, G: nx.MultiDiGraph) -> QueryRoute:
    """Keyword-based routing heuristic."""
    q_lower = query.lower()

    # Deliverable-targeted patterns
    deliverable_patterns = [
        r"produce (?:a |an |the )?(.+?)(?:\s+for\b|\s*\?|$)",
        r"create (?:a |an |the )?(.+?)(?:\s+for\b|\s*\?|$)",
        r"how (?:do i|to) (?:produce|create|build|deliver) "
        r"(?:a |an |the )?(.+?)(?:\s+for\b|\s*\?|$)",
    ]

    for pattern in deliverable_patterns:
        match = re.search(pattern, q_lower)
        if match:
            target_name = match.group(1).strip().rstrip("?.,")
            d_nid = _find_deliverable_by_name(G, target_name)
            if d_nid:
                return QueryRoute(
                    mode="backward",
                    target_deliverable_nid=d_nid,
                    rationale=f"Query targets deliverable: {target_name}",
                )

    # Phase-focused patterns → forward (subset handled by group scoping)
    phase_patterns = [
        r"\b(?:plan|design|execute) the (\w+) phase\b",
        r"\b(\w+) phase\b",
        r"\b(\w+) activities\b",
    ]
    for pattern in phase_patterns:
        if re.search(pattern, q_lower):
            return QueryRoute(
                mode="forward",
                rationale="Query focuses on specific phase/activities — forward with scoping",
            )

    # Default: broad engagement → forward
    return QueryRoute(mode="forward", rationale="Broad engagement query — forward expansion")


def _llm_route(query: str, G: nx.MultiDiGraph) -> QueryRoute | None:
    """Use LLM to classify query type and identify target deliverable if any."""
    messages = [
        {
            "role": "system",
            "content": (
                "You classify engagement planning queries into one of three types:\n"
                '1. "forward" — broad engagement queries (e.g., "plan an SAP migration")\n'
                '2. "backward" — queries targeting a specific deliverable or output '
                '(e.g., "how do I produce a Test Strategy?")\n'
                '3. "hybrid" — queries combining a broad engagement type with a specific '
                'outcome (e.g., "SAP migration focusing on data migration plan")\n\n'
                "Return JSON: {\"mode\": \"forward\"|\"backward\"|\"hybrid\", "
                "\"target_deliverable\": \"name or null\", \"rationale\": \"brief reason\"}"
            ),
        },
        {
            "role": "user",
            "content": f"Classify this query: {query}",
        },
    ]
    try:
        result = complete_json(messages=messages, temperature=0.0, max_tokens=256)
        mode = result.get("mode", "forward")
        if mode not in ("forward", "backward", "hybrid"):
            mode = "forward"

        target_name = result.get("target_deliverable")
        target_nid = None
        if target_name and mode in ("backward", "hybrid"):
            target_nid = _find_deliverable_by_name(G, target_name)
            if not target_nid:
                # Can't find deliverable — fall back to forward
                mode = "forward"

        return QueryRoute(
            mode=mode,
            target_deliverable_nid=target_nid,
            rationale=result.get("rationale", "LLM classification"),
        )
    except Exception:
        logger.warning("LLM query routing failed, falling back to heuristic")
        return None


def _find_deliverable_by_name(G: nx.MultiDiGraph, name: str) -> int | None:
    """Find a deliverable node by fuzzy name matching."""
    name_lower = name.lower().strip()

    # Exact match first
    for nid, attrs in G.nodes(data=True):
        if attrs.get("bundle") == "deliverable":
            title = attrs.get("title", "").lower()
            if title == name_lower:
                return nid

    # Substring match
    best_nid = None
    best_len = 0
    for nid, attrs in G.nodes(data=True):
        if attrs.get("bundle") == "deliverable":
            title = attrs.get("title", "").lower()
            if name_lower in title or title in name_lower:
                if len(title) > best_len:
                    best_len = len(title)
                    best_nid = nid

    return best_nid
