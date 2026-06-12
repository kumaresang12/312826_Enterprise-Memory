"""Impact analysis helpers over the code graph."""

from __future__ import annotations

import asyncio
import inspect
import logging
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Set, Tuple

from upstream_ext.code_search_models import (
    ImpactedFile,
    ImpactTarget,
    SubgraphEdge,
    SubgraphNode,
)

logger = logging.getLogger(__name__)
_READ_LOCK = asyncio.Lock()

_REVERSE_EDGE_TYPES: dict[str, float] = {
    "calls": 1.0,
    "inherits": 0.9,
    "imports": 0.6,
    "references": 0.5,
    "defines": 0.4,
    "tests": 0.8,
    "serves": 0.9,
    "reads_config": 0.7,
}


async def _resolve_engine(factory_result: Any) -> Any:
    """Support cognee engine factories that are sync in some versions and async in others."""
    if inspect.isawaitable(factory_result):
        return await factory_result
    return factory_result


@dataclass
class ImpactResult:
    seeds: List[SubgraphNode] = field(default_factory=list)
    nodes: List[SubgraphNode] = field(default_factory=list)
    edges: List[SubgraphEdge] = field(default_factory=list)
    impacted_files: List[ImpactedFile] = field(default_factory=list)
    paths: Dict[str, List[str]] = field(default_factory=dict)


async def analyze_impact(
    dataset_name: str,
    target: ImpactTarget,
    depth: int,
    max_nodes: int,
    user: Any,
) -> ImpactResult:
    graph_view = await _load_graph_view(dataset_name, user)
    seeds = await _resolve_seeds(dataset_name, target, graph_view, user)
    if not seeds:
        return ImpactResult()
    return _bfs_reverse(seeds, depth, max_nodes, graph_view)


async def _resolve_seeds(
    dataset_name: str,
    target: ImpactTarget,
    graph_view: "_GraphView",
    user: Any,
) -> List[str]:
    if target.file and target.symbol:
        candidates = graph_view.find_by_file_and_symbol(target.file, target.symbol)
        if candidates:
            return candidates

    if target.file:
        candidates = graph_view.find_by_file(target.file)
        if candidates:
            return candidates

    if target.symbol:
        candidates = graph_view.find_by_symbol(target.symbol)
        if candidates:
            return candidates

    if target.description:
        candidates = await _seeds_from_description(
            dataset_name, target.description, graph_view, user
        )
        if candidates:
            return candidates

    logger.warning("[IMPACT] no seeds resolved for dataset=%r target=%s", dataset_name, target)
    return []


async def _seeds_from_description(
    dataset_name: str,
    description: str,
    graph_view: "_GraphView",
    user: Any,
) -> List[str]:
    try:
        from cognee.context_global_variables import set_database_global_context_variables
        from cognee.infrastructure.databases.vector import get_vector_engine
        from cognee.modules.data.methods import get_authorized_dataset_by_name
    except ImportError as exc:
        raise RuntimeError(f"cognee SDK not importable for vector search: {exc}") from exc

    async with _READ_LOCK:
        dataset = await get_authorized_dataset_by_name(dataset_name, user, "read")
        if dataset is None:
            return []
        async with set_database_global_context_variables(dataset.id, user.id):
            vector_engine = await _resolve_engine(get_vector_engine())
            try:
                hits = await vector_engine.search("CodeSummary_text", query_text=description, limit=5)
            except Exception as exc:  # noqa: BLE001
                logger.warning("[IMPACT] CodeSummary vector search failed (%s)", exc)
                return []

    if not hits:
        return []

    summary_ids = {str(h.id) for h in hits}
    seed_ids: List[str] = []
    for summary_id in summary_ids:
        for src, target_id, etype, _props in graph_view.edges:
            if src == summary_id and etype == "summarizes":
                seed_ids.extend(graph_view.symbols_in_file_node(target_id))
        for src, target_id, etype, _props in graph_view.edges:
            if target_id == summary_id and etype == "summarizes":
                seed_ids.extend(graph_view.symbols_in_file_node(src))

    seen: Set[str] = set()
    return [s for s in seed_ids if not (s in seen or seen.add(s))]


