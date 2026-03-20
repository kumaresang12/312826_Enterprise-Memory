"""Core BFS expansion engine implementing CLAUDE.md Phases 2a-5.

Orchestrates graph-driven expansion with pluggable decision functions.
Every LLM decision point is behind an ExpansionDecider protocol, allowing
heuristic, ground-truth, or LLM-backed implementations.
"""

import logging
from collections import deque

import networkx as nx

from src.schema.models import ExpansionResult, ExpansionStep
from src.services.content_store import ContentStore
from src.services.decision_functions import ExpansionDecider
from src.services.graph_service import (
    get_deliverable_producers,
    get_deliverable_requiring_methods,
    get_method_creates,
    get_method_group_for_nid,
    get_method_groups_for_nid,
    get_method_requires,
    get_methods_by_group,
    get_root_methods,
    get_variants,
    is_cross_cutting,
)

logger = logging.getLogger(__name__)

MAX_CROSS_GROUP_ROUNDS = 5
MAX_BFS_DEPTH = 30


class ExpansionEngine:
    """Graph-driven expansion engine with pluggable decision functions."""

    def __init__(
        self,
        G: nx.MultiDiGraph,
        content_store: ContentStore,
        decider: ExpansionDecider,
    ) -> None:
        self._G = G
        self._content = content_store
        self._decider = decider

        # BFS state — reset per run
        self._visited_methods: set[int] = set()
        self._available_deliverables: set[int] = set()
        self._cross_group_pending: list[tuple[int, str, list[int]]] = []
        self._steps: list[ExpansionStep] = []
        self._selected_groups: set[str] = set()

    def run(self, query: str, selected_groups: list[str]) -> ExpansionResult:
        """Run full expansion pipeline (Phases 2a-5)."""
        # Reset state
        self._visited_methods = set()
        self._available_deliverables = set()
        self._cross_group_pending = []
        self._steps = []
        self._selected_groups = set(selected_groups)

        # Phase 2a: Identify roots
        roots_by_group = self._identify_roots(selected_groups)
        total_roots = sum(len(r) for r in roots_by_group.values())
        logger.info("Phase 2a: %d roots across %d groups", total_roots, len(roots_by_group))

        # Phase 2b: Evaluate root relevance
        seed_methods = self._evaluate_roots(query, roots_by_group)
        logger.info("Phase 2b: %d roots accepted", len(seed_methods))

        # Phase 3: BFS expansion
        self._expand_from_methods(query, seed_methods, expansion_phase="bfs")
        logger.info("Phase 3: %d methods after BFS", len(self._visited_methods))

        # Phase 4: Cross-group dependency resolution
        cross_group_resolved = 0
        cross_group_rounds = 0
        for round_num in range(MAX_CROSS_GROUP_ROUNDS):
            if not self._cross_group_pending:
                break
            cross_group_rounds += 1
            resolved = self._resolve_cross_group_deps(query, round_num)
            cross_group_resolved += resolved
            if resolved == 0:
                break
        logger.info(
            "Phase 4: %d cross-group deps resolved in %d rounds",
            cross_group_resolved,
            cross_group_rounds,
        )

        # Phase 5: Gap detection
        gap_count = self._detect_gaps(query, selected_groups)
        logger.info("Phase 5: %d gap methods added", gap_count)

        # Phase 5b: Post-expansion pruning
        pruned_count = self._prune_leaf_methods(query)
        logger.info("Phase 5b: %d leaf methods pruned", pruned_count)

        # Find unresolved deliverables
        unresolved = self._find_unresolved_deliverables()

        stats = {
            "total_roots": total_roots,
            "roots_accepted": len(seed_methods),
            "methods_after_bfs": len(self._visited_methods),
            "cross_group_resolved": cross_group_resolved,
            "cross_group_rounds": cross_group_rounds,
            "gap_methods_added": gap_count,
            "pruned_methods": pruned_count,
            "unresolved_deliverables": len(unresolved),
        }

        return ExpansionResult(
            query=query,
            selected_groups=selected_groups,
            steps=self._steps,
            cross_group_deps_resolved=cross_group_resolved,
            cross_group_rounds=cross_group_rounds,
            gap_methods_added=gap_count,
            unresolved_deliverables=unresolved,
            stats=stats,
        )

    # ------------------------------------------------------------------
    # Phase 2a: Root identification
    # ------------------------------------------------------------------

    def _identify_roots(self, selected_groups: list[str]) -> dict[str, list[int]]:
        """Find root methods within each selected group."""
        roots_by_group = {}
        for group in selected_groups:
            roots = get_root_methods(self._G, group)
            if roots:
                roots_by_group[group] = roots
        return roots_by_group

    # ------------------------------------------------------------------
    # Phase 2b: Root evaluation
    # ------------------------------------------------------------------

    def _evaluate_roots(
        self, query: str, roots_by_group: dict[str, list[int]]
    ) -> list[int]:
        """Evaluate which roots are relevant; return accepted root nids."""
        accepted = []
        for group, roots in roots_by_group.items():
            for nid in roots:
                title = self._content.get_title(nid) or self._node_title(nid)
                content = self._content.get_what_is_it(nid)

                # Check if structurally needed: root's deliverables required downstream
                is_needed = self._is_structurally_needed(nid)

                if self._decider.evaluate_root_relevance(
                    query, nid, title, content, is_needed
                ):
                    self._add_step(
                        nid=nid,
                        method_group=group,
                        expansion_phase="root",
                        added_reason=f"Root in {group}"
                        + (" (structurally needed)" if is_needed else ""),
                        depth=0,
                        dependency_chain=[],
                    )
                    accepted.append(nid)
        return accepted

    def _is_structurally_needed(self, method_nid: int) -> bool:
        """Check if a method's deliverables are required by methods in selected groups.

        Scoped to selected groups only — a root should not be auto-included
        just because an unselected group's method requires its deliverable.
        """
        selected_group_methods = set()
        for group in self._selected_groups:
            selected_group_methods.update(get_methods_by_group(self._G, group))

        created = get_method_creates(self._G, method_nid)
        for d_nid in created:
            requiring = get_deliverable_requiring_methods(self._G, d_nid)
            # Only count requirements from methods within selected groups
            if any(r in selected_group_methods for r in requiring):
                return True
        return False

    # ------------------------------------------------------------------
    # Phase 3: BFS expansion
    # ------------------------------------------------------------------

    def _expand_from_methods(
        self,
        query: str,
        seed_methods: list[int],
        expansion_phase: str = "bfs",
        base_depth: int = 0,
        base_chain: list[int] | None = None,
    ) -> None:
        """BFS expansion from seed methods along deliverable dependency edges."""
        queue: deque[tuple[int, int, list[int]]] = deque()
        for nid in seed_methods:
            chain = list(base_chain or [])
            queue.append((nid, base_depth, chain))

        while queue:
            method_nid, depth, dep_chain = queue.popleft()

            if depth > MAX_BFS_DEPTH:
                continue

            # Resolve variants
            resolved_nid = self._resolve_variant(query, method_nid)
            if resolved_nid != method_nid:
                method_nid = resolved_nid

            if method_nid in self._visited_methods:
                continue
            self._visited_methods.add(method_nid)

            # Mark deliverables as available
            created = get_method_creates(self._G, method_nid)
            self._available_deliverables.update(created)

            # Find downstream methods via created deliverables
            for d_nid in created:
                consumers = get_deliverable_requiring_methods(self._G, d_nid)
                for consumer_nid in consumers:
                    if consumer_nid in self._visited_methods:
                        continue

                    # Check if consumer is in a selected group
                    consumer_groups = get_method_groups_for_nid(self._G, consumer_nid)
                    in_selected = any(g in self._selected_groups for g in consumer_groups)

                    if not in_selected:
                        # Cross-group boundary — record and don't follow
                        primary_group = consumer_groups[0] if consumer_groups else "unknown"
                        self._cross_group_pending.append(
                            (consumer_nid, primary_group, [d_nid])
                        )
                        continue

                    # Check for shared deliverable: if consumer requires a deliverable
                    # not yet available, try to find a producer
                    self._resolve_missing_inputs(query, consumer_nid, depth, dep_chain)

                    # Evaluate relevance
                    title = self._content.get_title(consumer_nid) or self._node_title(
                        consumer_nid
                    )
                    content = self._content.get_what_is_it(consumer_nid)
                    d_title = self._node_title(d_nid)
                    dep_context = (
                        f"Requires deliverable '{d_title}' (nid={d_nid}) "
                        f"created by method nid={method_nid}"
                    )

                    if self._decider.evaluate_method_relevance(
                        query, consumer_nid, title, content, dep_context
                    ):
                        new_chain = dep_chain + [method_nid]
                        group = get_method_group_for_nid(self._G, consumer_nid)
                        self._add_step(
                            nid=consumer_nid,
                            method_group=group,
                            expansion_phase=expansion_phase,
                            added_reason=f"Requires '{d_title}' from method {method_nid}",
                            depth=depth + 1,
                            dependency_chain=new_chain,
                        )
                        queue.append((consumer_nid, depth + 1, new_chain))

    def _resolve_variant(self, query: str, method_nid: int) -> int:
        """If method has variants, ask decider to select one."""
        variants = get_variants(self._G, method_nid)
        if not variants:
            return method_nid

        base_title = self._content.get_title(method_nid) or self._node_title(method_nid)
        variant_options = []
        for v_nid in variants:
            v_title = self._content.get_title(v_nid) or self._node_title(v_nid)
            v_content = self._content.get_what_is_it(v_nid)
            variant_options.append((v_nid, v_title, v_content))

        if not variant_options:
            return method_nid

        selected = self._decider.select_variant(
            query, method_nid, base_title, variant_options
        )
        return selected

    def _resolve_missing_inputs(
        self,
        query: str,
        consumer_nid: int,
        depth: int,
        dep_chain: list[int],
    ) -> None:
        """For a consumer method, check if all required deliverables have producers."""
        required = get_method_requires(self._G, consumer_nid)
        for d_nid, _ in required:
            if d_nid in self._available_deliverables:
                continue
            # Find producers for this deliverable
            producers = get_deliverable_producers(self._G, d_nid)
            producers = [p for p in producers if p not in self._visited_methods]
            if not producers:
                continue

            # If multiple creators, ask decider
            if len(producers) == 1:
                creator_nid = producers[0]
            else:
                d_title = self._node_title(d_nid)
                creator_options = []
                for p_nid in producers:
                    p_title = self._content.get_title(p_nid) or self._node_title(p_nid)
                    p_content = self._content.get_what_is_it(p_nid)
                    creator_options.append((p_nid, p_title, p_content))
                creator_nid = self._decider.select_deliverable_creator(
                    query, d_nid, d_title, creator_options
                )

            # Check group boundary
            creator_groups = get_method_groups_for_nid(self._G, creator_nid)
            in_selected = any(g in self._selected_groups for g in creator_groups)

            if in_selected and creator_nid not in self._visited_methods:
                group = get_method_group_for_nid(self._G, creator_nid)
                d_title = self._node_title(d_nid)
                self._add_step(
                    nid=creator_nid,
                    method_group=group,
                    expansion_phase="bfs",
                    added_reason=f"Creator of required deliverable '{d_title}' (nid={d_nid})",
                    depth=depth + 1,
                    dependency_chain=dep_chain,
                )
                self._visited_methods.add(creator_nid)
                self._available_deliverables.update(get_method_creates(self._G, creator_nid))

    # ------------------------------------------------------------------
    # Phase 4: Cross-group dependency resolution
    # ------------------------------------------------------------------

    def _resolve_cross_group_deps(self, query: str, round_num: int) -> int:
        """Resolve pending cross-group dependencies. Returns count of new methods."""
        if not self._cross_group_pending:
            return 0

        # Deduplicate pending
        seen = set()
        unique_pending = []
        for nid, group, d_nids in self._cross_group_pending:
            if nid not in seen and nid not in self._visited_methods:
                seen.add(nid)
                unique_pending.append((nid, group, d_nids))
        self._cross_group_pending = []

        if not unique_pending:
            return 0

        # Ask decider which to include
        accepted_nids = set(
            self._decider.resolve_cross_group_deps(query, unique_pending)
        )

        # Add newly accepted groups to selected
        new_methods = []
        for nid, group, d_nids in unique_pending:
            if nid in accepted_nids and nid not in self._visited_methods:
                self._selected_groups.add(group)
                d_titles = ", ".join(self._node_title(d) for d in d_nids)
                self._add_step(
                    nid=nid,
                    method_group=group,
                    expansion_phase="cross_group",
                    added_reason=(
                        f"Cross-group round {round_num + 1}: "
                        f"requires deliverables [{d_titles}]"
                    ),
                    depth=0,
                    dependency_chain=[],
                )
                new_methods.append(nid)

        # Expand from newly accepted methods (NOT from roots)
        if new_methods:
            self._expand_from_methods(
                query, new_methods, expansion_phase="cross_group"
            )

        return len(new_methods)

    # ------------------------------------------------------------------
    # Phase 5: Gap detection
    # ------------------------------------------------------------------

    _GAP_BATCH_SIZE = 10

    def _detect_gaps(self, query: str, selected_groups: list[str]) -> int:
        """Find unreached methods in selected groups, prioritise, and evaluate in batches."""
        gap_candidates = []
        for group in selected_groups:
            group_methods = get_methods_by_group(self._G, group)
            for nid in group_methods:
                if nid not in self._visited_methods:
                    title = self._content.get_title(nid) or self._node_title(nid)
                    content = self._content.get_what_is_it(nid)
                    # Score by how many of this method's deliverables are required
                    # by already-included methods (higher = more likely needed)
                    relevance_score = self._gap_relevance_score(nid)
                    gap_candidates.append((nid, title, content, relevance_score))

        if not gap_candidates:
            return 0

        # Sort by relevance score descending — most structurally connected first
        gap_candidates.sort(key=lambda x: x[3], reverse=True)

        count = 0
        # Process in batches to avoid overwhelming the decider
        for batch_start in range(0, len(gap_candidates), self._GAP_BATCH_SIZE):
            batch = gap_candidates[batch_start : batch_start + self._GAP_BATCH_SIZE]
            # Strip score for decider interface
            batch_for_decider = [(nid, title, content) for nid, title, content, _ in batch]

            accepted_nids = set(
                self._decider.evaluate_gap_methods(query, batch_for_decider)
            )

            for nid, title, _, _ in batch:
                if nid in accepted_nids and nid not in self._visited_methods:
                    group = get_method_group_for_nid(self._G, nid)
                    self._add_step(
                        nid=nid,
                        method_group=group,
                        expansion_phase="gap",
                        added_reason=f"Gap method in {group} — not reached by expansion",
                        depth=0,
                        dependency_chain=[],
                    )
                    self._visited_methods.add(nid)
                    self._available_deliverables.update(get_method_creates(self._G, nid))
                    count += 1

        return count

    def _gap_relevance_score(self, method_nid: int) -> int:
        """Score how structurally connected a gap candidate is to the current expansion.

        Counts how many of this method's created deliverables are required by
        already-included methods, plus how many of its required deliverables are
        already available.
        """
        score = 0
        # Deliverables this method creates that are needed by visited methods
        created = get_method_creates(self._G, method_nid)
        for d_nid in created:
            requiring = get_deliverable_requiring_methods(self._G, d_nid)
            score += sum(1 for r in requiring if r in self._visited_methods)
        # Deliverables this method requires that are already available
        required = get_method_requires(self._G, method_nid)
        score += sum(1 for d_nid, _ in required if d_nid in self._available_deliverables)
        return score

    # ------------------------------------------------------------------
    # Phase 5b: Post-expansion pruning
    # ------------------------------------------------------------------

    def _prune_leaf_methods(self, query: str) -> int:
        """Re-evaluate leaf methods added by gap detection or cross-group resolution.

        A leaf method is one whose created deliverables are not required by any
        other method in the current expansion set. These are candidates for
        removal if they are not directly relevant to the engagement.
        """
        # Only prune methods added by gap or cross-group phases
        prunable_phases = {"gap", "cross_group"}
        prunable_steps = [
            s for s in self._steps if s.expansion_phase in prunable_phases
        ]
        if not prunable_steps:
            return 0

        # Identify leaf methods: no downstream consumer within the expansion set
        expansion_nids = {s.nid for s in self._steps}
        leaf_candidates = []
        for step in prunable_steps:
            created = set(step.creates_deliverables)
            has_downstream = False
            for d_nid in created:
                requiring = get_deliverable_requiring_methods(self._G, d_nid)
                if any(r in expansion_nids and r != step.nid for r in requiring):
                    has_downstream = True
                    break
            if not has_downstream:
                content = self._content.get_what_is_it(step.nid)
                leaf_candidates.append((step.nid, step.title, content))

        if not leaf_candidates:
            return 0

        # Ask decider which leaves to keep (reuse method relevance evaluation)
        pruned = 0
        for nid, title, content in leaf_candidates:
            dep_context = "Leaf method with no downstream consumers in the plan"
            if not self._decider.evaluate_method_relevance(
                query, nid, title, content, dep_context
            ):
                # Remove from expansion
                self._steps = [s for s in self._steps if s.nid != nid]
                self._visited_methods.discard(nid)
                pruned += 1

        return pruned

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _add_step(
        self,
        nid: int,
        method_group: str,
        expansion_phase: str,
        added_reason: str,
        depth: int,
        dependency_chain: list[int],
    ) -> None:
        """Record an expansion step with provenance."""
        attrs = self._G.nodes.get(nid, {})
        step = ExpansionStep(
            nid=nid,
            title=self._content.get_title(nid) or attrs.get("title", ""),
            method_group=method_group,
            expansion_phase=expansion_phase,
            added_reason=added_reason,
            depth=depth,
            dependency_chain=dependency_chain,
            creates_deliverables=get_method_creates(self._G, nid),
            requires_deliverables=[d for d, _ in get_method_requires(self._G, nid)],
            is_variant=attrs.get("is_variant", False),
            parent_nid=attrs.get("parent_nid", 0),
            is_cross_cutting=is_cross_cutting(self._G, nid),
        )
        self._steps.append(step)

    # ------------------------------------------------------------------
    # Backward expansion: from target deliverable to root methods
    # ------------------------------------------------------------------

    def run_backward(self, query: str, target_deliverable_nid: int) -> ExpansionResult:
        """Backward expansion from a target deliverable to its root methods.

        Traverses backward: deliverable -> produced_by -> method -> requires_input
        -> deliverable -> produced_by -> method, until reaching methods with no
        required inputs. No group scoping, root identification, or gap detection.
        """
        self._visited_methods = set()
        self._available_deliverables = set()
        self._cross_group_pending = []
        self._steps = []
        self._selected_groups = set()

        d_title = self._node_title(target_deliverable_nid)
        logger.info(
            "Backward expansion from deliverable: %s (nid=%d)",
            d_title,
            target_deliverable_nid,
        )

        deliverable_frontier = {target_deliverable_nid}
        visited_deliverables: set[int] = set()
        depth = 0

        while deliverable_frontier and depth < MAX_BFS_DEPTH:
            next_d_frontier: set[int] = set()

            for d_nid in deliverable_frontier:
                if d_nid in visited_deliverables:
                    continue
                visited_deliverables.add(d_nid)

                producers = get_deliverable_producers(self._G, d_nid)
                if not producers:
                    continue

                # Select producer (variant selection / shared deliverable creator)
                if len(producers) == 1:
                    producer_nid = producers[0]
                else:
                    producer_nid = self._resolve_variant(query, producers[0])
                    if producer_nid == producers[0] and len(producers) > 1:
                        # Not a variant situation — shared deliverable
                        creator_options = [
                            (p, self._content.get_title(p) or self._node_title(p),
                             self._content.get_what_is_it(p))
                            for p in producers
                        ]
                        producer_nid = self._decider.select_deliverable_creator(
                            query, d_nid, self._node_title(d_nid), creator_options
                        )

                if producer_nid in self._visited_methods:
                    continue

                self._visited_methods.add(producer_nid)
                group = get_method_group_for_nid(self._G, producer_nid)
                self._selected_groups.add(group)

                self._add_step(
                    nid=producer_nid,
                    method_group=group,
                    expansion_phase="backward",
                    added_reason=f"Produces deliverable '{self._node_title(d_nid)}' (nid={d_nid})",
                    depth=depth,
                    dependency_chain=[],
                )

                created = get_method_creates(self._G, producer_nid)
                self._available_deliverables.update(created)

                # Follow required inputs backward
                required = get_method_requires(self._G, producer_nid)
                for req_d_nid, _ in required:
                    if req_d_nid not in visited_deliverables:
                        next_d_frontier.add(req_d_nid)

            deliverable_frontier = next_d_frontier
            depth += 1

        logger.info("Backward expansion: %d methods found", len(self._visited_methods))
        unresolved = self._find_unresolved_deliverables()

        stats = {
            "expansion_mode": "backward",
            "target_deliverable": target_deliverable_nid,
            "methods_found": len(self._visited_methods),
            "max_depth": depth,
            "unresolved_deliverables": len(unresolved),
        }

        return ExpansionResult(
            query=query,
            selected_groups=sorted(self._selected_groups),
            steps=self._steps,
            unresolved_deliverables=unresolved,
            stats=stats,
        )

    # ------------------------------------------------------------------
    # Hybrid expansion: backward critical path + forward fill
    # ------------------------------------------------------------------

    def run_hybrid(
        self,
        query: str,
        selected_groups: list[str],
        target_deliverable_nid: int,
    ) -> ExpansionResult:
        """Hybrid expansion: backward from target + forward fill from roots.

        1. Runs backward from target deliverable to identify the critical path
        2. Runs forward from roots to fill in supporting methods
        3. Backward-derived methods are auto-included; forward-derived methods
           go through normal relevance evaluation
        """
        # Step 1: Backward expansion to find critical path
        backward_result = self.run_backward(query, target_deliverable_nid)
        backward_nids = {s.nid for s in backward_result.steps}

        logger.info("Hybrid: backward path found %d methods", len(backward_nids))

        # Step 2: Reset state for forward expansion, keeping backward methods
        self._visited_methods = set(backward_nids)
        self._available_deliverables = set()
        self._cross_group_pending = []
        # Keep backward steps, will add forward ones
        self._steps = list(backward_result.steps)
        self._selected_groups = set(selected_groups)

        # Recompute available deliverables from backward methods
        for step in backward_result.steps:
            self._available_deliverables.update(
                get_method_creates(self._G, step.nid)
            )

        # Step 3: Forward expansion from roots (normal flow)
        roots_by_group = self._identify_roots(selected_groups)
        seed_methods = self._evaluate_roots(query, roots_by_group)

        self._expand_from_methods(query, seed_methods, expansion_phase="bfs")
        logger.info(
            "Hybrid: %d total methods after forward fill", len(self._visited_methods)
        )

        # Cross-group resolution (limited)
        cross_group_resolved = 0
        for round_num in range(MAX_CROSS_GROUP_ROUNDS):
            if not self._cross_group_pending:
                break
            resolved = self._resolve_cross_group_deps(query, round_num)
            cross_group_resolved += resolved
            if resolved == 0:
                break

        # Post-expansion pruning (only prunes forward-added leaves)
        pruned_count = self._prune_leaf_methods(query)

        unresolved = self._find_unresolved_deliverables()

        stats = {
            "expansion_mode": "hybrid",
            "target_deliverable": target_deliverable_nid,
            "backward_methods": len(backward_nids),
            "total_methods": len(self._visited_methods),
            "forward_added": len(self._visited_methods) - len(backward_nids),
            "cross_group_resolved": cross_group_resolved,
            "pruned_methods": pruned_count,
            "unresolved_deliverables": len(unresolved),
        }

        return ExpansionResult(
            query=query,
            selected_groups=sorted(self._selected_groups),
            steps=self._steps,
            cross_group_deps_resolved=cross_group_resolved,
            unresolved_deliverables=unresolved,
            stats=stats,
        )

    # ------------------------------------------------------------------
    # More helpers
    # ------------------------------------------------------------------

    def _find_unresolved_deliverables(self) -> list[int]:
        """Find deliverables required by visited methods but not created by any."""
        all_required = set()
        for step in self._steps:
            all_required.update(step.requires_deliverables)
        return sorted(all_required - self._available_deliverables)

    def _node_title(self, nid: int) -> str:
        return self._G.nodes.get(nid, {}).get("title", f"nid={nid}")
