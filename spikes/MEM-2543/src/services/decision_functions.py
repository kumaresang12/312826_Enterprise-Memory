"""Pluggable decision functions for the expansion engine.

Defines the ExpansionDecider protocol with 7 decision points (CLAUDE.md Phases 1-5),
plus three concrete implementations:
- AcceptAllDecider: includes everything (recall ceiling)
- GroundTruthDecider: uses known SA answers (isolates engine correctness)
- KeywordDecider: simple keyword overlap baseline
"""

import logging
import re
from typing import Protocol

from src.services.group_descriptions import get_group_description
from src.services.llm_service import complete_json

logger = logging.getLogger(__name__)


class ExpansionDecider(Protocol):
    """Protocol defining every decision point in the expansion pipeline."""

    def scope_method_groups(
        self, query: str, groups: dict[str, int]
    ) -> list[str]:
        """Phase 1: Select which method groups are relevant for this query.

        Args:
            query: User's engagement description.
            groups: {group_name: method_count} for all 22 groups.

        Returns:
            List of selected group names.
        """
        ...

    def evaluate_root_relevance(
        self,
        query: str,
        nid: int,
        title: str,
        content: str,
        is_structurally_needed: bool,
    ) -> bool:
        """Phase 2b: Decide if a root method is relevant.

        Args:
            query: User's engagement description.
            nid: Method node ID.
            title: Method title.
            content: Method what_is_it text from content store.
            is_structurally_needed: True if this root's deliverables are required downstream.

        Returns:
            True to include this root in expansion.
        """
        ...

    def select_variant(
        self,
        query: str,
        base_nid: int,
        base_title: str,
        variant_options: list[tuple[int, str, str]],
    ) -> int:
        """Phase 3: Select the correct variant at a branch point.

        Args:
            query: User's engagement description.
            base_nid: Base method nid.
            base_title: Base method title.
            variant_options: [(variant_nid, variant_title, variant_content), ...].

        Returns:
            Selected variant nid, or base_nid if no variant is preferred.
        """
        ...

    def select_deliverable_creator(
        self,
        query: str,
        deliverable_nid: int,
        deliverable_title: str,
        creator_options: list[tuple[int, str, str]],
    ) -> int:
        """Phase 3: Select which method should create a shared deliverable.

        Args:
            query: User's engagement description.
            deliverable_nid: Deliverable node ID.
            deliverable_title: Deliverable title.
            creator_options: [(method_nid, method_title, method_content), ...].

        Returns:
            Selected creator method nid.
        """
        ...

    def evaluate_method_relevance(
        self,
        query: str,
        nid: int,
        title: str,
        content: str,
        dependency_context: str,
    ) -> bool:
        """Phase 3: Decide if a structurally connected method is relevant.

        Args:
            query: User's engagement description.
            nid: Method node ID.
            title: Method title.
            content: Method what_is_it text.
            dependency_context: Description of why this method was reached.

        Returns:
            True to include this method.
        """
        ...

    def resolve_cross_group_deps(
        self,
        query: str,
        pending_deps: list[tuple[int, str, list[int]]],
    ) -> list[int]:
        """Phase 4: Decide which cross-group dependencies to follow.

        Args:
            query: User's engagement description.
            pending_deps: [(method_nid, group_name, deliverable_nids), ...].

        Returns:
            List of method nids to include.
        """
        ...

    def evaluate_gap_methods(
        self,
        query: str,
        gap_methods: list[tuple[int, str, str]],
    ) -> list[int]:
        """Phase 5: Decide which unreached methods to include as gaps.

        Args:
            query: User's engagement description.
            gap_methods: [(nid, title, content), ...].

        Returns:
            List of method nids to include.
        """
        ...


