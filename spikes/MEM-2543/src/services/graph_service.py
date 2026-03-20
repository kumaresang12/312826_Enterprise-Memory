"""Query layer over the extracted spike graph.

Loads from the spike's own gpickle (produced by graph_extraction.py),
NOT from the parent project's pre-built files.
"""

import logging
from pathlib import Path

import networkx as nx

from src.configuration.config import CROSS_CUTTING_SA_THRESHOLD, STAGING_DIR
from src.services.graph_extraction import load_graph as _load_graph_from_disk

logger = logging.getLogger(__name__)

_graph_cache: nx.MultiDiGraph | None = None


def load_graph(staging_dir: Path | None = None) -> nx.MultiDiGraph:
    """Load graph from staging/spike_graph.gpickle, cache as module singleton."""
    global _graph_cache
    if _graph_cache is not None:
        return _graph_cache
    path = (staging_dir or STAGING_DIR) / "spike_graph.gpickle"
    _graph_cache = _load_graph_from_disk(path)
    logger.info(
        "Graph loaded: %d nodes, %d edges",
        _graph_cache.number_of_nodes(),
        _graph_cache.number_of_edges(),
    )
    return _graph_cache


def reset_cache() -> None:
    """Reset the cached graph (useful after re-extraction)."""
    global _graph_cache
    _graph_cache = None


def get_methods_by_group(G: nx.MultiDiGraph, group_name: str) -> list[int]:
    """Return method nids belonging to a method group."""
    return [
        nid
        for nid, attrs in G.nodes(data=True)
        if attrs.get("bundle") == "method"
        and group_name in (attrs.get("method_groups") or [])
    ]


def get_root_methods(G: nx.MultiDiGraph, group_name: str) -> list[int]:
    """Methods in group with no intra-group requires_input dependencies."""
    group_methods = set(get_methods_by_group(G, group_name))
    roots = []
    for nid in group_methods:
        # Find all deliverables this method requires
        required_deliverables = set()
        for _, target, data in G.out_edges(nid, data=True):
            if data.get("edge_type") == "requires_input":
                required_deliverables.add(target)
        # Check if any of those deliverables are produced by methods in this group
        has_intra_group_dep = False
        for d_nid in required_deliverables:
            for _, producer, data in G.out_edges(d_nid, data=True):
                if data.get("edge_type") == "produced_by" and producer in group_methods:
                    has_intra_group_dep = True
                    break
            if has_intra_group_dep:
                break
        if not has_intra_group_dep:
            roots.append(nid)
    return roots


def get_method_creates(G: nx.MultiDiGraph, nid: int) -> list[int]:
    """Follow creates edges from a method to deliverable nids."""
    return [
        target
        for _, target, data in G.out_edges(nid, data=True)
        if data.get("edge_type") == "creates"
    ]


def get_method_requires(
    G: nx.MultiDiGraph, nid: int, include_optional: bool = False
) -> list[tuple[int, str]]:
    """Follow requires_input (and optionally optional_input) edges.

    Returns [(deliverable_nid, edge_type)].
    """
    results = []
    for _, target, data in G.out_edges(nid, data=True):
        edge_type = data.get("edge_type")
        if edge_type == "requires_input":
            results.append((target, "requires_input"))
        elif include_optional and edge_type == "optional_input":
            results.append((target, "optional_input"))
    return results


def get_deliverable_producers(G: nx.MultiDiGraph, nid: int) -> list[int]:
    """Follow produced_by edges from deliverable to method nids."""
    return [
        target
        for _, target, data in G.out_edges(nid, data=True)
        if data.get("edge_type") == "produced_by"
    ]


def get_variants(G: nx.MultiDiGraph, base_nid: int) -> list[int]:
    """Find nids that have a variant_of edge pointing to base_nid."""
    return [
        source
        for source, target, data in G.edges(data=True)
        if data.get("edge_type") == "variant_of" and target == base_nid
    ]


def get_upstream_method_ids(G: nx.MultiDiGraph, nid: int) -> list[int]:
    """method → requires_input → deliverable → produced_by → method."""
    upstream = set()
    for _, d_nid, data in G.out_edges(nid, data=True):
        if data.get("edge_type") == "requires_input":
            for _, m_nid, d2 in G.out_edges(d_nid, data=True):
                if d2.get("edge_type") == "produced_by":
                    upstream.add(m_nid)
    return sorted(upstream)


def get_downstream_method_ids(G: nx.MultiDiGraph, nid: int) -> list[int]:
    """method → creates → deliverable → (other methods require that deliverable)."""
    downstream = set()
    created = get_method_creates(G, nid)
    for d_nid in created:
        # Find methods that require this deliverable
        for source, target, data in G.in_edges(d_nid, data=True):
            if (
                data.get("edge_type") == "requires_input"
                and G.nodes.get(source, {}).get("bundle") == "method"
            ):
                downstream.add(source)
    return sorted(downstream)


