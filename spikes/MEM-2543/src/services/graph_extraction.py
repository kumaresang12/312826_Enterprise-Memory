"""Extract a dependency graph from raw Method One JSON files.

Scoped to the 5 node types and 9 edge types the spike needs for
graph-driven expansion. Produces a clean MultiDiGraph with no orphan nodes.
"""

import hashlib
import json
import logging
import pickle
from pathlib import Path

import networkx as nx

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Synthetic ID helpers
# ---------------------------------------------------------------------------

def _synth_id(namespace_offset: int, key: str) -> int:
    """Deterministic negative int from a string key."""
    h = int(hashlib.sha256(key.encode()).hexdigest(), 16) % 1_000_000
    return -(h + namespace_offset)


def _synth_sa_id(url: str) -> int:
    return _synth_id(0, url)


def _synth_phase_id(name: str) -> int:
    return _synth_id(2_000_000, name)


def _synth_mg_id(name: str) -> int:
    return _synth_id(3_000_000, name)


# ---------------------------------------------------------------------------
# Utility functions
# ---------------------------------------------------------------------------

def _safe_list(val) -> list:
    return val if isinstance(val, list) else []


def _find_subsections(sections: list, type_name: str) -> list[dict]:
    """Walk 2-level section nesting, return all subsections matching type."""
    results = []
    for top in _safe_list(sections):
        for sub in _safe_list(top.get("sections")):
            if sub.get("type") == type_name:
                results.append(sub)
    return results


def _find_subsection(sections: list, type_name: str) -> dict | None:
    hits = _find_subsections(sections, type_name)
    return hits[0] if hits else None


def _extract_deliverable_nid(item: dict) -> tuple[int | None, str | None]:
    """Normalize the two deliverable referencing patterns."""
    deli = item.get("deliverable")
    if isinstance(deli, dict) and deli.get("nid"):
        return deli["nid"], deli.get("title")
    if item.get("id"):
        return item["id"], item.get("title")
    return None, None


def _load_entity(filepath: Path) -> dict | None:
    try:
        with open(filepath) as f:
            raw = json.load(f)
        return raw["responseData"]["data"]
    except (json.JSONDecodeError, KeyError, TypeError) as e:
        logger.warning("Could not load %s: %s", filepath.name, e)
        return None


# ---------------------------------------------------------------------------
# Node + edge extraction: Methods
# ---------------------------------------------------------------------------

def _extract_method_nodes_and_edges(data: dict, G: nx.MultiDiGraph) -> None:
    """Parse one method JSON entity, add nodes and edges to graph."""
    nid = data["nid"]
    title = data.get("title", "")
    sections = data.get("sections", [])

    # Add method node
    method_groups = _safe_list(data.get("methodGroups"))
    G.add_node(
        nid,
        nid=nid,
        bundle="method",
        title=title,
        code=data.get("methodCode", ""),
        url=data.get("url", ""),
        is_variant=bool(data.get("isVariant")),
        parent_nid=0,
        method_groups=method_groups,
    )

    # Parent method (set parent_nid)
    pm = data.get("parentMethod")
    if isinstance(pm, dict) and pm.get("nid"):
        G.nodes[nid]["parent_nid"] = pm["nid"]
        # variant_of edge
        G.add_edge(nid, pm["nid"], key="variant_of", edge_type="variant_of")

    # --- Creates deliverables ---
    sub = _find_subsection(sections, "deliverables_section")
    if sub:
        for item in _safe_list(sub.get("deliverablesToBeCreated")):
            d_nid, _ = _extract_deliverable_nid(item)
            if d_nid:
                G.add_edge(nid, d_nid, key="creates", edge_type="creates")

    # --- Updates deliverables ---
    sub = _find_subsection(sections, "delis_to_be_updated_aggregation")
    if sub:
        for item in _safe_list(sub.get("deliverablesToBeUpdated")):
            d_nid, _ = _extract_deliverable_nid(item)
            if d_nid:
                G.add_edge(nid, d_nid, key="updates", edge_type="updates")

    # --- Input deliverables (required + optional) ---
    sub = _find_subsection(sections, "inputs")
    if sub:
        for item in _safe_list(sub.get("requiredDeliverables")):
            d_nid, _ = _extract_deliverable_nid(item)
            if d_nid:
                G.add_edge(nid, d_nid, key="requires_input", edge_type="requires_input")
            # produced_by from producingMethod
            pm = item.get("producingMethod")
            if isinstance(pm, dict) and pm.get("nid") and d_nid:
                G.add_edge(d_nid, pm["nid"], key="produced_by", edge_type="produced_by")
        for item in _safe_list(sub.get("optionalDeliverables")):
            d_nid, _ = _extract_deliverable_nid(item)
            if d_nid:
                G.add_edge(nid, d_nid, key="optional_input", edge_type="optional_input")
            pm = item.get("producingMethod")
            if isinstance(pm, dict) and pm.get("nid") and d_nid:
                G.add_edge(d_nid, pm["nid"], key="produced_by", edge_type="produced_by")

    # --- Standard approaches (top-level) ---
    for sa in _safe_list(data.get("standardApproaches")):
        sa_url = sa.get("url", "")
        sa_title = sa.get("title", "")
        if sa_url:
            sa_nid = _synth_sa_id(sa_url)
            if sa_nid not in G:
                G.add_node(
                    sa_nid,
                    nid=sa_nid,
                    bundle="standard_approach",
                    title=sa_title,
                    url=sa_url,
                )
            G.add_edge(nid, sa_nid, key="has_standard_approach", edge_type="has_standard_approach")

    # --- Phases ---
    for phase in _safe_list(data.get("phases")):
        if phase and phase.get("name"):
            p_name = phase["name"]
            p_nid = _synth_phase_id(p_name)
            if p_nid not in G:
                G.add_node(p_nid, nid=p_nid, bundle="phase", title=p_name)
            G.add_edge(nid, p_nid, key="in_phase", edge_type="in_phase")

    # --- Method groups ---
    for mg in method_groups:
        if mg:
            mg_nid = _synth_mg_id(mg)
            if mg_nid not in G:
                G.add_node(mg_nid, nid=mg_nid, bundle="method_group", title=mg)
            G.add_edge(nid, mg_nid, key="in_method_group", edge_type="in_method_group")