class AcceptAllDecider:
    """Include everything — measures graph structural coverage (recall ceiling)."""

    def scope_method_groups(
        self, query: str, groups: dict[str, int]
    ) -> list[str]:
        return list(groups.keys())

    def evaluate_root_relevance(
        self,
        query: str,
        nid: int,
        title: str,
        content: str,
        is_structurally_needed: bool,
    ) -> bool:
        return True

    def select_variant(
        self,
        query: str,
        base_nid: int,
        base_title: str,
        variant_options: list[tuple[int, str, str]],
    ) -> int:
        # Accept all: include base (variants will be handled by expansion visiting them)
        return base_nid

    def select_deliverable_creator(
        self,
        query: str,
        deliverable_nid: int,
        deliverable_title: str,
        creator_options: list[tuple[int, str, str]],
    ) -> int:
        # Pick the first creator
        return creator_options[0][0] if creator_options else deliverable_nid

    def evaluate_method_relevance(
        self,
        query: str,
        nid: int,
        title: str,
        content: str,
        dependency_context: str,
    ) -> bool:
        return True

    def resolve_cross_group_deps(
        self,
        query: str,
        pending_deps: list[tuple[int, str, list[int]]],
    ) -> list[int]:
        return [nid for nid, _, _ in pending_deps]

    def evaluate_gap_methods(
        self,
        query: str,
        gap_methods: list[tuple[int, str, str]],
    ) -> list[int]:
        return [nid for nid, _, _ in gap_methods]


class GroundTruthDecider:
    """Uses known SA answers to isolate engine correctness from decision quality.

    Only includes methods and groups that appear in the ground truth SA.
    """

    def __init__(
        self, sa_method_nids: set[int], sa_groups: set[str]
    ) -> None:
        self._method_nids = sa_method_nids
        self._groups = sa_groups

    def scope_method_groups(
        self, query: str, groups: dict[str, int]
    ) -> list[str]:
        return [g for g in groups if g in self._groups]

    def evaluate_root_relevance(
        self,
        query: str,
        nid: int,
        title: str,
        content: str,
        is_structurally_needed: bool,
    ) -> bool:
        return nid in self._method_nids

    def select_variant(
        self,
        query: str,
        base_nid: int,
        base_title: str,
        variant_options: list[tuple[int, str, str]],
    ) -> int:
        # Select the variant that appears in the ground truth
        for v_nid, _, _ in variant_options:
            if v_nid in self._method_nids:
                return v_nid
        # Fall back to base if no variant matches
        return base_nid

    def select_deliverable_creator(
        self,
        query: str,
        deliverable_nid: int,
        deliverable_title: str,
        creator_options: list[tuple[int, str, str]],
    ) -> int:
        for m_nid, _, _ in creator_options:
            if m_nid in self._method_nids:
                return m_nid
        return creator_options[0][0] if creator_options else deliverable_nid

    def evaluate_method_relevance(
        self,
        query: str,
        nid: int,
        title: str,
        content: str,
        dependency_context: str,
    ) -> bool:
        return nid in self._method_nids

    def resolve_cross_group_deps(
        self,
        query: str,
        pending_deps: list[tuple[int, str, list[int]]],
    ) -> list[int]:
        return [nid for nid, _, _ in pending_deps if nid in self._method_nids]

    def evaluate_gap_methods(
        self,
        query: str,
        gap_methods: list[tuple[int, str, str]],
    ) -> list[int]:
        return [nid for nid, _, _ in gap_methods if nid in self._method_nids]