def get_standard_approaches(G: nx.MultiDiGraph, nid: int) -> list[str]:
    """Follow has_standard_approach edges, return SA titles."""
    sa_titles = set()
    for _, target, data in G.out_edges(nid, data=True):
        if data.get("edge_type") == "has_standard_approach":
            sa_title = G.nodes.get(target, {}).get("title", "")
            if sa_title:
                sa_titles.add(sa_title)
    return sorted(sa_titles)


def is_cross_cutting(G: nx.MultiDiGraph, nid: int) -> bool:
    """Method appears in >= CROSS_CUTTING_SA_THRESHOLD standard approaches."""
    return len(get_standard_approaches(G, nid)) >= CROSS_CUTTING_SA_THRESHOLD


def get_placement_detail(G: nx.MultiDiGraph, method_nid: int) -> list[dict]:
    """Derive placement from has_standard_approach + in_phase edges."""
    sa_titles = set()
    for _, target, data in G.out_edges(method_nid, data=True):
        if data.get("edge_type") == "has_standard_approach":
            sa_title = G.nodes.get(target, {}).get("title", "")
            if sa_title:
                sa_titles.add(sa_title)

    phase_names = set()
    for _, target, data in G.out_edges(method_nid, data=True):
        if data.get("edge_type") == "in_phase":
            phase_name = G.nodes.get(target, {}).get("title", "")
            if phase_name:
                phase_names.add(phase_name)

    placements = []
    for sa in sorted(sa_titles):
        for phase in sorted(phase_names):
            placements.append({"sa": sa, "phase": phase, "stage": ""})

    # If no phases found, still record the SA placement
    if not phase_names:
        for sa in sorted(sa_titles):
            placements.append({"sa": sa, "phase": "", "stage": ""})

    return placements


def get_all_method_groups(G: nx.MultiDiGraph) -> dict[str, int]:
    """Return all method group names with their method counts."""
    groups: dict[str, int] = {}
    for _, attrs in G.nodes(data=True):
        if attrs.get("bundle") == "method":
            for mg in attrs.get("method_groups", []) or []:
                groups[mg] = groups.get(mg, 0) + 1
    return dict(sorted(groups.items()))


def get_graph_stats(G: nx.MultiDiGraph) -> dict:
    """Return node/edge counts by type."""
    bundles: dict[str, int] = {}
    for _, attrs in G.nodes(data=True):
        b = attrs.get("bundle", "unknown")
        bundles[b] = bundles.get(b, 0) + 1

    edge_types: dict[str, int] = {}
    for _, _, attrs in G.edges(data=True):
        et = attrs.get("edge_type", "unknown")
        edge_types[et] = edge_types.get(et, 0) + 1

    return {
        "total_nodes": G.number_of_nodes(),
        "total_edges": G.number_of_edges(),
        "nodes_by_type": bundles,
        "edges_by_type": edge_types,
    }


def build_graph_metadata_lookup(G: nx.MultiDiGraph) -> dict[int, dict]:
    """Pre-compute all metadata for every method/deliverable nid.

    Called once at pipeline start to avoid repeated graph traversals
    during chunk preparation.
    """
    lookup = {}
    for nid, attrs in G.nodes(data=True):
        bundle = attrs.get("bundle")
        if bundle not in ("method", "deliverable"):
            continue

        meta = {
            "nid": nid,
            "bundle": bundle,
            "title": attrs.get("title", ""),
            "url": attrs.get("url", ""),
            "is_variant": attrs.get("is_variant", False),
            "parent_nid": attrs.get("parent_nid", 0),
            "standard_approaches": get_standard_approaches(G, nid),
            "placement_detail": [],
        }

        if bundle == "method":
            mg_list = attrs.get("method_groups", []) or []
            meta["method_group"] = mg_list[0] if mg_list else ""
            meta["upstream_method_ids"] = get_upstream_method_ids(G, nid)
            meta["downstream_method_ids"] = get_downstream_method_ids(G, nid)
            meta["is_cross_cutting"] = is_cross_cutting(G, nid)
            meta["placement_detail"] = get_placement_detail(G, nid)
        else:
            meta["method_group"] = ""
            meta["upstream_method_ids"] = []
            meta["downstream_method_ids"] = []
            meta["is_cross_cutting"] = False

        lookup[nid] = meta

    logger.info("Built metadata lookup for %d entities", len(lookup))
    return lookup


