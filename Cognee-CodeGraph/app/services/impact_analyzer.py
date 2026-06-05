"""Impact analysis over the code graph.

Given a target (file + symbol, or a free-text hint), this module:

1. Resolves the target to one or more *seed* node IDs.
2. Walks the graph from those seeds following **reverse** edges
   (``calls`` / ``imports`` / ``inherits`` — "who depends on me?"),
   bounded by depth + node cap.
3. Returns a :class:`Subgraph` (nodes + edges + per-node distance
   and role) and a flat list of ``ImpactedFile``s for the UI.

Why reverse edges?
------------------
The user asks "what's the impact when I change X?" — i.e. who will
break if X changes. The answer is the set of callers / importers /
subclassers, not the things X itself depends on. Reverse traversal
captures exactly that.

Why we materialise the whole graph in-memory
--------------------------------------------
Cognee's graph adapter exposes ``get_connections(node_id)`` per node,
but calling that for every BFS step would be 50+ async round-trips
on a non-trivial query. For a POC-scale graph (≤ 50k nodes) we can
afford one ``get_graph_data()`` call, build an adjacency index in
~50ms, and then traverse synchronously. The Subgraph payload that
goes back to the client is built from this same index.
"""

from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Set, Tuple

from app.dependencies import CODEGRAPH_LOCK, get_service_account_user
from app.models.requests import ImpactTarget
from app.models.responses import (
    ImpactedFile,
    Subgraph,
    SubgraphEdge,
    SubgraphNode,
)

logger = logging.getLogger(__name__)


# Edge types we follow during impact traversal, in the *reverse*
# direction (i.e. for ``A -calls-> B`` we follow B back to A). Each
# carries a weight that influences scoring downstream.
#
# Phase B additions:
#   * ``tests`` reversed means "given the production symbol, who
#     tests it?". The BFS surfaces TestSymbol nodes as impacted.
#   * ``serves`` reversed means "given the handler, which HTTP route
#     hits it?". Brings ApiRoute nodes into the blast radius.
#   * ``reads_config`` reversed means "given the ConfigKey, which
#     symbols depend on this value?". Lets a seeded ConfigKey
#     traverse out to every consumer.
_REVERSE_EDGE_TYPES: dict[str, float] = {
    "calls": 1.0,
    "inherits": 0.9,
    "imports": 0.6,
    "references": 0.5,
    "defines": 0.4,  # CodeFile <- FunctionDefinition: weak link
    "tests": 0.8,
    "serves": 0.9,
    "reads_config": 0.7,
}


# ── Result containers ─────────────────────────────────────────────


@dataclass
class ImpactResult:
    """Internal result of :func:`analyze_impact`."""

    seeds: List[SubgraphNode] = field(default_factory=list)
    nodes: List[SubgraphNode] = field(default_factory=list)
    edges: List[SubgraphEdge] = field(default_factory=list)
    impacted_files: List[ImpactedFile] = field(default_factory=list)
    # ``paths[node_id]`` is a chain of node IDs from a seed to that
    # node — used by the fix-planner as edge-path evidence.
    paths: Dict[str, List[str]] = field(default_factory=dict)


# ── Public API ─────────────────────────────────────────────────────


async def analyze_impact(
    dataset_name: str,
    target: ImpactTarget,
    depth: int,
    max_nodes: int,
) -> ImpactResult:
    """Resolve a target and walk the reverse graph from it."""
    graph_view = await _load_graph_view(dataset_name)

    seeds = await _resolve_seeds(dataset_name, target, graph_view)
    if not seeds:
        return ImpactResult()

    result = _bfs_reverse(seeds, depth, max_nodes, graph_view)
    return result


async def _resolve_seeds(
    dataset_name: str,
    target: ImpactTarget,
    graph_view: "_GraphView",
) -> List[str]:
    """Map an :class:`ImpactTarget` to one or more seed node IDs.

    Mode priority (each falls through to the next on miss):
      1. exact ``file`` + ``symbol``
      2. ``file`` only — every symbol defined in that file
      3. ``description`` via CodeSummary vector search
    """
    candidates: List[str] = []
    if target.file and target.symbol:
        candidates = graph_view.find_by_file_and_symbol(
            target.file, target.symbol
        )
        if candidates:
            return candidates

    if target.file:
        candidates = graph_view.find_by_file(target.file)
        if candidates:
            return candidates

    if target.description:
        candidates = await _seeds_from_description(
            dataset_name, target.description, graph_view
        )
        if candidates:
            return candidates

    return []


