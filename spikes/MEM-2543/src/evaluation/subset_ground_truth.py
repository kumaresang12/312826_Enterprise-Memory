"""Subset ground truth: phase, method group, and deliverable-targeted test cases.

Derives test subsets programmatically from existing SA ground truths and the
knowledge graph. Each subset has a natural-language query and an expected
method set.
"""

import logging
from dataclasses import dataclass, field

import networkx as nx

from src.evaluation.ground_truth import SAGroundTruth, extract_all_ground_truths
from src.services.graph_service import (
    get_deliverable_producers,
    get_method_creates,
    get_method_groups_for_nid,
    get_method_requires,
    get_sa_phases,
)

logger = logging.getLogger(__name__)


@dataclass
class SubsetGroundTruth:
    """Ground truth for a subset query."""

    sa_title: str
    subset_type: str  # "phase", "method_group", "deliverable"
    subset_name: str  # Phase name, group name, or deliverable title
    query: str
    method_nids: set[int] = field(default_factory=set)
    includes_dependencies: bool = True


# ---------------------------------------------------------------------------
# Phase subset extraction
# ---------------------------------------------------------------------------


def _backward_dependency_closure(
    G: nx.MultiDiGraph, method_nids: set[int], sa_methods: set[int]
) -> set[int]:
    """Expand a method set backward through requires_input -> produced_by edges.

    Only follows dependencies to methods that exist in the SA.
    """
    closure = set(method_nids)
    frontier = set(method_nids)

    while frontier:
        next_frontier = set()
        for m_nid in frontier:
            required = get_method_requires(G, m_nid)
            for d_nid, _ in required:
                producers = get_deliverable_producers(G, d_nid)
                for p_nid in producers:
                    if p_nid in sa_methods and p_nid not in closure:
                        closure.add(p_nid)
                        next_frontier.add(p_nid)
        frontier = next_frontier

    return closure


def extract_phase_subsets(
    G: nx.MultiDiGraph, sa_title: str, truth: SAGroundTruth
) -> list[SubsetGroundTruth]:
    """Extract phase subsets: methods in each phase + transitive dependencies."""
    phases = get_sa_phases(G, sa_title)
    subsets = []

    for phase_name, phase_nids in phases.items():
        phase_set = set(phase_nids)
        # Add transitive backward dependencies within the SA
        with_deps = _backward_dependency_closure(G, phase_set, truth.method_nids)

        subsets.append(
            SubsetGroundTruth(
                sa_title=sa_title,
                subset_type="phase",
                subset_name=phase_name,
                query="",  # Filled by query generation
                method_nids=with_deps,
                includes_dependencies=True,
            )
        )

    return subsets


# ---------------------------------------------------------------------------
# Method group subset extraction
# ---------------------------------------------------------------------------


def extract_group_subsets(
    G: nx.MultiDiGraph, sa_title: str, truth: SAGroundTruth
) -> list[SubsetGroundTruth]:
    """Extract method group subsets: SA methods filtered by group membership."""
    group_methods: dict[str, set[int]] = {}
    for nid in truth.method_nids:
        for group in get_method_groups_for_nid(G, nid):
            group_methods.setdefault(group, set()).add(nid)

    subsets = []
    for group_name, nids in group_methods.items():
        # Skip universal groups (too broad)
        if group_name in ("Engagement Management", "Quality & Success Management"):
            continue
        if len(nids) < 2:
            continue

        subsets.append(
            SubsetGroundTruth(
                sa_title=sa_title,
                subset_type="method_group",
                subset_name=group_name,
                query="",
                method_nids=nids,
                includes_dependencies=False,
            )
        )

    return subsets


# ---------------------------------------------------------------------------
# Deliverable-targeted subset extraction
# ---------------------------------------------------------------------------


def _backward_deliverable_closure(
    G: nx.MultiDiGraph, target_deliverable_nid: int
) -> set[int]:
    """Find the minimal method set to produce a target deliverable.

    Traverses backward: deliverable -> produced_by -> method -> requires_input
    -> deliverable -> produced_by -> method, until reaching methods with no
    required inputs (or no producers found).
    """
    methods = set()
    deliverable_frontier = {target_deliverable_nid}
    visited_deliverables = set()

    while deliverable_frontier:
        next_d_frontier = set()
        for d_nid in deliverable_frontier:
            if d_nid in visited_deliverables:
                continue
            visited_deliverables.add(d_nid)

            producers = get_deliverable_producers(G, d_nid)
            for p_nid in producers:
                if p_nid in methods:
                    continue
                methods.add(p_nid)
                # Follow this method's required inputs
                required = get_method_requires(G, p_nid)
                for req_d_nid, _ in required:
                    if req_d_nid not in visited_deliverables:
                        next_d_frontier.add(req_d_nid)

        deliverable_frontier = next_d_frontier

    return methods