def _bfs_reverse(seeds: List[str], depth: int, max_nodes: int, graph_view: "_GraphView") -> ImpactResult:
    result = ImpactResult()
    result.seeds = [graph_view.to_subgraph_node(s, "seed", 0) for s in seeds]
    result.seeds = [s for s in result.seeds if s is not None]

    visited: Dict[str, int] = {sid: 0 for sid in seeds}
    queue: deque[tuple[str, int, List[str]]] = deque((sid, 0, [sid]) for sid in seeds)
    result.paths.update({sid: [sid] for sid in seeds})

    edges_emitted: Set[Tuple[str, str, str]] = set()

    while queue and len(visited) < max_nodes:
        node_id, dist, path = queue.popleft()
        if dist >= depth:
            continue
        for source_id, edge_type, props in graph_view.incoming_of(node_id):
            if edge_type not in _REVERSE_EDGE_TYPES:
                continue
            key = (source_id, node_id, edge_type)
            if key not in edges_emitted:
                edges_emitted.add(key)
                result.edges.append(
                    SubgraphEdge(
                        source=source_id,
                        target=node_id,
                        type=edge_type,
                        ambiguous=bool(props.get("ambiguous")),
                    )
                )
            if source_id not in visited:
                visited[source_id] = dist + 1
                new_path = path + [source_id]
                result.paths[source_id] = new_path
                queue.append((source_id, dist + 1, new_path))
                if len(visited) >= max_nodes:
                    break

    seed_set = set(seeds)
    for node_id, dist in visited.items():
        role = "seed" if node_id in seed_set else "impacted"
        sub_node = graph_view.to_subgraph_node(node_id, role, dist)
        if sub_node is not None:
            result.nodes.append(sub_node)

    file_buckets: Dict[str, ImpactedFile] = {}
    for sub_node in result.nodes:
        if sub_node.role == "seed" or not sub_node.file_path:
            continue
        bucket = file_buckets.get(sub_node.file_path)
        if bucket is None:
            file_buckets[sub_node.file_path] = ImpactedFile(
                file_path=sub_node.file_path,
                language=sub_node.language,
                hit_count=1,
                min_distance=sub_node.distance,
            )
        else:
            bucket.hit_count += 1
            if sub_node.distance < bucket.min_distance:
                bucket.min_distance = sub_node.distance

    result.impacted_files = sorted(
        file_buckets.values(),
        key=lambda f: (f.min_distance, -f.hit_count, f.file_path),
    )
    return result


@dataclass
class _GraphView:
    nodes: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    edges: List[Tuple[str, str, str, Dict[str, Any]]] = field(default_factory=list)
    incoming: Dict[str, List[Tuple[str, str, Dict[str, Any]]]] = field(default_factory=dict)
    symbols_by_file: Dict[str, List[str]] = field(default_factory=dict)
    by_file_symbol: Dict[Tuple[str, str], List[str]] = field(default_factory=dict)
    file_path_by_codefile: Dict[str, str] = field(default_factory=dict)
    symbols_by_name: Dict[str, List[str]] = field(default_factory=dict)

    def incoming_of(self, node_id: str) -> List[Tuple[str, str, Dict[str, Any]]]:
        return self.incoming.get(node_id, [])

    def find_by_file_and_symbol(self, file_path: str, symbol: str) -> List[str]:
        hit = self.by_file_symbol.get((file_path, symbol))
        if hit:
            return list(hit)
        want = _norm_path(file_path)
        out: List[str] = []
        for (fp, sym), ids in self.by_file_symbol.items():
            if sym != symbol:
                continue
            nfp = _norm_path(fp)
            if nfp == want or nfp.endswith("/" + want) or want.endswith("/" + nfp):
                out.extend(ids)
        return out

    def find_by_file(self, file_path: str) -> List[str]:
        hit = self.symbols_by_file.get(file_path)
        if hit:
            return list(hit)
        want = _norm_path(file_path)
        out: List[str] = []
        for fp, ids in self.symbols_by_file.items():
            nfp = _norm_path(fp)
            if nfp == want or nfp.endswith("/" + want) or want.endswith("/" + nfp):
                out.extend(ids)
        return out

    def find_by_symbol(self, symbol: str) -> List[str]:
        direct = self.symbols_by_name.get(symbol)
        if direct:
            return list(direct)
        want = (symbol or "").strip().lower()
        if not want:
            return []
        out: List[str] = []
        for name, ids in self.symbols_by_name.items():
            if str(name).strip().lower() == want:
                out.extend(ids)
        return out

    def symbols_in_file_node(self, file_node_id: str) -> List[str]:
        path = self.file_path_by_codefile.get(file_node_id)
        if path is None:
            return []
        return list(self.symbols_by_file.get(path, []))

    def to_subgraph_node(self, node_id: str, role: str, distance: int) -> SubgraphNode | None:
        props = self.nodes.get(node_id)
        if props is None:
            return None
        ntype = props.get("type") or props.get("node_type") or "Unknown"
        name = props.get("name") or props.get("label") or props.get("file_path") or node_id
        file_path = props.get("file_path")
        source = props.get("source_code")
        preview = source[:1000] if isinstance(source, str) and source else None
        return SubgraphNode(
            id=node_id,
            type=str(ntype),
            name=str(name),
            file_path=str(file_path) if file_path else None,
            language=_infer_language(props),
            role=role,
            distance=distance,
            source_preview=preview,
        )


