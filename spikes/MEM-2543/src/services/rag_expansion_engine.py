"""RAG-first expansion engine: retrieval-seeded discovery with graph completion.

Replaces graph-BFS with Milvus retrieval as the primary discovery mechanism,
using the dependency graph only for structural completion (backward traversal).
"""

import logging
from dataclasses import dataclass, field

import networkx as nx
from pymilvus import MilvusClient

from src.configuration.config import COLLECTION_METHODS
from src.schema.models import ExpansionResult, ExpansionStep
from src.services.content_store import ContentStore
from src.services.embedding_service import generate_embeddings
from src.services.graph_service import (
    get_all_method_groups,
    get_deliverable_producers,
    get_method_creates,
    get_method_group_for_nid,
    get_method_groups_for_nid,
    get_method_requires,
    get_methods_by_group,
    get_variants,
    is_cross_cutting,
)
from src.services.group_descriptions import get_group_description
from src.services.llm_service import complete_json
from src.services.retrieval_service import hybrid_search

logger = logging.getLogger(__name__)

MANDATORY_GROUPS = [
    "Engagement Management",
    "Quality & Success Management",
]


@dataclass
class RAGExpansionOutput:
    """Wrapper around ExpansionResult with RAG-specific traceability."""

    result: ExpansionResult
    raw_query: str
    hyde_query: str | None = None
    retrieval_hits: dict[int, float] = field(default_factory=dict)
    top_n_used: int = 30
    provenance: dict[int, str] = field(default_factory=dict)
    llm_calls_made: int = 0
    variant_decisions: list[dict] = field(default_factory=list)
    scoped_groups: list[str] = field(default_factory=list)