def extract_deliverable_subsets(
    G: nx.MultiDiGraph, sa_title: str, truth: SAGroundTruth
) -> list[SubsetGroundTruth]:
    """Extract deliverable-targeted subsets: backward closure from key deliverables."""
    # Pick deliverables that are created by SA methods and have meaningful depth
    sa_deliverables = set()
    for m_nid in truth.method_nids:
        sa_deliverables.update(get_method_creates(G, m_nid))

    subsets = []
    seen_method_sets: list[frozenset[int]] = []

    for d_nid in sorted(sa_deliverables):
        d_title = G.nodes.get(d_nid, {}).get("title", "")
        if not d_title:
            continue

        closure = _backward_deliverable_closure(G, d_nid)
        # Only keep subsets with meaningful depth (3+ methods, less than full SA)
        if len(closure) < 3 or len(closure) > len(truth.method_nids) * 0.8:
            continue

        # Deduplicate: skip if same method set already captured
        frozen = frozenset(closure)
        if frozen in seen_method_sets:
            continue
        seen_method_sets.append(frozen)

        subsets.append(
            SubsetGroundTruth(
                sa_title=sa_title,
                subset_type="deliverable",
                subset_name=d_title,
                query="",
                method_nids=closure,
                includes_dependencies=True,
            )
        )

        # Limit to 5 per SA to keep evaluation tractable
        if len(subsets) >= 5:
            break

    return subsets


# ---------------------------------------------------------------------------
# Query generation for subsets
# ---------------------------------------------------------------------------

# Template-based query generation. Business language, no method names.
_PHASE_QUERY_TEMPLATES = {
    "Discover": "Plan the discovery and assessment phase for our {sa_context}",
    "Prepare": "What preparation activities are needed for our {sa_context}?",
    "Design": "Plan the design phase for our {sa_context}",
    "Realize": "Plan the realisation and build phase for our {sa_context}",
    "Deploy": "Plan the deployment and go-live phase for our {sa_context}",
    "Operate": "Plan the operations and support phase for our {sa_context}",
    "Run": "Plan the run and steady-state operations for our {sa_context}",
    "Transform": "Plan the transformation execution for our {sa_context}",
    "Define": "Plan the definition phase for our {sa_context}",
    "Mobilize": "Plan the mobilisation phase for our {sa_context}",
}

_GROUP_QUERY_TEMPLATES = {
    "Data Migration": "What data migration activities are needed for our {sa_context}?",
    "Quality Engineering": "Plan the testing activities for our {sa_context}",
    "Build & Configuration": "What build and configuration work is needed for our {sa_context}?",
    "Discovery": "What discovery and assessment activities are needed for our {sa_context}?",
    "Design": "Plan the design activities for our {sa_context}",
    "Go-Live Management": "Plan the go-live and cutover for our {sa_context}",
    "Blueprint": "What blueprinting activities are needed for our {sa_context}?",
    "Application Migration": "Plan the application migration activities for our {sa_context}",
    "Change, Learning & Communication Definition": (
        "Plan the change management and communications for our {sa_context}"
    ),
    "Cybersecurity Management": (
        "What cybersecurity activities are needed for our {sa_context}?"
    ),
}


def _sa_context(sa_title: str) -> str:
    """Convert SA title to business context (lowercase, no parenthetical)."""
    ctx = sa_title.split("(")[0].strip().lower()
    return ctx


def generate_subset_queries(subsets: list[SubsetGroundTruth]) -> None:
    """Fill in natural-language queries for all subsets (mutates in place)."""
    for subset in subsets:
        ctx = _sa_context(subset.sa_title)

        if subset.subset_type == "phase":
            # Try exact match then prefix match on phase name
            template = None
            for key, tmpl in _PHASE_QUERY_TEMPLATES.items():
                if subset.subset_name.lower().startswith(key.lower()):
                    template = tmpl
                    break
            if template:
                subset.query = template.format(sa_context=ctx)
            else:
                subset.query = (
                    f"Plan the {subset.subset_name.lower()} phase for our {ctx}"
                )

        elif subset.subset_type == "method_group":
            template = _GROUP_QUERY_TEMPLATES.get(subset.subset_name)
            if template:
                subset.query = template.format(sa_context=ctx)
            else:
                subset.query = (
                    f"What {subset.subset_name.lower()} activities are needed "
                    f"for our {ctx}?"
                )

        elif subset.subset_type == "deliverable":
            subset.query = (
                f"How do I produce a {subset.subset_name} for our {ctx}?"
            )


# ---------------------------------------------------------------------------
# Main extraction: all subsets for all SAs
# ---------------------------------------------------------------------------


def extract_all_subsets(
    G: nx.MultiDiGraph,
    sa_titles: list[str] | None = None,
) -> list[SubsetGroundTruth]:
    """Extract all subset ground truths for the specified SAs (or all 27).

    Returns subsets with queries populated.
    """
    truths = extract_all_ground_truths(G)
    if sa_titles:
        truths = {t: gt for t, gt in truths.items() if t in sa_titles}

    all_subsets: list[SubsetGroundTruth] = []

    for sa_title, truth in sorted(truths.items()):
        phase_subs = extract_phase_subsets(G, sa_title, truth)
        group_subs = extract_group_subsets(G, sa_title, truth)
        deliv_subs = extract_deliverable_subsets(G, sa_title, truth)

        all_subsets.extend(phase_subs)
        all_subsets.extend(group_subs)
        all_subsets.extend(deliv_subs)

    generate_subset_queries(all_subsets)

    logger.info(
        "Extracted %d subset test cases (%d phase, %d group, %d deliverable)",
        len(all_subsets),
        sum(1 for s in all_subsets if s.subset_type == "phase"),
        sum(1 for s in all_subsets if s.subset_type == "method_group"),
        sum(1 for s in all_subsets if s.subset_type == "deliverable"),
    )
    return all_subsets