# ---------------------------------------------------------------------------
# SA ground-truth helpers
# ---------------------------------------------------------------------------


def get_sa_method_nids(G: nx.MultiDiGraph, sa_title: str) -> set[int]:
    """Return method nids belonging to a named Standard Approach."""
    sa_nid = _find_sa_nid(G, sa_title)
    if sa_nid is None:
        return set()
    method_nids = set()
    for source, target, data in G.edges(data=True):
        if (
            target == sa_nid
            and data.get("edge_type") == "has_standard_approach"
            and G.nodes.get(source, {}).get("bundle") == "method"
        ):
            method_nids.add(source)
    return method_nids


def get_sa_method_groups(G: nx.MultiDiGraph, sa_title: str) -> set[str]:
    """Return method group names used by methods in this SA."""
    method_nids = get_sa_method_nids(G, sa_title)
    groups = set()
    for nid in method_nids:
        for mg in G.nodes.get(nid, {}).get("method_groups", []) or []:
            groups.add(mg)
    return groups


def get_sa_phases(G: nx.MultiDiGraph, sa_title: str) -> dict[str, list[int]]:
    """Return {phase_name: [method_nids]} for methods in this SA."""
    method_nids = get_sa_method_nids(G, sa_title)
    phases: dict[str, list[int]] = {}
    for m_nid in method_nids:
        for _, target, data in G.out_edges(m_nid, data=True):
            if data.get("edge_type") == "in_phase":
                phase_name = G.nodes.get(target, {}).get("title", "")
                if phase_name:
                    phases.setdefault(phase_name, []).append(m_nid)
    return phases


def get_all_sa_titles(G: nx.MultiDiGraph) -> list[str]:
    """Return all Standard Approach titles."""
    return sorted(
        attrs.get("title", "")
        for _, attrs in G.nodes(data=True)
        if attrs.get("bundle") == "standard_approach" and attrs.get("title")
    )


def get_method_phases(G: nx.MultiDiGraph, nid: int) -> list[str]:
    """Get phase names from in_phase edges, sorted by frequency (most common first).

    Most methods have consistent phase placement across SAs, so the most
    frequent phase is the best default assignment.
    """
    phase_counts: dict[str, int] = {}
    for _, target, data in G.out_edges(nid, data=True):
        if data.get("edge_type") == "in_phase":
            phase_name = G.nodes.get(target, {}).get("title", "")
            if phase_name:
                phase_counts[phase_name] = phase_counts.get(phase_name, 0) + 1
    return sorted(phase_counts, key=lambda p: phase_counts[p], reverse=True)


def get_method_group_for_nid(G: nx.MultiDiGraph, nid: int) -> str:
    """Return primary method group for a method nid."""
    mg_list = G.nodes.get(nid, {}).get("method_groups", []) or []
    return mg_list[0] if mg_list else ""


def get_method_groups_for_nid(G: nx.MultiDiGraph, nid: int) -> list[str]:
    """Return all method groups for a method nid."""
    return list(G.nodes.get(nid, {}).get("method_groups", []) or [])


def get_deliverable_requiring_methods(G: nx.MultiDiGraph, d_nid: int) -> list[int]:
    """Return method nids that have requires_input edges to this deliverable."""
    methods = []
    for source, target, data in G.in_edges(d_nid, data=True):
        if (
            data.get("edge_type") == "requires_input"
            and G.nodes.get(source, {}).get("bundle") == "method"
        ):
            methods.append(source)
    return methods


def get_sa_deliverable_nids(G: nx.MultiDiGraph, sa_title: str) -> set[int]:
    """Return deliverable nids created by methods in this SA."""
    method_nids = get_sa_method_nids(G, sa_title)
    deliverables = set()
    for m_nid in method_nids:
        deliverables.update(get_method_creates(G, m_nid))
    return deliverables


def get_sa_cross_cutting_nids(G: nx.MultiDiGraph, sa_title: str) -> set[int]:
    """Return cross-cutting method nids in this SA."""
    return {nid for nid in get_sa_method_nids(G, sa_title) if is_cross_cutting(G, nid)}


def get_sa_variant_nids(G: nx.MultiDiGraph, sa_title: str) -> set[int]:
    """Return variant method nids in this SA."""
    return {
        nid
        for nid in get_sa_method_nids(G, sa_title)
        if G.nodes.get(nid, {}).get("is_variant", False)
    }


def _find_sa_nid(G: nx.MultiDiGraph, sa_title: str) -> int | None:
    """Find the node ID for a Standard Approach by title."""
    for nid, attrs in G.nodes(data=True):
        if (
            attrs.get("bundle") == "standard_approach"
            and attrs.get("title") == sa_title
        ):
            return nid
    return None
