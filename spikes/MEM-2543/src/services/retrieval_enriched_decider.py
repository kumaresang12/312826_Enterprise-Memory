"""Retrieval-enriched expansion decider — feeds Milvus retrieval scores into every decision.

Implements ExpansionDecider protocol. Before expansion begins, pre-computes hybrid search
scores for all methods in scoped groups. These scores are passed to the LLM at every
decision point as additional evidence, turning it from a permissive yes/no evaluator into
a discriminating ranker backed by retrieval signal.

Key differences from LLMDecider:
- Pre-computed retrieval scores for all methods in scoped groups (not just top-10)
- Batch root evaluation (1 ranking call per group instead of N yes/no calls)
- Group-level method budgets derived from retrieval score distribution
- Retrieval scores surfaced in every LLM prompt as evidence
"""

import logging
import statistics

from pymilvus import MilvusClient

from src.services.content_store import ContentStore
from src.services.decision_functions import KeywordDecider
from src.services.embedding_service import generate_embeddings
from src.services.graph_service import (
    get_all_sa_titles,
    get_method_group_for_nid,
    get_method_groups_for_nid,
    get_methods_by_group,
    get_root_methods,
    get_sa_method_nids,
)
from src.services.group_descriptions import get_group_description
from src.services.llm_service import complete_json
from src.services.retrieval_service import search_by_method_group

logger = logging.getLogger(__name__)

MANDATORY_GROUPS = ("Engagement Management", "Quality & Success Management")
TOP_K_PER_GROUP = 100
MIN_GROUP_BUDGET = 3
TOTAL_PLAN_BUDGET = 85


def compute_group_priors(G) -> dict[str, dict]:
    """Compute per-group calibration priors from cross-SA ground truth patterns.

    For each of the 22 method groups, across all 27 SAs that include it:
    - median: median method count per SA (used as root budget)
    - p75: 75th percentile (used as total group budget including BFS)
    - inclusion_rate: fraction of SAs using this group (used in scoping prompt)
    """
    sa_titles = get_all_sa_titles(G)
    n_sas = len(sa_titles)
    if n_sas == 0:
        return {}

    # Collect per-group method counts across all SAs
    group_counts: dict[str, list[int]] = {}
    for sa_title in sa_titles:
        sa_nids = get_sa_method_nids(G, sa_title)
        # Tally methods per group for this SA
        sa_group_counts: dict[str, int] = {}
        for nid in sa_nids:
            for grp in get_method_groups_for_nid(G, nid):
                sa_group_counts[grp] = sa_group_counts.get(grp, 0) + 1
        for grp, count in sa_group_counts.items():
            group_counts.setdefault(grp, []).append(count)

    priors: dict[str, dict] = {}
    for grp, counts in group_counts.items():
        sorted_counts = sorted(counts)
        n = len(sorted_counts)
        median_val = int(statistics.median(sorted_counts))
        # 75th percentile: linear interpolation
        p75_idx = 0.75 * (n - 1)
        lo = int(p75_idx)
        hi = min(lo + 1, n - 1)
        frac = p75_idx - lo
        p75_val = int(sorted_counts[lo] + frac * (sorted_counts[hi] - sorted_counts[lo]))
        inclusion_rate = round(n / n_sas, 2)
        priors[grp] = {
            "median": median_val,
            "p75": p75_val,
            "inclusion_rate": inclusion_rate,
        }

    logger.info(
        "Computed group priors for %d groups from %d SAs", len(priors), n_sas
    )
    return priors


def _score_label(score: float) -> str:
    """Human-readable label for a retrieval score."""
    if score >= 0.6:
        return "high"
    if score >= 0.3:
        return "moderate"
    if score > 0.0:
        return "low"
    return "not found in retrieval"