# ---------------------------------------------------------------------------
# Node + edge extraction: Deliverables
# ---------------------------------------------------------------------------

def _extract_deliverable_nodes_and_edges(data: dict, G: nx.MultiDiGraph) -> None:
    """Parse one deliverable JSON entity, add nodes and edges to graph."""
    nid = data["nid"]
    title = data.get("title", "")
    sections = data.get("sections", [])

    # Add deliverable node
    G.add_node(
        nid,
        nid=nid,
        bundle="deliverable",
        title=title,
        code=data.get("deliverableCode", ""),
        url=data.get("url", ""),
        is_variant=bool(data.get("isVariant")),
        parent_nid=0,
    )

    # Parent deliverable
    pd_ = data.get("parentDeliverable")
    if isinstance(pd_, dict) and pd_.get("nid"):
        G.nodes[nid]["parent_nid"] = pd_["nid"]
        G.add_edge(nid, pd_["nid"], key="variant_of", edge_type="variant_of")

    # --- Produced-by methods (top-level methodDetails) ---
    for md in _safe_list(data.get("methodDetails")):
        m_nid = md.get("nid")
        if m_nid:
            G.add_edge(nid, m_nid, key="produced_by", edge_type="produced_by")

    # --- Standard approaches (via methods[].standardApproaches) ---
    for m in _safe_list(data.get("methods")):
        for sa in _safe_list(m.get("standardApproaches")):
            sa_url = sa.get("url", "")
            sa_title = sa.get("title", "")
            if sa_url:
                sa_nid = _synth_sa_id(sa_url)
                if sa_nid not in G:
                    G.add_node(
                        sa_nid,
                        nid=sa_nid,
                        bundle="standard_approach",
                        title=sa_title,
                        url=sa_url,
                    )
                G.add_edge(
                    nid, sa_nid, key="has_standard_approach", edge_type="has_standard_approach"
                )

    # --- Deliverables to be updated ---
    for sub in _find_subsections(sections, "deliverable_to_be_updated"):
        for item in _safe_list(sub.get("deliverablesToBeUpdated")):
            d_nid, _ = _extract_deliverable_nid(item)
            if d_nid:
                G.add_edge(nid, d_nid, key="updates", edge_type="updates")

    # --- Input deliverables (required + optional) ---
    for sub in _find_subsections(sections, "inputs_section"):
        for item in _safe_list(sub.get("requiredDeliverables")):
            d_nid, _ = _extract_deliverable_nid(item)
            if d_nid:
                G.add_edge(nid, d_nid, key="requires_input", edge_type="requires_input")
            pm = item.get("producingMethod")
            if isinstance(pm, dict) and pm.get("nid") and d_nid:
                G.add_edge(d_nid, pm["nid"], key="produced_by", edge_type="produced_by")
        for item in _safe_list(sub.get("optionalDeliverables")):
            d_nid, _ = _extract_deliverable_nid(item)
            if d_nid:
                G.add_edge(nid, d_nid, key="optional_input", edge_type="optional_input")
            pm = item.get("producingMethod")
            if isinstance(pm, dict) and pm.get("nid") and d_nid:
                G.add_edge(d_nid, pm["nid"], key="produced_by", edge_type="produced_by")


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def _validate_graph(G: nx.MultiDiGraph) -> list[str]:
    """Check for dangling edges and orphan nodes. Returns list of warnings."""
    warnings = []
    node_set = set(G.nodes())

    # Dangling edges (edges referencing nodes not in graph)
    for u, v, data in G.edges(data=True):
        if u not in node_set:
            warnings.append(f"Dangling source nid={u} in edge type={data.get('edge_type')}")
        if v not in node_set:
            warnings.append(f"Dangling target nid={v} in edge type={data.get('edge_type')}")

    # Orphan nodes
    orphans = [n for n in G.nodes() if G.degree(n) == 0]
    if orphans:
        warnings.append(f"{len(orphans)} orphan nodes with degree 0")

    return warnings