class KeywordDecider:
    """Simple keyword matching baseline — no LLM needed.

    Splits query into keywords, checks overlap with content text.
    A method is relevant if its content shares enough keywords with the query.
    """

    def __init__(self, min_keyword_overlap: int = 1) -> None:
        self._min_overlap = min_keyword_overlap

    @staticmethod
    def _extract_keywords(text: str) -> set[str]:
        """Extract meaningful keywords from text (lowercase, 4+ chars)."""
        words = set(re.findall(r"[a-zA-Z]{4,}", text.lower()))
        # Remove very common stop words
        stop = {
            "this", "that", "with", "from", "have", "been", "will", "would",
            "could", "should", "their", "there", "what", "when", "which",
            "method", "deliverable", "approach", "process", "ensure",
            "provide", "include", "following", "based", "using", "across",
        }
        return words - stop

    def _is_relevant(self, query: str, content: str) -> bool:
        q_kw = self._extract_keywords(query)
        c_kw = self._extract_keywords(content)
        overlap = q_kw & c_kw
        return len(overlap) >= self._min_overlap

    def scope_method_groups(
        self, query: str, groups: dict[str, int]
    ) -> list[str]:
        q_kw = self._extract_keywords(query)
        selected = []
        for group_name in groups:
            g_kw = self._extract_keywords(group_name)
            if q_kw & g_kw:
                selected.append(group_name)
        # Always include Engagement Management and Quality & Success Management
        for mandatory in ("Engagement Management", "Quality & Success Management"):
            if mandatory in groups and mandatory not in selected:
                selected.append(mandatory)
        return selected if selected else list(groups.keys())[:5]

    def evaluate_root_relevance(
        self,
        query: str,
        nid: int,
        title: str,
        content: str,
        is_structurally_needed: bool,
    ) -> bool:
        if is_structurally_needed:
            return True
        return self._is_relevant(query, f"{title} {content}")

    def select_variant(
        self,
        query: str,
        base_nid: int,
        base_title: str,
        variant_options: list[tuple[int, str, str]],
    ) -> int:
        q_kw = self._extract_keywords(query)
        best_nid = base_nid
        best_overlap = 0
        for v_nid, v_title, v_content in variant_options:
            v_kw = self._extract_keywords(f"{v_title} {v_content}")
            overlap = len(q_kw & v_kw)
            if overlap > best_overlap:
                best_overlap = overlap
                best_nid = v_nid
        return best_nid

    def select_deliverable_creator(
        self,
        query: str,
        deliverable_nid: int,
        deliverable_title: str,
        creator_options: list[tuple[int, str, str]],
    ) -> int:
        q_kw = self._extract_keywords(query)
        best_nid = creator_options[0][0]
        best_overlap = 0
        for m_nid, m_title, m_content in creator_options:
            m_kw = self._extract_keywords(f"{m_title} {m_content}")
            overlap = len(q_kw & m_kw)
            if overlap > best_overlap:
                best_overlap = overlap
                best_nid = m_nid
        return best_nid

    def evaluate_method_relevance(
        self,
        query: str,
        nid: int,
        title: str,
        content: str,
        dependency_context: str,
    ) -> bool:
        return self._is_relevant(query, f"{title} {content}")

    def resolve_cross_group_deps(
        self,
        query: str,
        pending_deps: list[tuple[int, str, list[int]]],
    ) -> list[int]:
        # Only include cross-group deps with keyword relevance
        q_kw = self._extract_keywords(query)
        accepted = []
        for nid, group, d_nids in pending_deps:
            g_kw = self._extract_keywords(group)
            if q_kw & g_kw:
                accepted.append(nid)
        return accepted if accepted else []

    def evaluate_gap_methods(
        self,
        query: str,
        gap_methods: list[tuple[int, str, str]],
    ) -> list[int]:
        return [
            nid
            for nid, title, content in gap_methods
            if self._is_relevant(query, f"{title} {content}")
        ]