class RetrievalEnrichedDecider:
    """ExpansionDecider that enriches every decision with Milvus retrieval scores.

    On init:
    1. Runs hybrid_search scoped to each group to get retrieval scores for all methods.
    2. Computes group-level budgets from score distribution.
    3. Pre-computes batch root decisions using retrieval scores + LLM ranking.
    """

    def __init__(
        self,
        milvus_client: MilvusClient,
        content_store: ContentStore,
        query: str,
        scoped_groups: list[str],
        graph,
        model: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> None:
        self._client = milvus_client
        self._content = content_store
        self._query = query
        self._G = graph
        self._model = model
        self._temperature = temperature
        self._max_tokens = max_tokens
        self._fallback = KeywordDecider()

        # Telemetry
        self._call_count = 0
        self._fallback_count = 0
        self._decision_stats: dict[str, dict[str, int]] = {}

        # Step 1: Pre-compute retrieval scores for all methods in scoped groups
        self._scores: dict[int, float] = {}
        self._group_scores: dict[str, dict[int, float]] = {}
        self._precompute_retrieval_scores(query, scoped_groups)

        # Step 2: Compute group budgets from score distribution
        self._group_budgets: dict[str, int] = {}
        self._compute_group_budgets(scoped_groups)

        # Step 3: Pre-compute batch root decisions
        self._root_decisions: dict[int, bool] = {}
        self._precompute_root_decisions(query, scoped_groups)

    # ------------------------------------------------------------------
    # Initialization steps
    # ------------------------------------------------------------------

    def _precompute_retrieval_scores(
        self, query: str, scoped_groups: list[str]
    ) -> None:
        """Run hybrid search per group and collect scores for all methods."""
        query_embedding = generate_embeddings([query])[0]

        for group in scoped_groups:
            results = search_by_method_group(
                client=self._client,
                query_embedding=query_embedding,
                method_group=group,
                query_text=query,
                top_k=TOP_K_PER_GROUP,
            )
            group_scores: dict[int, float] = {}
            for hit in results:
                nid = hit.get("nid")
                dist = hit.get("distance", 0.0)
                if nid is not None:
                    # Keep max score per nid (may appear in multiple chunks)
                    if nid not in group_scores or dist > group_scores[nid]:
                        group_scores[nid] = dist
                    if nid not in self._scores or dist > self._scores[nid]:
                        self._scores[nid] = dist

            self._group_scores[group] = group_scores
            logger.info(
                "Retrieval scores for %s: %d methods scored (top_k=%d)",
                group,
                len(group_scores),
                TOP_K_PER_GROUP,
            )

        logger.info(
            "Total retrieval scores: %d unique methods across %d groups",
            len(self._scores),
            len(scoped_groups),
        )

    def _compute_group_budgets(self, scoped_groups: list[str]) -> None:
        """Compute advisory method budgets per group from retrieval score distribution."""
        for group in scoped_groups:
            group_methods = get_methods_by_group(self._G, group)
            scores = [self._scores.get(nid, 0.0) for nid in group_methods]
            nonzero = [s for s in scores if s > 0.0]

            if nonzero and len(nonzero) >= 2:
                median = statistics.median(nonzero)
                above_median = sum(1 for s in nonzero if s >= median)
                self._group_budgets[group] = max(MIN_GROUP_BUDGET, above_median)
            else:
                # Fallback: allow up to half the group
                self._group_budgets[group] = max(
                    MIN_GROUP_BUDGET, len(group_methods) // 2
                )

            logger.debug(
                "Budget for %s: %d (of %d methods)",
                group,
                self._group_budgets[group],
                len(group_methods),
            )

    def _precompute_root_decisions(self, query: str, scoped_groups: list[str]) -> None:
        """Batch-evaluate all roots using retrieval scores + LLM ranking."""
        for group in scoped_groups:
            roots = get_root_methods(self._G, group)
            if not roots:
                continue

            # Build root info with retrieval scores
            root_entries = []
            for nid in roots:
                title = self._content.get_title(nid) or f"nid={nid}"
                content = self._content.get_what_is_it(nid)
                score = self._scores.get(nid, 0.0)
                root_entries.append((nid, title, content, score))

            budget = self._group_budgets.get(group, MIN_GROUP_BUDGET)

            # If few roots relative to budget, include all
            if len(root_entries) <= budget:
                for nid, _, _, _ in root_entries:
                    self._root_decisions[nid] = True
                continue

            # Batch LLM call to rank and select
            roots_text = "\n".join(
                f"- nid={nid}: {title} "
                f"[retrieval_score={score:.3f} ({_score_label(score)})]\n"
                f"  {content[:300]}"
                for nid, title, content, score in root_entries
            )

            messages = [
                {
                    "role": "system",
                    "content": (
                        "You are a methodology expert selecting which root methods are "
                        "relevant for a specific engagement. Return JSON: "
                        '{"selected_nids": [...]}\n'
                        "Retrieval scores indicate semantic relevance to the engagement "
                        "query from our methodology database. Higher scores = stronger match. "
                        "Methods not found in retrieval (score=0.000) are less likely to be "
                        "relevant but should not be automatically excluded if the description "
                        "clearly matches. Select only methods whose activities and outputs "
                        "are genuinely needed. Precision matters."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Engagement: {query}\n\n"
                        f"Method group: {group} "
                        f"(aim for approximately {budget} methods)\n\n"
                        f"Root methods:\n{roots_text}\n\n"
                        f"Which root methods are relevant for this engagement?"
                    ),
                },
            ]

            result = self._llm_call(messages)
            valid_nids = {nid for nid, _, _, _ in root_entries}

            if result and "selected_nids" in result:
                selected = {nid for nid in result["selected_nids"] if nid in valid_nids}
                for nid in valid_nids:
                    self._root_decisions[nid] = nid in selected
                self._track_decision("batch_root_eval", False)
            else:
                # Fallback: select roots with above-median retrieval score
                nonzero_scores = [s for _, _, _, s in root_entries if s > 0.0]
                threshold = statistics.median(nonzero_scores) if nonzero_scores else 0.0
                for nid, _, _, score in root_entries:
                    self._root_decisions[nid] = score >= threshold
                self._fallback_count += 1
                self._track_decision("batch_root_eval", True)

    # ------------------------------------------------------------------
    # ExpansionDecider protocol implementation
    # ------------------------------------------------------------------

    def scope_method_groups(self, query: str, groups: dict[str, int]) -> list[str]:
        """Phase 1: Group scoping (same as LLMDecider).

        Note: In Phase 8 evaluation, scoping is done by a separate LLMDecider BEFORE
        this decider is created (because scoped groups are needed for retrieval
        pre-computation). This method exists for protocol completeness and direct use.
        """
        group_lines = []
        for name, count in groups.items():
            desc = get_group_description(name)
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
                    'for a client engagement. Return JSON: {"selected_groups": [...]}\n'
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
                for mandatory in MANDATORY_GROUPS:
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
        """Phase 2b: Return pre-computed decision. Structurally needed roots auto-include."""
        if is_structurally_needed:
            return True
        # Use pre-computed batch decision
        return self._root_decisions.get(nid, False)

    def select_variant(
        self,
        query: str,
        base_nid: int,
        base_title: str,
        variant_options: list[tuple[int, str, str]],
    ) -> int:
        """Phase 3: Variant selection with retrieval scores to distinguish candidates."""
        valid_nids = {base_nid} | {v[0] for v in variant_options}
        variants_text = "\n".join(
            f"- nid={v_nid}: {v_title} "
            f"[retrieval_score={self._scores.get(v_nid, 0.0):.3f} "
            f"({_score_label(self._scores.get(v_nid, 0.0))})]\n"
            f"  {v_content[:300]}"
            for v_nid, v_title, v_content in variant_options
        )
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a methodology expert selecting the correct method variant for "
                    'a specific engagement context. Return JSON: {"selected_nid": <int>}\n'
                    f"Valid nids: base={base_nid} or one of the variants listed.\n"
                    "Retrieval scores indicate semantic relevance to the engagement query. "
                    "Higher scores suggest a stronger match to the engagement context. "
                    "Use scores as supporting evidence alongside the content descriptions."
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
        return self._fallback.select_variant(
            query, base_nid, base_title, variant_options
        )

    def select_deliverable_creator(
        self,
        query: str,
        deliverable_nid: int,
        deliverable_title: str,
        creator_options: list[tuple[int, str, str]],
    ) -> int:
        """Phase 3: Add retrieval scores to help distinguish between creators."""
        valid_nids = {c[0] for c in creator_options}
        creators_text = "\n".join(
            f"- nid={m_nid}: {m_title} "
            f"[retrieval_score={self._scores.get(m_nid, 0.0):.3f} "
            f"({_score_label(self._scores.get(m_nid, 0.0))})]\n"
            f"  {m_content[:300]}"
            for m_nid, m_title, m_content in creator_options
        )
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a methodology expert selecting which method should create a "
                    "shared deliverable for this engagement. "
                    'Return JSON: {"selected_nid": <int>}\n'
                    "Retrieval scores indicate semantic relevance to the engagement. "
                    "Prefer the creator with higher retrieval relevance when descriptions "
                    "are otherwise equivalent."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Engagement: {query}\n\n"
                    f"Deliverable: {deliverable_title} (nid={deliverable_nid})\n\n"
                    f"Candidate creator methods:\n{creators_text}\n\n"
                    f"Which method is the most appropriate creator?"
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
        """Phase 3: Evaluate with retrieval score as additional evidence."""
        score = self._scores.get(nid, 0.0)
        label = _score_label(score)

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a methodology expert evaluating whether a structurally "
                    "connected method is relevant for a specific engagement. "
                    'Return JSON: {"relevant": true/false}\n'
                    "Being reached via a dependency chain does not guarantee relevance. "
                    "The retrieval score indicates how semantically relevant this method "
                    "is to the engagement query based on our methodology database. "
                    "Use this as additional evidence, not as the sole criterion."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Engagement: {query}\n\n"
                    f"Method: {title} (nid={nid})\n"
                    f"Retrieval relevance: {score:.3f} ({label})\n"
                    f"Description: {content}\n"
                    f"Dependency context: {dependency_context}\n\n"
                    f"Is this method genuinely needed for this engagement?"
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
        """Phase 4: Cross-group resolution with retrieval scores."""
        if not pending_deps:
            return []

        deps_text = "\n".join(
            f"- nid={nid}: group={group}, needed for deliverables {d_nids} "
            f"[retrieval_score={self._scores.get(nid, 0.0):.3f} "
            f"({_score_label(self._scores.get(nid, 0.0))})]"
            for nid, group, d_nids in pending_deps
        )
        all_nids = {nid for nid, _, _ in pending_deps}

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a methodology expert deciding which cross-group dependencies "
                    "to include. These methods were reached because methods already in the "
                    'plan depend on their deliverables. Return JSON: {"include_nids": [...]}\n'
                    "Structural dependency does not guarantee relevance. Retrieval scores "
                    "indicate semantic relevance — methods with low or zero retrieval scores "
                    "in a cross-group context are less likely to be needed. Include only "
                    "methods whose activities are genuinely needed."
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
        """Phase 5: Batch evaluation with retrieval scores — high-scoring unreached methods
        are especially interesting gaps."""
        if not gap_methods:
            return []

        gaps_text = "\n".join(
            f"- nid={nid}: {title} "
            f"[retrieval_score={self._scores.get(nid, 0.0):.3f} "
            f"({_score_label(self._scores.get(nid, 0.0))})]\n"
            f"  {content[:300]}"
            for nid, title, content in gap_methods
        )
        all_nids = {nid for nid, _, _ in gap_methods}

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a methodology expert evaluating unreached methods. These "
                    "methods were not reached by dependency expansion. "
                    'Return JSON: {"include_nids": [...]}\n'
                    "Most unreached methods are correctly unreached. However, methods with "
                    "HIGH retrieval scores that weren't reached by expansion are especially "
                    "worth considering — they may be independently needed (e.g., governance "
                    "or compliance activities). Methods with zero retrieval scores are very "
                    "unlikely to be needed. When in doubt, exclude."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Engagement: {query}\n\n"
                    f"Unreached methods:\n{gaps_text}\n\n"
                    f"Which of these methods are independently needed?"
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

    # ------------------------------------------------------------------
    # LLM call and telemetry
    # ------------------------------------------------------------------

    def _llm_call(self, messages: list[dict[str, str]]) -> dict | None:
        """Call complete_json with tracking. Returns None on failure.

        Note: does NOT increment fallback_count on failure — callers handle that
        to avoid double-counting.
        """
        self._call_count += 1
        try:
            return complete_json(
                messages=messages,
                model=self._model,
                temperature=self._temperature,
                max_tokens=self._max_tokens,
            )
        except Exception:
            logger.warning(
                "LLM call failed (call #%d), using fallback", self._call_count
            )
            return None

    def _track_decision(self, decision_type: str, used_fallback: bool) -> None:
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
            "total_methods_scored": len(self._scores),
            "group_budgets": dict(self._group_budgets),
            "roots_precomputed": len(self._root_decisions),
            "roots_accepted": sum(1 for v in self._root_decisions.values() if v),
            "roots_rejected": sum(1 for v in self._root_decisions.values() if not v),
            "by_decision_type": dict(self._decision_stats),
        }

    @property
    def retrieval_scores(self) -> dict[int, float]:
        """Expose pre-computed retrieval scores for analysis."""
        return dict(self._scores)

    @property
    def group_scores(self) -> dict[str, dict[int, float]]:
        """Expose per-group retrieval scores for analysis."""
        return dict(self._group_scores)