async def _seeds_from_description(
    dataset_name: str,
    description: str,
    graph_view: "_GraphView",
) -> List[str]:
    """Resolve a free-text hint via the CodeSummary vector index.

    Each CodeSummary node embeds the natural-language summary of a
    CodeFile or CodePart. ``CodeSummary.summarizes`` points back to
    the originating CodeFile / CodePart. We pick the top match, then
    take *all* symbols defined in the file the summary belongs to as
    seeds. That broad-net behaviour gives the BFS more starting
    points and tends to surface a richer impact subgraph.
    """
    try:
        from cognee.context_global_variables import (
            set_database_global_context_variables,
        )
        from cognee.infrastructure.databases.vector import get_vector_engine
        from cognee.modules.data.methods import get_authorized_dataset_by_name
    except ImportError as exc:
        raise RuntimeError(
            f"cognee SDK not importable for vector search: {exc}"
        ) from exc

    user = await get_service_account_user()
    async with CODEGRAPH_LOCK:
        dataset = await get_authorized_dataset_by_name(
            dataset_name, user, "read"
        )
        if dataset is None:
            return []
        async with set_database_global_context_variables(dataset.id, user.id):
            vector_engine = get_vector_engine()
            try:
                hits = await vector_engine.search(
                    "CodeSummary_text",
                    query_text=description,
                    limit=5,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "[IMPACT] CodeSummary vector search failed (%s); "
                    "falling back to no seeds.",
                    exc,
                )
                return []

    if not hits:
        return []

    # Each hit's ``.id`` is the CodeSummary node id; we need to walk
    # the ``summarizes`` edge backwards to find the CodeFile, then
    # collect every symbol defined in that CodeFile.
    summary_ids = {str(h.id) for h in hits}
    seed_ids: List[str] = []
    for summary_id in summary_ids:
        # CodeSummary -- summarizes --> CodeFile
        for src, target_id, etype, _props in graph_view.edges:
            if src == summary_id and etype == "summarizes":
                seed_ids.extend(graph_view.symbols_in_file_node(target_id))
        # Some adapters store the target in the reverse direction;
        # try that too.
        for src, target_id, etype, _props in graph_view.edges:
            if target_id == summary_id and etype == "summarizes":
                seed_ids.extend(graph_view.symbols_in_file_node(src))

    # Dedupe while preserving order.
    seen: Set[str] = set()
    return [s for s in seed_ids if not (s in seen or seen.add(s))]


# ── BFS over reverse edges ─────────────────────────────────────────


def _bfs_reverse(
    seeds: List[str],
    depth: int,
    max_nodes: int,
    graph_view: "_GraphView",
) -> ImpactResult:
    """BFS following reverse edges. Returns a complete ImpactResult."""
    result = ImpactResult()
    result.seeds = [graph_view.to_subgraph_node(s, "seed", 0) for s in seeds]
    result.seeds = [s for s in result.seeds if s is not None]

    visited: Dict[str, int] = {sid: 0 for sid in seeds}
    queue: deque[tuple[str, int, List[str]]] = deque(
        (sid, 0, [sid]) for sid in seeds
    )
    result.paths.update({sid: [sid] for sid in seeds})

    edges_emitted: Set[Tuple[str, str, str]] = set()

    while queue and len(visited) < max_nodes:
        node_id, dist, path = queue.popleft()
        if dist >= depth:
            continue
        # Reverse: incoming edges of node_id are our outgoing for BFS.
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

    # Materialise SubgraphNode payloads.
    seed_set = set(seeds)
    for node_id, dist in visited.items():
        role = "seed" if node_id in seed_set else "impacted"
        sub_node = graph_view.to_subgraph_node(node_id, role, dist)
        if sub_node is not None:
            result.nodes.append(sub_node)

    # Aggregate impacted_files: any non-seed node that lives in a file.
    file_buckets: Dict[str, ImpactedFile] = {}
    for sub_node in result.nodes:
        if sub_node.role == "seed":
            continue
        if not sub_node.file_path:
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

    # Sort: lower distance first, more hits next.
    result.impacted_files = sorted(
        file_buckets.values(),
        key=lambda f: (f.min_distance, -f.hit_count, f.file_path),
    )

    logger.info(
        "[IMPACT] seeds=%d expanded=%d edges=%d impacted_files=%d",
        len(seeds),
        len(visited),
        len(result.edges),
        len(result.impacted_files),
    )

    return result


# ── In-memory graph view (built per query) ─────────────────────────