class LLMDecider:
    """LLM-backed expansion decisions using content context.

    Uses complete_json() at each decision point. Falls back to KeywordDecider
    on any LLM failure.
    """

    MANDATORY_GROUPS = ("Engagement Management", "Quality & Success Management")

    def __init__(
        self,
        model: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 2048,
        use_descriptions: bool = True,
    ) -> None:
        self._model = model
        self._temperature = temperature
        self._max_tokens = max_tokens
        self._use_descriptions = use_descriptions
        self._fallback = KeywordDecider()
        self._call_count = 0
        self._fallback_count = 0
        self._decision_stats: dict[str, dict[str, int]] = {}

    def _track_decision(self, decision_type: str, used_fallback: bool) -> None:
        """Track per-decision-type stats."""
        if decision_type not in self._decision_stats:
            self._decision_stats[decision_type] = {"calls": 0, "fallbacks": 0}
        self._decision_stats[decision_type]["calls"] += 1
        if used_fallback:
            self._decision_stats[decision_type]["fallbacks"] += 1

    @property
    def stats(self) -> dict:
        return {
            "llm_calls": self._call_count,
            "fallback_count": self._fallback_count,
            "fallback_rate": (
                round(self._fallback_count / self._call_count, 4)
                if self._call_count
                else 0.0
            ),
            "by_decision_type": dict(self._decision_stats),
        }

    def _llm_call(self, messages: list[dict[str, str]]) -> dict | None:
        """Call complete_json with tracking. Returns None on failure."""
        self._call_count += 1
        try:
            return complete_json(
                messages=messages,
                model=self._model,
                temperature=self._temperature,
                max_tokens=self._max_tokens,
            )
        except Exception:
            self._fallback_count += 1
            logger.warning("LLM call failed (call #%d), using fallback", self._call_count)
            return None

    def scope_method_groups(
        self, query: str, groups: dict[str, int]
    ) -> list[str]:
        group_lines = []
        for name, count in groups.items():
            if self._use_descriptions:
                desc = get_group_description(name)
            else:
                desc = ""
            if desc:
                group_lines.append(f"- **{name}** ({count} methods): {desc}")
            else:
                group_lines.append(f"- **{name}** ({count} methods)")
        group_list = "\n".join(group_lines)
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a methodology expert selecting which method groups are relevant "
                    "for a client engagement. Return JSON: {\"selected_groups\": [...]}\n"
                    "Select only groups whose methods are clearly relevant to this engagement. "
                    "Do not include groups that are only tangentially related. Precision "
                    "matters — selecting too many groups produces a bloated, unfocused plan."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Engagement: {query}\n\n"
                    f"Available method groups:\n{group_list}\n\n"
                    "Which groups are relevant for this engagement?"
                ),
            },
        ]
        result = self._llm_call(messages)
        if result and "selected_groups" in result:
            selected = [g for g in result["selected_groups"] if g in groups]
            if selected:
                # Enforce mandatory groups
                for mandatory in self.MANDATORY_GROUPS:
                    if mandatory in groups and mandatory not in selected:
                        selected.append(mandatory)
                self._track_decision("scope_method_groups", False)
                return selected

        self._fallback_count += 1
        self._track_decision("scope_method_groups", True)
        return self._fallback.scope_method_groups(query, groups)

    def evaluate_root_relevance(
        self,
        query: str,
        nid: int,
        title: str,
        content: str,
        is_structurally_needed: bool,
    ) -> bool:
        if is_structurally_needed:
            return True

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a methodology expert evaluating whether a method is relevant "
                    "for a specific engagement. Return JSON: {\"relevant\": true/false}"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Engagement: {query}\n\n"
                    f"Method: {title} (nid={nid})\n"
                    f"Description: {content}\n\n"
                    f"Given that this method exists to do the above, does it serve a purpose "
                    f"in this engagement? Consider whether the engagement would need this "
                    f"method's outputs or activities."
                ),
            },
        ]
        result = self._llm_call(messages)
        if result and "relevant" in result:
            self._track_decision("evaluate_root", False)
            return bool(result["relevant"])

        self._fallback_count += 1
        self._track_decision("evaluate_root", True)
        return self._fallback.evaluate_root_relevance(
            query, nid, title, content, is_structurally_needed
        )

    def select_variant(
        self,
        query: str,
        base_nid: int,
        base_title: str,
        variant_options: list[tuple[int, str, str]],
    ) -> int:
        valid_nids = {base_nid} | {v[0] for v in variant_options}
        variants_text = "\n".join(
            f"- nid={v_nid}: {v_title}\n  {v_content[:300]}"
            for v_nid, v_title, v_content in variant_options
        )
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a methodology expert selecting the correct method variant for "
                    "a specific engagement context. Return JSON: {\"selected_nid\": <int>}\n"
                    f"Valid nids: base={base_nid} or one of the variants listed."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Engagement: {query}\n\n"
                    f"Base method: {base_title} (nid={base_nid})\n\n"
                    f"Available variants:\n{variants_text}\n\n"
                    f"Which variant best fits this engagement? If no variant is clearly "
                    f"better, select the base method (nid={base_nid})."
                ),
            },
        ]
        result = self._llm_call(messages)
        if result and "selected_nid" in result:
            selected = result["selected_nid"]
            if selected in valid_nids:
                self._track_decision("select_variant", False)
                return selected

        self._fallback_count += 1
        self._track_decision("select_variant", True)
        return self._fallback.select_variant(query, base_nid, base_title, variant_options)

    def select_deliverable_creator(
        self,
        query: str,
        deliverable_nid: int,
        deliverable_title: str,
        creator_options: list[tuple[int, str, str]],
    ) -> int:
        valid_nids = {c[0] for c in creator_options}
        creators_text = "\n".join(
            f"- nid={m_nid}: {m_title}\n  {m_content[:300]}"
            for m_nid, m_title, m_content in creator_options
        )
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a methodology expert selecting which method should create a "
                    "shared deliverable for this engagement. Return JSON: "
                    "{\"selected_nid\": <int>}"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Engagement: {query}\n\n"
                    f"Deliverable: {deliverable_title} (nid={deliverable_nid})\n\n"
                    f"Candidate creator methods:\n{creators_text}\n\n"
                    f"Which method is the most appropriate creator for this deliverable "
                    f"in this engagement context?"
                ),
            },
        ]
        result = self._llm_call(messages)
        if result and "selected_nid" in result:
            selected = result["selected_nid"]
            if selected in valid_nids:
                self._track_decision("select_creator", False)
                return selected

        self._fallback_count += 1
        self._track_decision("select_creator", True)
        return self._fallback.select_deliverable_creator(
            query, deliverable_nid, deliverable_title, creator_options
        )

    def evaluate_method_relevance(
        self,
        query: str,
        nid: int,
        title: str,
        content: str,
        dependency_context: str,
    ) -> bool:
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a methodology expert evaluating whether a structurally "
                    "connected method is relevant for a specific engagement. "
                    "Return JSON: {\"relevant\": true/false}\n"
                    "Being reached via a dependency chain does not guarantee relevance. "
                    "Assess whether this method's activities and outputs are genuinely "
                    "needed for this specific engagement."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Engagement: {query}\n\n"
                    f"Method: {title} (nid={nid})\n"
                    f"Description: {content}\n"
                    f"Dependency context: {dependency_context}\n\n"
                    f"Given that this method exists to do the above and was reached via "
                    f"the dependency chain described, is it relevant to this engagement?"
                ),
            },
        ]
        result = self._llm_call(messages)
        if result and "relevant" in result:
            self._track_decision("evaluate_method", False)
            return bool(result["relevant"])

        self._fallback_count += 1
        self._track_decision("evaluate_method", True)
        return self._fallback.evaluate_method_relevance(
            query, nid, title, content, dependency_context
        )

    def resolve_cross_group_deps(
        self,
        query: str,
        pending_deps: list[tuple[int, str, list[int]]],
    ) -> list[int]:
        if not pending_deps:
            return []

        deps_text = "\n".join(
            f"- nid={nid}: group={group}, needed for deliverables {d_nids}"
            for nid, group, d_nids in pending_deps
        )
        all_nids = {nid for nid, _, _ in pending_deps}
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a methodology expert deciding which cross-group dependencies "
                    "to include. These methods were reached because methods already in the "
                    "plan depend on their deliverables. Return JSON: {\"include_nids\": [...]}\n"
                    "Structural dependency does not guarantee relevance. Include only methods "
                    "whose activities and outputs are genuinely needed for this engagement. "
                    "Exclude methods that serve a different engagement type or context."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Engagement: {query}\n\n"
                    f"Cross-group dependencies:\n{deps_text}\n\n"
                    f"Which of these methods should be included?"
                ),
            },
        ]
        result = self._llm_call(messages)
        if result and "include_nids" in result:
            selected = [nid for nid in result["include_nids"] if nid in all_nids]
            self._track_decision("resolve_cross_group", False)
            return selected

        self._fallback_count += 1
        self._track_decision("resolve_cross_group", True)
        return self._fallback.resolve_cross_group_deps(query, pending_deps)

    def evaluate_gap_methods(
        self,
        query: str,
        gap_methods: list[tuple[int, str, str]],
    ) -> list[int]:
        if not gap_methods:
            return []

        gaps_text = "\n".join(
            f"- nid={nid}: {title}\n  {content[:300]}"
            for nid, title, content in gap_methods
        )
        all_nids = {nid for nid, _, _ in gap_methods}
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a methodology expert evaluating unreached methods. These "
                    "methods were not reached by dependency expansion. "
                    "Return JSON: {\"include_nids\": [...]}\n"
                    "Most unreached methods are correctly unreached — they are not needed "
                    "for this engagement. Only include methods that are independently "
                    "essential (e.g., mandatory governance or compliance activities that "
                    "apply regardless of dependency paths). When in doubt, exclude."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Engagement: {query}\n\n"
                    f"Unreached methods:\n{gaps_text}\n\n"
                    f"Which of these methods are independently needed for this engagement?"
                ),
            },
        ]
        result = self._llm_call(messages)
        if result and "include_nids" in result:
            selected = [nid for nid in result["include_nids"] if nid in all_nids]
            self._track_decision("evaluate_gap", False)
            return selected

        self._fallback_count += 1
        self._track_decision("evaluate_gap", True)
        return self._fallback.evaluate_gap_methods(query, gap_methods)