async def _load_graph_view(dataset_name: str, user: Any) -> _GraphView:
    try:
        from cognee.context_global_variables import set_database_global_context_variables
        from cognee.modules.data.methods import get_authorized_dataset_by_name
        from cognee.infrastructure.databases.graph import get_graph_engine
    except ImportError as exc:
        raise RuntimeError(f"cognee SDK not importable for graph search: {exc}") from exc

    async with _READ_LOCK:
        dataset = await get_authorized_dataset_by_name(dataset_name, user, "read")
        if dataset is None:
            raise LookupError(f"dataset {dataset_name!r} not found")
        async with set_database_global_context_variables(dataset.id, user.id):
            graph_engine = await _resolve_engine(get_graph_engine())
            # Same query shape used in the source implementation.
            query = (
                "MATCH (n) OPTIONAL MATCH (n)-[r]->(m) "
                "RETURN n, r, m LIMIT 50000"
            )
            rows = await graph_engine.query(query)

    view = _GraphView()
    for row in rows or []:
        n, r, m = _row_parts(row)
        n_id, n_props = _node_parts(n)
        if n_id:
            view.nodes[n_id] = n_props
        m_id, m_props = _node_parts(m)
        if m_id:
            view.nodes[m_id] = m_props
        if n_id and m_id and r:
            etype, eprops = _edge_parts(r)
            view.edges.append((n_id, m_id, etype, eprops))
            view.incoming.setdefault(m_id, []).append((n_id, etype, eprops))
            if etype == "defines":
                file_path = view.nodes.get(n_id, {}).get("file_path")
                sym_name = view.nodes.get(m_id, {}).get("name")
                if isinstance(file_path, str):
                    view.file_path_by_codefile[n_id] = file_path
                    view.symbols_by_file.setdefault(file_path, []).append(m_id)
                    if isinstance(sym_name, str):
                        view.by_file_symbol.setdefault((file_path, sym_name), []).append(m_id)
                if isinstance(sym_name, str):
                    view.symbols_by_name.setdefault(sym_name, []).append(m_id)
    return view


def _row_parts(row: Any) -> tuple[Any, Any, Any]:
    """Normalize graph query rows across adapters.

    Some graph engines return dict-like rows (keys: n/r/m), while others
    return tuples/lists in positional order (n, r, m).
    """
    if isinstance(row, dict):
        return row.get("n"), row.get("r"), row.get("m")
    if isinstance(row, (tuple, list)):
        n = row[0] if len(row) > 0 else None
        r = row[1] if len(row) > 1 else None
        m = row[2] if len(row) > 2 else None
        return n, r, m
    # Fallback for row objects with attributes or mapping-like access.
    return (
        getattr(row, "n", None),
        getattr(row, "r", None),
        getattr(row, "m", None),
    )


def _node_parts(raw: Any) -> tuple[str | None, dict[str, Any]]:
    if raw is None:
        return None, {}
    if isinstance(raw, dict):
        nid = raw.get("id") or raw.get("_id")
        props = raw.get("properties") if isinstance(raw.get("properties"), dict) else raw
        return (str(nid) if nid is not None else None, dict(props))
    if isinstance(raw, (tuple, list)):
        nid = None
        props: dict[str, Any] = {}
        if len(raw) >= 1 and raw[0] is not None:
            if isinstance(raw[0], (str, int)):
                nid = raw[0]
            elif isinstance(raw[0], dict):
                nid = raw[0].get("id") or raw[0].get("_id")
        if len(raw) >= 2 and isinstance(raw[1], dict):
            props = dict(raw[1])
        elif len(raw) >= 3 and isinstance(raw[2], dict):
            props = dict(raw[2])
        return (str(nid) if nid is not None else None, props)
    nid = getattr(raw, "id", None) or getattr(raw, "_id", None)
    props = getattr(raw, "properties", None)
    if not isinstance(props, dict):
        props = {}
    return (str(nid) if nid is not None else None, props)


def _edge_parts(raw: Any) -> tuple[str, dict[str, Any]]:
    if isinstance(raw, dict):
        etype = raw.get("type") or raw.get("relationship") or "related"
        props = raw.get("properties") if isinstance(raw.get("properties"), dict) else raw
        etype_norm = str(etype).strip().lower().lstrip(":")
        return etype_norm, dict(props)
    if isinstance(raw, (tuple, list)):
        etype = raw[2] if len(raw) > 2 else "related"
        props = raw[3] if len(raw) > 3 and isinstance(raw[3], dict) else {}
        etype_norm = str(etype).strip().lower().lstrip(":")
        return etype_norm, props
    etype = getattr(raw, "type", None) or getattr(raw, "relationship", None) or "related"
    props = getattr(raw, "properties", None)
    if not isinstance(props, dict):
        props = {}
    etype_norm = str(etype).strip().lower().lstrip(":")
    return etype_norm, props


def _infer_language(props: dict[str, Any]) -> str | None:
    lang = props.get("language")
    if isinstance(lang, str) and lang:
        return lang
    file_path = props.get("file_path")
    if not isinstance(file_path, str):
        return None
    low = file_path.lower()
    if low.endswith(".py"):
        return "python"
    if low.endswith((".ts", ".tsx")):
        return "typescript"
    if low.endswith((".js", ".jsx")):
        return "javascript"
    if low.endswith(".java"):
        return "java"
    return None


def _norm_path(path: str) -> str:
    p = path.replace("\\", "/").strip().lower()
    while p.startswith("./"):
        p = p[2:]
    return p