@dataclass
class _GraphView:
    """All the indexes we need to traverse a dataset's graph in-memory."""

    nodes: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    edges: List[Tuple[str, str, str, Dict[str, Any]]] = field(
        default_factory=list
    )
    incoming: Dict[str, List[Tuple[str, str, Dict[str, Any]]]] = field(
        default_factory=dict
    )
    # Maps file_path -> [symbol_node_id, …]
    symbols_by_file: Dict[str, List[str]] = field(default_factory=dict)
    # Maps (file_path, symbol_name) -> [symbol_node_id, …]
    by_file_symbol: Dict[Tuple[str, str], List[str]] = field(default_factory=dict)
    # Maps codefile_node_id -> file_path
    file_path_by_codefile: Dict[str, str] = field(default_factory=dict)

    def incoming_of(
        self, node_id: str
    ) -> List[Tuple[str, str, Dict[str, Any]]]:
        return self.incoming.get(node_id, [])

    def find_by_file_and_symbol(
        self, file_path: str, symbol: str
    ) -> List[str]:
        return list(self.by_file_symbol.get((file_path, symbol), []))

    def find_by_file(self, file_path: str) -> List[str]:
        return list(self.symbols_by_file.get(file_path, []))

    def find_symbols_in_range(
        self,
        file_path: str,
        start_line: int,
        end_line: int,
    ) -> List[str]:
        """Symbols in ``file_path`` whose source range overlaps
        ``[start_line, end_line]``.

        Falls back to "any symbol in the file" if the file's symbols
        don't expose start/end_point (e.g. when only CodeFile nodes
        are present — unusual but defensive). Both endpoints are
        inclusive; ``start_line`` and ``end_line`` use 1-based line
        numbers from the diff (matching tree-sitter's output).
        """
        symbols = self.symbols_by_file.get(file_path, [])
        if not symbols:
            return []
        overlapping: list[str] = []
        for node_id in symbols:
            props = self.nodes.get(node_id) or {}
            sym_start, sym_end = _node_line_range(props)
            if sym_start is None or sym_end is None:
                continue
            if sym_end < start_line or sym_start > end_line:
                continue
            overlapping.append(node_id)
        if overlapping:
            return overlapping
        # No precise overlap — return everything in the file so the
        # caller still gets a non-empty seed set (better than
        # silently dropping the changed file).
        return list(symbols)

    def symbols_in_file_node(self, file_node_id: str) -> List[str]:
        """Given a CodeFile node id, return every symbol it defines."""
        path = self.file_path_by_codefile.get(file_node_id)
        if path is None:
            return []
        return list(self.symbols_by_file.get(path, []))

    def to_subgraph_node(
        self, node_id: str, role: str, distance: int
    ) -> SubgraphNode | None:
        props = self.nodes.get(node_id)
        if props is None:
            return None
        ntype = (
            props.get("type")
            or props.get("node_type")
            or "Unknown"
        )
        name = (
            props.get("name")
            or props.get("label")
            or props.get("file_path")
            or node_id
        )
        file_path = props.get("file_path")
        source = props.get("source_code")
        preview = None
        if isinstance(source, str) and source:
            preview = source[:240]
        return SubgraphNode(
            id=node_id,
            type=str(ntype),
            name=str(name),
            file_path=str(file_path) if file_path else None,
            language=props.get("language"),
            role=role,
            distance=distance,
            source_preview=preview,
        )


async def _load_graph_view(dataset_name: str) -> _GraphView:
    """One SDK round-trip + index build → ready for BFS."""
    try:
        from cognee.context_global_variables import (
            set_database_global_context_variables,
        )
        from cognee.infrastructure.databases.graph import get_graph_engine
        from cognee.modules.data.methods import get_authorized_dataset_by_name
    except ImportError as exc:
        raise RuntimeError(
            f"cognee SDK not importable for impact analysis: {exc}"
        ) from exc

    user = await get_service_account_user()
    async with CODEGRAPH_LOCK:
        dataset = await get_authorized_dataset_by_name(
            dataset_name, user, "read"
        )
        if dataset is None:
            raise LookupError(
                f"Dataset {dataset_name!r} not found or not readable."
            )
        async with set_database_global_context_variables(dataset.id, user.id):
            graph = await get_graph_engine()
            raw_nodes, raw_edges = await graph.get_graph_data()

    view = _GraphView()

    for raw in raw_nodes:
        node_id, props = _coerce_node(raw)
        if not node_id:
            continue
        view.nodes[node_id] = props

    for raw in raw_edges:
        source, target, etype, props = _coerce_edge(raw)
        if not source or not target:
            continue
        view.edges.append((source, target, etype, props))
        view.incoming.setdefault(target, []).append((source, etype, props))

    # Build symbol indexes by walking ``defines`` edges: each maps a
    # CodeFile to a symbol; from there we know file_path + symbol_name.
    for source, target, etype, _props in view.edges:
        if etype != "defines":
            continue
        file_props = view.nodes.get(source) or {}
        sym_props = view.nodes.get(target) or {}
        file_path = file_props.get("file_path") or sym_props.get("file_path")
        sym_name = sym_props.get("name")
        if not file_path:
            continue
        view.file_path_by_codefile[source] = str(file_path)
        view.symbols_by_file.setdefault(str(file_path), []).append(target)
        if sym_name:
            view.by_file_symbol.setdefault(
                (str(file_path), str(sym_name)), []
            ).append(target)

    return view