class RAGExpansionEngine:
    """RAG-first expansion: retrieval discovery -> graph completion -> pruning."""

    def __init__(
        self,
        G: nx.MultiDiGraph,
        content_store: ContentStore,
        milvus_client: MilvusClient,
        top_n: int = 30,
        max_completion_hops: int = 3,
        use_hyde: bool = False,
        skip_retrieval: bool = False,
    ) -> None:
        self._G = G
        self._store = content_store
        self._client = milvus_client
        self._top_n = top_n
        self._max_hops = max_completion_hops
        self._use_hyde = use_hyde
        self._skip_retrieval = skip_retrieval
        self._llm_calls = 0

    def run(self, query: str) -> RAGExpansionOutput:
        """Execute the full RAG expansion pipeline."""
        self._llm_calls = 0

        # Phase 0: Method group scoping
        scoped_groups = self._scope_groups(query)

        # Phase 1: Method discovery (retrieval or title selection)
        raw_query = query
        hyde_query = None

        if self._skip_retrieval:
            # Title-selection mode: LLM picks seed methods from titles
            retrieval_hits = {}
            selected = self._select_from_titles(query, scoped_groups)
            method_set = dict(selected)
            provenance: dict[int, str] = dict(selected)
        else:
            if self._use_hyde:
                from src.services.query_transform import generate_method_hypotheticals

                hypotheticals = generate_method_hypotheticals(query)
                if hypotheticals:
                    hyde_query = hypotheticals

            retrieval_hits, retrieval_nids = self._discover_methods(
                query_text=query,
                hyde_text=hyde_query,
                scoped_groups=scoped_groups,
            )
            method_set = dict(retrieval_nids)
            provenance: dict[int, str] = {nid: "retrieval" for nid in retrieval_nids}

        self._complete_dependencies(method_set, provenance)

        # Phase 2b: Mandatory groups
        self._add_mandatory_methods(method_set, provenance)

        # Phase 2c: Variant resolution
        variant_decisions = self._resolve_variants(
            method_set, provenance, query, retrieval_hits, scoped_groups
        )

        # Phase 2d: Shared deliverable resolution
        self._resolve_shared_deliverables(method_set, provenance, retrieval_hits)

        # Phase 3: Pruning
        self._prune(method_set, provenance)

        # Phase 3b: Post-prune dependency completeness check
        dep_completeness = self._post_prune_dependency_check(method_set)
        if dep_completeness < 0.7:
            logger.warning(
                "Post-prune dependency completeness %.3f is below 0.7 — "
                "pruning may have removed prerequisite methods",
                dep_completeness,
            )

        # Phase 4: Build result
        result = self._build_result(query, method_set, provenance)

        return RAGExpansionOutput(
            result=result,
            raw_query=raw_query,
            hyde_query=hyde_query,
            retrieval_hits=retrieval_hits,
            top_n_used=self._top_n,
            provenance=provenance,
            llm_calls_made=self._llm_calls,
            variant_decisions=variant_decisions,
            scoped_groups=scoped_groups,
        )

    # ------------------------------------------------------------------
    # Phase 0: Method group scoping
    # ------------------------------------------------------------------

    def _scope_groups(self, query: str) -> list[str]:
        """Select relevant method groups using LLM with group descriptions."""
        self._llm_calls += 1

        groups = get_all_method_groups(self._G)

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

        try:
            result = complete_json(messages=messages, temperature=0.0, max_tokens=2048)
            selected = [g for g in result.get("selected_groups", []) if g in groups]
            if selected:
                # Enforce mandatory groups
                for mandatory in MANDATORY_GROUPS:
                    if mandatory in groups and mandatory not in selected:
                        selected.append(mandatory)
                logger.info(
                    "Group scoping: selected %d of %d groups: %s",
                    len(selected),
                    len(groups),
                    selected,
                )
                return selected
        except Exception:
            logger.warning("LLM group scoping failed, using all groups")

        # Fallback: all groups
        return list(groups.keys())

    # ------------------------------------------------------------------
    # Phase 1: Retrieval discovery
    # ------------------------------------------------------------------

    def _discover_methods(
        self,
        query_text: str,
        hyde_text: str | None = None,
        scoped_groups: list[str] | None = None,
    ) -> tuple[dict[int, float], dict[int, str]]:
        """Phase 1: Retrieve methods from Milvus using top-N acceptance.

        Args:
            query_text: Original query (used for BM25 and as fallback for dense).
            hyde_text: Optional HyDE hypotheticals to concat with query for dense.
            scoped_groups: Optional list of method groups to filter search.

        Returns:
            (all_hits: {nid: max_score}, accepted: {nid: source_tag})
        """
        # Build dense embedding: original query + hypotheticals if available
        if hyde_text:
            dense_text = f"{query_text}\n{hyde_text}"
        else:
            dense_text = query_text

        embeddings = generate_embeddings([dense_text])
        query_embedding = embeddings[0]

        # Build filter expression with group scoping
        filter_parts = ['section_type == "what_is_it"', 'bundle == "method"']
        if scoped_groups:
            group_clauses = " or ".join(
                f'method_group == "{g}"' for g in scoped_groups
            )
            filter_parts.append(f"({group_clauses})")
        filter_expr = " and ".join(filter_parts)

        results = hybrid_search(
            client=self._client,
            query_embedding=query_embedding,
            query_text=query_text,  # BM25 uses original query (preserves domain terms)
            collection=COLLECTION_METHODS,
            top_k=200,
            filter_expr=filter_expr,
        )

        # Deduplicate by NID: take max score per method
        all_hits: dict[int, float] = {}
        for hit in results:
            nid = hit["nid"]
            score = hit.get("distance", 0.0)
            if nid not in all_hits or score > all_hits[nid]:
                all_hits[nid] = score

        # Top-N acceptance: rank-based, not score-based
        sorted_hits = sorted(all_hits.items(), key=lambda x: x[1], reverse=True)
        accepted = {nid: "retrieval" for nid, _ in sorted_hits[: self._top_n]}

        logger.info(
            "Retrieval discovery: %d raw hits, %d unique methods, top-%d accepted %d",
            len(results),
            len(all_hits),
            self._top_n,
            len(accepted),
        )

        return all_hits, accepted

    # ------------------------------------------------------------------
    # Phase 1b: Title-based selection (skip_retrieval mode)
    # ------------------------------------------------------------------

    def _select_from_titles(
        self, query: str, scoped_groups: list[str]
    ) -> dict[int, str]:
        """LLM selects seed methods from titles within scoped groups."""
        self._llm_calls += 1

        candidates: list[tuple[int, str, str]] = []
        for group in scoped_groups:
            for nid in get_methods_by_group(self._G, group):
                title = self._store.get_title(nid)
                if title:
                    candidates.append((nid, title, group))

        if not candidates:
            logger.warning("No candidates found in scoped groups for title selection")
            return {}

        method_list = "\n".join(
            f"  {nid}: {title} [{group}]" for nid, title, group in candidates
        )

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a methodology expert selecting methods for a client engagement. "
                    f'Return JSON: {{"selected_nids": [...]}} with exactly {self._top_n} '
                    "method nids most relevant to this engagement.\n"
                    "Select methods that are directly relevant — not tangentially related. "
                    "Precision matters more than coverage."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Engagement: {query}\n\n"
                    f"Available methods ({len(candidates)} total):\n{method_list}\n\n"
                    f"Select exactly {self._top_n} most relevant methods."
                ),
            },
        ]

        try:
            result = complete_json(messages=messages, temperature=0.0, max_tokens=2048)
            selected_nids = result.get("selected_nids", [])
            valid_nids = {nid for nid, _, _ in candidates}
            selected = {
                nid: "title_selection"
                for nid in selected_nids
                if nid in valid_nids
            }
            logger.info(
                "Title selection: %d candidates, %d selected (%d valid)",
                len(candidates),
                len(selected_nids),
                len(selected),
            )
            return selected
        except Exception:
            logger.warning("LLM title selection failed, selecting first %d", self._top_n)
            return {
                nid: "title_selection"
                for nid, _, _ in candidates[: self._top_n]
            }

    # ------------------------------------------------------------------
    # Phase 2: Graph completion
    # ------------------------------------------------------------------

    def _complete_dependencies(
        self,
        method_set: dict[int, str],
        provenance: dict[int, str],
    ) -> int:
        """Phase 2: Backward graph completion — add prerequisite producers.

        Only follows backward edges (requires_input -> produced_by).
        """
        added_total = 0
        frontier = set(method_set.keys())

        for hop in range(self._max_hops):
            new_methods: set[int] = set()
            for nid in frontier:
                required = get_method_requires(self._G, nid)
                for d_nid, _ in required:
                    producers = get_deliverable_producers(self._G, d_nid)
                    for producer in producers:
                        if producer not in method_set:
                            method_set[producer] = "graph_completion"
                            provenance[producer] = "graph_completion"
                            new_methods.add(producer)

            if not new_methods:
                break

            added_total += len(new_methods)
            frontier = new_methods
            logger.info(
                "Graph completion hop %d: added %d methods", hop + 1, len(new_methods)
            )

        logger.info("Graph completion total: %d methods added", added_total)
        return added_total

    def _add_mandatory_methods(
        self,
        method_set: dict[int, str],
        provenance: dict[int, str],
    ) -> int:
        """Phase 2b: Add cross-cutting methods from mandatory groups."""
        added = 0
        for group in MANDATORY_GROUPS:
            group_methods = get_methods_by_group(self._G, group)
            for nid in group_methods:
                if is_cross_cutting(self._G, nid) and nid not in method_set:
                    method_set[nid] = "mandatory"
                    provenance[nid] = "mandatory"
                    added += 1

        logger.info("Mandatory groups: added %d cross-cutting methods", added)
        return added

    # ------------------------------------------------------------------
    # Phase 2c: Variant resolution
    # ------------------------------------------------------------------

    def _resolve_variants(
        self,
        method_set: dict[int, str],
        provenance: dict[int, str],
        query_text: str,
        retrieval_hits: dict[int, float],
        scoped_groups: list[str] | None = None,
    ) -> list[dict]:
        """Phase 2c: Replace base methods with appropriate variants.

        Always uses LLM selection when 2+ variant candidates exist.
        """
        decisions: list[dict] = []
        bases_to_remove: list[int] = []
        variants_to_add: list[tuple[int, str]] = []

        for nid in list(method_set.keys()):
            variants = get_variants(self._G, nid)
            if not variants:
                continue

            # Check if any variant is already in the set
            variants_in_set = [v for v in variants if v in method_set]
            if variants_in_set:
                # Variant already retrieved — remove the base
                bases_to_remove.append(nid)
                decisions.append(
                    {
                        "base_nid": nid,
                        "action": "base_replaced_by_retrieved_variant",
                        "selected_variant": variants_in_set[0],
                        "method": "already_in_set",
                    }
                )
                continue

            # Always use LLM for variant selection with 2+ candidates
            if len(variants) >= 2:
                selected = self._llm_select_variant(
                    query_text, nid, variants, scoped_groups
                )
                decisions.append(
                    {
                        "base_nid": nid,
                        "action": "llm_selection",
                        "selected_variant": selected,
                        "candidate_count": len(variants),
                    }
                )
                bases_to_remove.append(nid)
                variants_to_add.append((selected, "variant_resolution"))
            elif len(variants) == 1:
                # Single variant — use it directly
                selected = variants[0]
                bases_to_remove.append(nid)
                variants_to_add.append((selected, "variant_resolution"))
                decisions.append(
                    {
                        "base_nid": nid,
                        "action": "single_variant",
                        "selected_variant": selected,
                    }
                )
            else:
                # No variants found in targeted search — try Milvus
                variant_nid_list = ", ".join(str(v) for v in variants)
                filter_expr = (
                    f"nid in [{variant_nid_list}] "
                    f'and section_type == "what_is_it" and bundle == "method"'
                )
                embeddings = generate_embeddings([query_text])
                search_results = hybrid_search(
                    client=self._client,
                    query_embedding=embeddings[0],
                    query_text=query_text,
                    collection=COLLECTION_METHODS,
                    top_k=len(variants),
                    filter_expr=filter_expr,
                )

                if search_results:
                    variant_search_scores: dict[int, float] = {}
                    for hit in search_results:
                        v_nid = hit["nid"]
                        v_score = hit.get("distance", 0.0)
                        if (
                            v_nid not in variant_search_scores
                            or v_score > variant_search_scores[v_nid]
                        ):
                            variant_search_scores[v_nid] = v_score

                    sorted_vs = sorted(
                        variant_search_scores.items(), key=lambda x: x[1], reverse=True
                    )
                    selected = sorted_vs[0][0]
                    bases_to_remove.append(nid)
                    variants_to_add.append((selected, "variant_resolution"))
                    decisions.append(
                        {
                            "base_nid": nid,
                            "action": "targeted_search",
                            "selected_variant": selected,
                            "score": sorted_vs[0][1],
                        }
                    )
                else:
                    decisions.append(
                        {
                            "base_nid": nid,
                            "action": "kept_base",
                            "reason": "no_variant_results",
                        }
                    )

        # Apply changes
        for nid in bases_to_remove:
            if nid in method_set:
                del method_set[nid]
                if nid in provenance:
                    del provenance[nid]

        for nid, source in variants_to_add:
            method_set[nid] = source
            provenance[nid] = source

        logger.info(
            "Variant resolution: %d bases replaced, %d LLM calls",
            len(bases_to_remove),
            sum(1 for d in decisions if d["action"] == "llm_selection"),
        )
        return decisions

    def _llm_select_variant(
        self,
        query: str,
        base_nid: int,
        variants: list[int],
        scoped_groups: list[str] | None = None,
    ) -> int:
        """Use LLM to select the best variant for this engagement context."""
        self._llm_calls += 1

        base_title = self._store.get_title(base_nid)
        options = []
        for v_nid in variants:
            title = self._store.get_title(v_nid)
            what_is = self._store.get_what_is_it(v_nid)
            method_group = get_method_group_for_nid(self._G, v_nid)
            options.append(
                {
                    "nid": v_nid,
                    "title": title,
                    "method_group": method_group,
                    "description": what_is or "",
                }
            )

        # Build context about scoped groups for preference signal
        group_hint = ""
        if scoped_groups:
            group_hint = (
                f"\n\nPreferred method groups for this engagement: "
                f"{', '.join(scoped_groups)}. "
                f"Prefer variants whose method group matches one of these."
            )

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a methodology expert. Select the most appropriate "
                    "variant for the given engagement context. Return JSON with "
                    'a single field "selected_nid" containing the nid of the best variant.\n\n'
                    "Pay close attention to technology-specific keywords in the engagement "
                    "description (e.g., 'SAP' -> SAP variant, 'Salesforce' -> Salesforce "
                    "variant, 'cloud migration' -> cloud/rehosting variant)."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Engagement: {query}\n\n"
                    f"Base method: {base_title}\n\n"
                    f"Variant options:\n"
                    + "\n".join(
                        f"- nid={o['nid']}: {o['title']} (group: {o['method_group']})\n"
                        f"  {o['description']}"
                        for o in options
                    )
                    + group_hint
                ),
            },
        ]

        try:
            result = complete_json(messages=messages, temperature=0.0, max_tokens=100)
            selected = result.get("selected_nid")
            valid_nids = set(variants)
            if selected in valid_nids:
                return selected
        except Exception:
            logger.warning("LLM variant selection failed for base %d", base_nid)

        # Fallback: prefer variant in scoped group, else first variant
        if scoped_groups:
            for v_nid in variants:
                v_groups = get_method_groups_for_nid(self._G, v_nid)
                if any(g in scoped_groups for g in v_groups):
                    return v_nid
        return variants[0]

    # ------------------------------------------------------------------
    # Phase 2d: Shared deliverable resolution
    # ------------------------------------------------------------------

    def _resolve_shared_deliverables(
        self,
        method_set: dict[int, str],
        provenance: dict[int, str],
        retrieval_hits: dict[int, float],
    ) -> None:
        """Phase 2d: Ensure required deliverables have a producer in the set."""
        all_nids = set(method_set.keys())
        created_deliverables: set[int] = set()
        for nid in all_nids:
            created_deliverables.update(get_method_creates(self._G, nid))

        for nid in list(all_nids):
            required = get_method_requires(self._G, nid)
            for d_nid, _ in required:
                if d_nid in created_deliverables:
                    continue

                producers = get_deliverable_producers(self._G, d_nid)
                if not producers:
                    continue

                # Prefer a producer already in the set
                producers_in_set = [p for p in producers if p in method_set]
                if producers_in_set:
                    created_deliverables.update(
                        get_method_creates(self._G, producers_in_set[0])
                    )
                    continue

                # Use the producer with highest retrieval score
                best_producer = max(producers, key=lambda p: retrieval_hits.get(p, 0.0))
                method_set[best_producer] = "shared_deliverable"
                provenance[best_producer] = "shared_deliverable"
                created_deliverables.update(get_method_creates(self._G, best_producer))

    # ------------------------------------------------------------------
    # Phase 3: Pruning
    # ------------------------------------------------------------------

    def _prune(
        self,
        method_set: dict[int, str],
        provenance: dict[int, str],
    ) -> None:
        """Phase 3: Iteratively prune methods that aren't retrieval-sourced and have no dependents.

        Iterates until stable because removing one method may make its
        prerequisites pruneable too (cascading).
        """
        total_removed = 0

        while True:
            # Recompute required deliverables from current set
            required_deliverables: set[int] = set()
            for nid in method_set:
                for d_nid, _ in get_method_requires(self._G, nid):
                    required_deliverables.add(d_nid)

            # Build creates map for current set
            creates_map: dict[int, set[int]] = {}
            for nid in method_set:
                creates_map[nid] = set(get_method_creates(self._G, nid))

            to_remove: list[int] = []
            for nid, source in list(method_set.items()):
                if source in ("retrieval", "title_selection"):
                    continue
                if source == "mandatory":
                    continue
                # Keep if this method produces any deliverable required by another method
                if creates_map.get(nid, set()) & required_deliverables:
                    continue
                # Keep if cross-cutting
                if is_cross_cutting(self._G, nid):
                    continue
                to_remove.append(nid)

            if not to_remove:
                break

            for nid in to_remove:
                del method_set[nid]
                if nid in provenance:
                    del provenance[nid]

            total_removed += len(to_remove)

        if total_removed:
            logger.info(
                "Pruned %d methods with no downstream dependents", total_removed
            )

    def _post_prune_dependency_check(self, method_set: dict[int, str]) -> float:
        """Compute dependency completeness after pruning.

        Returns fraction of required deliverables that have a creator in the set.
        Mirrors Evaluator._compute_dependency_completeness.
        """
        all_required: set[int] = set()
        all_created: set[int] = set()

        for nid in method_set:
            for d_nid, _ in get_method_requires(self._G, nid):
                all_required.add(d_nid)
            all_created.update(get_method_creates(self._G, nid))

        if not all_required:
            return 1.0

        satisfied = all_required & all_created
        return len(satisfied) / len(all_required)

    # ------------------------------------------------------------------
    # Phase 4: Build result
    # ------------------------------------------------------------------

    def _build_result(
        self,
        query: str,
        method_set: dict[int, str],
        provenance: dict[int, str],
    ) -> ExpansionResult:
        """Phase 4: Build ExpansionResult compatible with Evaluator."""
        steps: list[ExpansionStep] = []
        selected_groups: set[str] = set()

        for nid, source in sorted(method_set.items()):
            title = self._store.get_title(nid)
            method_group = get_method_group_for_nid(self._G, nid)
            creates = get_method_creates(self._G, nid)
            requires = [d_nid for d_nid, _ in get_method_requires(self._G, nid)]
            node_data = self._G.nodes.get(nid, {})
            is_variant = node_data.get("is_variant", False)
            parent_nid = node_data.get("parent_nid", 0)
            xc = is_cross_cutting(self._G, nid)

            if method_group:
                selected_groups.add(method_group)

            # Map source to expansion_phase
            phase_map = {
                "retrieval": "retrieval",
                "title_selection": "title_selection",
                "graph_completion": "graph_completion",
                "mandatory": "mandatory",
                "variant_resolution": "variant_resolution",
                "shared_deliverable": "graph_completion",
            }
            expansion_phase = phase_map.get(source, source)

            reason_map = {
                "retrieval": "Retrieved from Milvus",
                "title_selection": "Selected by LLM from method titles",
                "graph_completion": "Added by backward dependency completion",
                "mandatory": "Cross-cutting method from mandatory group",
                "variant_resolution": "Selected variant for engagement context",
                "shared_deliverable": "Added as shared deliverable producer",
            }
            added_reason = reason_map.get(source, source)

            steps.append(
                ExpansionStep(
                    nid=nid,
                    title=title,
                    method_group=method_group,
                    expansion_phase=expansion_phase,
                    added_reason=added_reason,
                    creates_deliverables=creates,
                    requires_deliverables=requires,
                    is_variant=is_variant,
                    parent_nid=parent_nid,
                    is_cross_cutting=xc,
                )
            )

        return ExpansionResult(
            query=query,
            selected_groups=sorted(selected_groups),
            steps=steps,
            stats={
                "retrieval_count": sum(
                    1 for s in provenance.values() if s == "retrieval"
                ),
                "title_selection_count": sum(
                    1 for s in provenance.values() if s == "title_selection"
                ),
                "graph_completion_count": sum(
                    1 for s in provenance.values() if s == "graph_completion"
                ),
                "mandatory_count": sum(
                    1 for s in provenance.values() if s == "mandatory"
                ),
                "variant_resolution_count": sum(
                    1 for s in provenance.values() if s == "variant_resolution"
                ),
                "shared_deliverable_count": sum(
                    1 for s in provenance.values() if s == "shared_deliverable"
                ),
                "llm_calls": self._llm_calls,
            },
        )