def _remove_orphan_nodes(G: nx.MultiDiGraph) -> int:
    """Remove nodes with no edges. Returns count removed."""
    orphans = [n for n in G.nodes() if G.degree(n) == 0]
    G.remove_nodes_from(orphans)
    return len(orphans)


def _remove_unresolved_references(G: nx.MultiDiGraph) -> int:
    """Remove nodes that were auto-created by NetworkX when adding edges.

    When an edge references a nid that doesn't exist, NetworkX silently
    creates the target node with no attributes.  These are nids that appear
    in edge fields (e.g. a producingMethod.nid inside a deliverable) but
    have no corresponding JSON file in our dataset.  Removing them also
    drops all their connected edges.
    """
    unresolved = [n for n, attrs in G.nodes(data=True) if not attrs.get("bundle")]
    G.remove_nodes_from(unresolved)
    return len(unresolved)


def _deduplicate_edges(G: nx.MultiDiGraph) -> int:
    """Remove duplicate edges (same source, target, edge_type). Returns count removed."""
    seen = set()
    to_remove = []
    for u, v, key, data in G.edges(data=True, keys=True):
        edge_sig = (u, v, data.get("edge_type", key))
        if edge_sig in seen:
            to_remove.append((u, v, key))
        else:
            seen.add(edge_sig)
    for u, v, key in to_remove:
        G.remove_edge(u, v, key=key)
    return len(to_remove)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def extract_graph(data_dir: Path) -> nx.MultiDiGraph:
    """Extract graph from raw JSON files. Returns clean MultiDiGraph."""
    G = nx.MultiDiGraph()

    methods_dir = data_dir / "raw" / "methods"
    deliverables_dir = data_dir / "raw" / "deliverables"

    # Parse methods
    method_files = sorted(methods_dir.glob("*.json"))
    logger.info("Parsing %d method files...", len(method_files))
    for fp in method_files:
        entity = _load_entity(fp)
        if entity is None:
            continue
        _extract_method_nodes_and_edges(entity, G)

    # Parse deliverables
    deli_files = sorted(deliverables_dir.glob("*.json"))
    logger.info("Parsing %d deliverable files...", len(deli_files))
    for fp in deli_files:
        entity = _load_entity(fp)
        if entity is None:
            continue
        _extract_deliverable_nodes_and_edges(entity, G)

    # Remove unresolved references (auto-created by NetworkX, no bundle attribute)
    unresolved_count = _remove_unresolved_references(G)
    if unresolved_count:
        logger.info("Removed %d unresolved reference nodes (nids in edges but no JSON file)", unresolved_count)

    # Deduplicate edges
    dedup_count = _deduplicate_edges(G)
    if dedup_count:
        logger.info("Deduplicated %d edges", dedup_count)

    # Remove orphan nodes
    orphan_count = _remove_orphan_nodes(G)
    if orphan_count:
        logger.info("Removed %d orphan nodes", orphan_count)

    # Validate
    warnings = _validate_graph(G)
    for w in warnings:
        logger.warning("Graph validation: %s", w)

    # Log summary
    bundles = {}
    for _, attrs in G.nodes(data=True):
        b = attrs.get("bundle", "unknown")
        bundles[b] = bundles.get(b, 0) + 1
    edge_types = {}
    for _, _, attrs in G.edges(data=True):
        et = attrs.get("edge_type", "unknown")
        edge_types[et] = edge_types.get(et, 0) + 1

    logger.info(
        "Graph extracted: %d nodes (%s), %d edges (%s)",
        G.number_of_nodes(),
        ", ".join(f"{k}={v}" for k, v in sorted(bundles.items())),
        G.number_of_edges(),
        ", ".join(f"{k}={v}" for k, v in sorted(edge_types.items())),
    )

    return G


def save_graph(G: nx.MultiDiGraph, output_path: Path) -> None:
    """Pickle the graph to disk."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "wb") as f:
        pickle.dump(G, f)
    logger.info("Graph saved to %s", output_path)


def load_graph(path: Path) -> nx.MultiDiGraph:
    """Load pickled graph from disk."""
    with open(path, "rb") as f:
        return pickle.load(f)