def _coerce_node(raw: Any) -> Tuple[str | None, Dict[str, Any]]:
    """Normalise per-adapter node shape into ``(id, properties)``."""
    if isinstance(raw, tuple) and len(raw) >= 2:
        node_id, props = raw[0], raw[1]
        props = props if isinstance(props, dict) else {}
    elif isinstance(raw, dict):
        node_id = raw.get("id") or raw.get("node_id")
        props = raw
    else:
        node_id = getattr(raw, "id", None)
        if hasattr(raw, "model_dump"):
            try:
                props = raw.model_dump()
            except Exception:  # noqa: BLE001
                props = {}
        else:
            props = getattr(raw, "__dict__", {}) or {}
    if node_id is None:
        return None, {}
    return str(node_id), {k: _coerce_value(v) for k, v in props.items()}


def _coerce_edge(raw: Any) -> Tuple[str | None, str | None, str, Dict[str, Any]]:
    """Normalise per-adapter edge shape into ``(src, dst, type, props)``."""
    if isinstance(raw, tuple) and len(raw) >= 3:
        source, target, rel = raw[0], raw[1], raw[2]
        props = raw[3] if len(raw) >= 4 and isinstance(raw[3], dict) else {}
    elif isinstance(raw, dict):
        source = raw.get("source") or raw.get("source_node_id")
        target = raw.get("target") or raw.get("target_node_id")
        rel = raw.get("type") or raw.get("relationship_name") or "related_to"
        props = raw
    else:
        return None, None, "related_to", {}
    if source is None or target is None:
        return None, None, "related_to", {}
    return (
        str(source),
        str(target),
        str(rel or "related_to"),
        props or {},
    )


def _coerce_value(v: Any) -> Any:
    """Convert UUID / pydantic / dataclass values to JSON-friendly."""
    from uuid import UUID

    if isinstance(v, UUID):
        return str(v)
    if isinstance(v, (str, int, float, bool)) or v is None:
        return v
    if isinstance(v, (list, tuple)):
        return [_coerce_value(x) for x in v]
    if isinstance(v, dict):
        return {k: _coerce_value(x) for k, x in v.items()}
    if hasattr(v, "model_dump"):
        try:
            return v.model_dump()
        except Exception:  # noqa: BLE001
            return repr(v)
    return repr(v)


def _node_line_range(props: Dict[str, Any]) -> Tuple[int | None, int | None]:
    """Best-effort extraction of (start_line, end_line) from node props.

    Supports both raw tuple storage and serialised list storage. Falls
    back to ``start_line`` / ``end_line`` flat fields (TestSymbol),
    then to ``line`` (ApiRoute).
    """
    start = None
    end = None
    sp = props.get("start_point")
    ep = props.get("end_point")
    if isinstance(sp, (list, tuple)) and sp:
        start = _coerce_int(sp[0])
    if isinstance(ep, (list, tuple)) and ep:
        end = _coerce_int(ep[0])
    if start is None:
        start = _coerce_int(props.get("start_line"))
    if end is None:
        end = _coerce_int(props.get("end_line"))
    if start is None and "line" in props:
        # Single-line nodes (ApiRoute) — count the line as both
        # endpoints.
        line = _coerce_int(props.get("line"))
        if line is not None:
            return line, line
    return start, end


def _coerce_int(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


# ── Public re-export for PR-impact ────────────────────────────────


async def load_graph_view(dataset_name: str) -> _GraphView:
    """Public entrypoint for callers that need the graph view.

    The PR impact analyzer uses this to map diff hunks to seed
    symbols using the same in-memory index :func:`analyze_impact`
    walks. Keeping it as a thin facade over the module-private
    helper avoids two places building the same index.
    """
    return await _load_graph_view(dataset_name)


def bfs_reverse(
    seeds: List[str],
    depth: int,
    max_nodes: int,
    graph_view: _GraphView,
) -> ImpactResult:
    """Public wrapper around the internal BFS.

    Same arguments as :func:`_bfs_reverse`; exposed so the PR-impact
    analyzer can run the traversal directly without re-resolving
    seeds (which is the ``analyze_impact`` orchestration step it
    doesn't need).
    """
    return _bfs_reverse(seeds, depth, max_nodes, graph_view)