class CalibratedDecider:
    """ExpansionDecider with statistics-based budgets and hard caps.

    Fixes three compounding problems from RetrievalEnrichedDecider:
    1. Group scoping too narrow — recall-biased prompt with inclusion rates
    2. Per-group budgets inflated — uses cross-SA median/p75 instead of score distribution
    3. Root acceptance cascades — hard caps on roots per group + total plan budget

    Reuses retrieval score precomputation for LLM evidence but replaces budget
    computation, root acceptance, and BFS gating logic.
    """

    def __init__(
        self,
        milvus_client: MilvusClient,
        content_store: ContentStore,
        query: str,
        scoped_groups: list[str],
        graph,
        model: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> None:
        self._client = milvus_client
        self._content = content_store
        self._query = query
        self._G = graph
        self._model = model
        self._temperature = temperature
        self._max_tokens = max_tokens
        self._fallback = KeywordDecider()

        # Telemetry
        self._call_count = 0
        self._fallback_count = 0
        self._decision_stats: dict[str, dict[str, int]] = {}

        # Compute cross-SA priors
        self._priors = compute_group_priors(graph)

        # Budgets
        self._group_budgets: dict[str, int] = {}
        self._root_budgets: dict[str, int] = {}
        self._group_method_counts: dict[str, int] = {}
        self._budget_capped: int = 0

        # Step 1: Pre-compute retrieval scores (reuse from RetrievalEnrichedDecider)
        self._scores: dict[int, float] = {}
        self._group_scores: dict[str, dict[int, float]] = {}
        self._precompute_retrieval_scores(query, scoped_groups)

        # Step 2: Compute statistics-based budgets
        self._compute_group_budgets(scoped_groups)

        # Step 3: Pre-compute batch root decisions with hard caps
        self._root_decisions: dict[int, bool] = {}
        self._precompute_root_decisions(query, scoped_groups)

    # ------------------------------------------------------------------
    # Initialization steps
    # ------------------------------------------------------------------

    def _precompute_retrieval_scores(
        self, query: str, scoped_groups: list[str]
    ) -> None:
        """Run hybrid search per group and collect scores for all methods."""
        query_embedding = generate_embeddings([query])[0]

        for group in scoped_groups:
            results = search_by_method_group(
                client=self._client,
                query_embedding=query_embedding,
                method_group=group,
                query_text=query,
                top_k=TOP_K_PER_GROUP,
            )
            group_scores: dict[int, float] = {}
            for hit in results:
                nid = hit.get("nid")
                dist = hit.get("distance", 0.0)
                if nid is not None:
                    if nid not in group_scores or dist > group_scores[nid]:
                        group_scores[nid] = dist
                    if nid not in self._scores or dist > self._scores[nid]:
                        self._scores[nid] = dist

            self._group_scores[group] = group_scores
            logger.info(
                "Retrieval scores for %s: %d methods scored (top_k=%d)",
                group,
                len(group_scores),
                TOP_K_PER_GROUP,
            )

        logger.info(
            "Total retrieval scores: %d unique methods across %d groups",
            len(self._scores),
            len(scoped_groups),
        )

    def _compute_group_budgets(self, scoped_groups: list[str]) -> None:
        """Compute statistics-based budgets from cross-SA priors."""
        for group in scoped_groups:
            prior = self._priors.get(group, {})
            self._root_budgets[group] = max(
                MIN_GROUP_BUDGET, prior.get("median", MIN_GROUP_BUDGET)
            )
            self._group_budgets[group] = max(
                MIN_GROUP_BUDGET, prior.get("p75", MIN_GROUP_BUDGET)
            )
            logger.debug(
                "Budget for %s: root=%d, total=%d (prior median=%s, p75=%s)",
                group,
                self._root_budgets[group],
                self._group_budgets[group],
                prior.get("median", "n/a"),
                prior.get("p75", "n/a"),
            )

    def _precompute_root_decisions(self, query: str, scoped_groups: list[str]) -> None:
        """Batch-evaluate roots with hard cap enforcement per group."""
        for group in scoped_groups:
            roots = get_root_methods(self._G, group)
            if not roots:
                continue

            # Build root info with retrieval scores
            root_entries = []
            for nid in roots:
                title = self._content.get_title(nid) or f"nid={nid}"
                content = self._content.get_what_is_it(nid)
                score = self._scores.get(nid, 0.0)
                root_entries.append((nid, title, content, score))

            budget = self._root_budgets.get(group, MIN_GROUP_BUDGET)

            # Always run LLM evaluation — no auto-accept shortcut
            roots_text = "\n".join(
                f"- nid={nid}: {title} "
                f"[retrieval_score={score:.3f} ({_score_label(score)})]\n"
                f"  {content[:300]}"
                for nid, title, content, score in root_entries
            )

            messages = [
                {
                    "role": "system",
                    "content": (
                        "You are a methodology expert selecting which root methods are "
                        "relevant for a specific engagement. Return JSON: "
                        '{"selected_nids": [...]}\n'
                        "Retrieval scores indicate semantic relevance to the engagement "
                        "query from our methodology database. Higher scores = stronger match. "
                        "Methods not found in retrieval (score=0.000) are less likely to be "
                        "relevant but should not be automatically excluded if the description "
                        "clearly matches.\n"
                        "Precision matters — each selected root will be expanded via "
                        "dependency chains, adding further methods downstream."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Engagement: {query}\n\n"
                        f"Method group: {group}\n"
                        f"Select at most {budget} methods. If fewer are clearly "
                        f"relevant, select fewer.\n\n"
                        f"Root methods ({len(root_entries)} candidates):\n{roots_text}\n\n"
                        f"Which root methods are relevant for this engagement?"
                    ),
                },
            ]

            result = self._llm_call(messages)
            valid_nids = {nid for nid, _, _, _ in root_entries}

            if result and "selected_nids" in result:
                selected = [nid for nid in result["selected_nids"] if nid in valid_nids]

                # Hard cap: if LLM returned more than budget, rank by retrieval score
                if len(selected) > budget:
                    logger.info(
                        "Root cap enforced for %s: LLM selected %d, budget=%d",
                        group,
                        len(selected),
                        budget,
                    )
                    selected.sort(key=lambda n: self._scores.get(n, 0.0), reverse=True)
                    selected = selected[:budget]

                selected_set = set(selected)
                for nid in valid_nids:
                    self._root_decisions[nid] = nid in selected_set
                self._track_decision("batch_root_eval", False)
            else:
                # Fallback: select roots with above-median retrieval score, capped
                nonzero_scores = [s for _, _, _, s in root_entries if s > 0.0]
                threshold = statistics.median(nonzero_scores) if nonzero_scores else 0.0
                candidates = [
                    (nid, score) for nid, _, _, score in root_entries if score >= threshold
                ]
                candidates.sort(key=lambda x: x[1], reverse=True)
                candidates = candidates[:budget]
                selected_set = {nid for nid, _ in candidates}
                for nid, _, _, _ in root_entries:
                    self._root_decisions[nid] = nid in selected_set
                self._fallback_count += 1
                self._track_decision("batch_root_eval", True)

        # Seed group method counts from accepted roots
        for nid, accepted in self._root_decisions.items():
            if accepted:
                group = get_method_group_for_nid(self._G, nid)
                if group:
                    self._group_method_counts[group] = (
                        self._group_method_counts.get(group, 0) + 1
                    )

    # ------------------------------------------------------------------
    # ExpansionDecider protocol implementation
    # ------------------------------------------------------------------

    def scope_method_groups(self, query: str, groups: dict[str, int]) -> list[str]:
        """Phase 1: Recall-biased group scoping with calibrated context."""
        group_lines = []
        for name, count in groups.items():
            prior = self._priors.get(name, {})
            median_used = prior.get("median", "?")
            inclusion_rate = prior.get("inclusion_rate", 0.0)
            pct = int(inclusion_rate * 100)
            desc = get_group_description(name)
            line = f"- **{name}** ({count} methods, ~{median_used} used per engagement"
            line += f", appears in {pct}% of plans)"
            if desc:
                line += f": {desc}"
            group_lines.append(line)
        group_list = "\n".join(group_lines)

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a methodology expert selecting which method groups are relevant "
                    'for a client engagement. Return JSON: {"selected_groups": [...]}\n'
                    "Select all method groups whose methods could plausibly be needed for "
                    "this engagement. It is better to include a group that might be needed "
                    "than to miss one that is required. Each group contributes a controlled, "
                    "small number of methods (shown below). The cost of including an "
                    "unnecessary group is low (3-7 extra methods); the cost of excluding a "
                    "necessary group is losing those methods entirely."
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
                for mandatory in MANDATORY_GROUPS:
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
        """Phase 2b: Return pre-computed decision. Structurally needed roots auto-include."""
        if is_structurally_needed:
            return True
        return self._root_decisions.get(nid, False)

    def select_variant(
        self,
        query: str,
        base_nid: int,
        base_title: str,
        variant_options: list[tuple[int, str, str]],
    ) -> int:
        """Phase 3: Variant selection with retrieval scores."""
        valid_nids = {base_nid} | {v[0] for v in variant_options}
        variants_text = "\n".join(
            f"- nid={v_nid}: {v_title} "
            f"[retrieval_score={self._scores.get(v_nid, 0.0):.3f} "
            f"({_score_label(self._scores.get(v_nid, 0.0))})]\n"
            f"  {v_content[:300]}"
            for v_nid, v_title, v_content in variant_options
        )
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a methodology expert selecting the correct method variant for "
                    'a specific engagement context. Return JSON: {"selected_nid": <int>}\n'
                    f"Valid nids: base={base_nid} or one of the variants listed.\n"
                    "Retrieval scores indicate semantic relevance to the engagement query. "
                    "Higher scores suggest a stronger match to the engagement context. "
                    "Use scores as supporting evidence alongside the content descriptions."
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
        return self._fallback.select_variant(
            query, base_nid, base_title, variant_options
        )

    def select_deliverable_creator(
        self,
        query: str,
        deliverable_nid: int,
        deliverable_title: str,
        creator_options: list[tuple[int, str, str]],
    ) -> int:
        """Phase 3: Creator selection with retrieval scores."""
        valid_nids = {c[0] for c in creator_options}
        creators_text = "\n".join(
            f"- nid={m_nid}: {m_title} "
            f"[retrieval_score={self._scores.get(m_nid, 0.0):.3f} "
            f"({_score_label(self._scores.get(m_nid, 0.0))})]\n"
            f"  {m_content[:300]}"
            for m_nid, m_title, m_content in creator_options
        )
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a methodology expert selecting which method should create a "
                    "shared deliverable for this engagement. "
                    'Return JSON: {"selected_nid": <int>}\n'
                    "Retrieval scores indicate semantic relevance to the engagement. "
                    "Prefer the creator with higher retrieval relevance when descriptions "
                    "are otherwise equivalent."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Engagement: {query}\n\n"
                    f"Deliverable: {deliverable_title} (nid={deliverable_nid})\n\n"
                    f"Candidate creator methods:\n{creators_text}\n\n"
                    f"Which method is the most appropriate creator?"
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
        """Phase 3: Budget-aware BFS evaluation."""
        group = get_method_group_for_nid(self._G, nid)
        current = self._group_method_counts.get(group, 0)
        budget = self._group_budgets.get(group, MIN_GROUP_BUDGET)

        # Hard budget check — skip LLM call entirely
        if current >= budget:
            self._budget_capped += 1
            return False

        # Total plan budget check
        total = sum(self._group_method_counts.values())
        if total >= TOTAL_PLAN_BUDGET:
            self._budget_capped += 1
            return False

        # Normal LLM evaluation with retrieval score
        score = self._scores.get(nid, 0.0)
        label = _score_label(score)

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a methodology expert evaluating whether a structurally "
                    "connected method is relevant for a specific engagement. "
                    'Return JSON: {"relevant": true/false}\n'
                    "Being reached via a dependency chain does not guarantee relevance. "
                    "The retrieval score indicates how semantically relevant this method "
                    "is to the engagement query based on our methodology database. "
                    "Use this as additional evidence, not as the sole criterion."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Engagement: {query}\n\n"
                    f"Method: {title} (nid={nid})\n"
                    f"Retrieval relevance: {score:.3f} ({label})\n"
                    f"Description: {content}\n"
                    f"Dependency context: {dependency_context}\n\n"
                    f"Is this method genuinely needed for this engagement?"
                ),
            },
        ]
        result = self._llm_call(messages)
        if result and "relevant" in result:
            self._track_decision("evaluate_method", False)
            is_relevant = bool(result["relevant"])
            if is_relevant and group:
                self._group_method_counts[group] = current + 1
            return is_relevant

        self._fallback_count += 1
        self._track_decision("evaluate_method", True)
        is_relevant = self._fallback.evaluate_method_relevance(
            query, nid, title, content, dependency_context
        )
        if is_relevant and group:
            self._group_method_counts[group] = current + 1
        return is_relevant

    def resolve_cross_group_deps(
        self,
        query: str,
        pending_deps: list[tuple[int, str, list[int]]],
    ) -> list[int]:
        """Phase 4: Cross-group resolution with retrieval scores."""
        if not pending_deps:
            return []

        deps_text = "\n".join(
            f"- nid={nid}: group={group}, needed for deliverables {d_nids} "
            f"[retrieval_score={self._scores.get(nid, 0.0):.3f} "
            f"({_score_label(self._scores.get(nid, 0.0))})]"
            for nid, group, d_nids in pending_deps
        )
        all_nids = {nid for nid, _, _ in pending_deps}

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a methodology expert deciding which cross-group dependencies "
                    "to include. These methods were reached because methods already in the "
                    'plan depend on their deliverables. Return JSON: {"include_nids": [...]}\n'
                    "Structural dependency does not guarantee relevance. Retrieval scores "
                    "indicate semantic relevance — methods with low or zero retrieval scores "
                    "in a cross-group context are less likely to be needed. Include only "
                    "methods whose activities are genuinely needed."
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
            # Apply default budgets for newly appearing groups
            for nid, group, _ in pending_deps:
                if nid in selected and group not in self._group_budgets:
                    self._group_budgets[group] = MIN_GROUP_BUDGET
                    self._root_budgets[group] = MIN_GROUP_BUDGET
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
        """Phase 5: Budget-filtered gap evaluation."""
        if not gap_methods:
            return []

        # Pre-filter: exclude methods from groups already at budget
        filtered = []
        for nid, title, content in gap_methods:
            group = get_method_group_for_nid(self._G, nid)
            if self._group_method_counts.get(group, 0) < self._group_budgets.get(
                group, MIN_GROUP_BUDGET
            ):
                filtered.append((nid, title, content))

        if not filtered:
            return []

        gaps_text = "\n".join(
            f"- nid={nid}: {title} "
            f"[retrieval_score={self._scores.get(nid, 0.0):.3f} "
            f"({_score_label(self._scores.get(nid, 0.0))})]\n"
            f"  {content[:300]}"
            for nid, title, content in filtered
        )
        all_nids = {nid for nid, _, _ in filtered}

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a methodology expert evaluating unreached methods. These "
                    "methods were not reached by dependency expansion. "
                    'Return JSON: {"include_nids": [...]}\n'
                    "Most unreached methods are correctly unreached. However, methods with "
                    "HIGH retrieval scores that weren't reached by expansion are especially "
                    "worth considering — they may be independently needed (e.g., governance "
                    "or compliance activities). Methods with zero retrieval scores are very "
                    "unlikely to be needed. When in doubt, exclude."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Engagement: {query}\n\n"
                    f"Unreached methods:\n{gaps_text}\n\n"
                    f"Which of these methods are independently needed?"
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

    # ------------------------------------------------------------------
    # LLM call and telemetry
    # ------------------------------------------------------------------

    def _llm_call(self, messages: list[dict[str, str]]) -> dict | None:
        """Call complete_json with tracking."""
        self._call_count += 1
        try:
            return complete_json(
                messages=messages,
                model=self._model,
                temperature=self._temperature,
                max_tokens=self._max_tokens,
            )
        except Exception:
            logger.warning(
                "LLM call failed (call #%d), using fallback", self._call_count
            )
            return None

    def _track_decision(self, decision_type: str, used_fallback: bool) -> None:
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
            "total_methods_scored": len(self._scores),
            "group_budgets": dict(self._group_budgets),
            "root_budgets": dict(self._root_budgets),
            "group_method_counts": dict(self._group_method_counts),
            "budget_capped_decisions": self._budget_capped,
            "roots_precomputed": len(self._root_decisions),
            "roots_accepted": sum(1 for v in self._root_decisions.values() if v),
            "roots_rejected": sum(1 for v in self._root_decisions.values() if not v),
            "by_decision_type": dict(self._decision_stats),
        }

    @property
    def retrieval_scores(self) -> dict[int, float]:
        """Expose pre-computed retrieval scores for analysis."""
        return dict(self._scores)

    @property
    def group_scores(self) -> dict[str, dict[int, float]]:
        """Expose per-group retrieval scores for analysis."""
        return dict(self._group_scores)

    @property
    def priors(self) -> dict[str, dict]:
        """Expose computed group priors for analysis."""
        return dict(self._priors)
