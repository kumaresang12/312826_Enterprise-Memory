"""Two-pass resolver: ParsedFile -> JSON graph nodes + typed edges.

This is the SDK-free port of Cognee-CodeGraph's ``symbol_table``: the
language adapters extract bare names (``calls`` of "foo", ``imports``
of "../utils"); this module resolves those names to concrete node IDs
and emits plain JSON dicts (NOT cognee ``DataPoint`` instances). The
upstream cognee server's ``/api/v1/code/datapoints`` endpoint rebuilds
typed DataPoints from these dicts and calls ``add_data_points``.

Node dict shape::

    {"id": "<uuid5 str>", "type": "CodeFile", "fields": {...}}

Edge dict shape::

    {"source_id": "...", "target_id": "...",
     "relationship": "calls", "properties": {...}}

Node IDs are deterministic ``uuid5`` strings (same seeds as the POC
service) so re-ingesting a repo updates the same nodes instead of
duplicating them.

Edge types produced
-------------------

* ``defines``       — CodeFile -> FunctionDefinition | ClassDefinition
* ``part_of``       — CodeFile -> Repository
* ``imports``       — CodeFile -> CodeFile (resolved within repo only)
* ``calls``         — FunctionDefinition -> FunctionDefinition / Class
* ``inherits``      — ClassDefinition -> ClassDefinition
* ``tests``         — TestSymbol -> FunctionDefinition / CodeFile
* ``serves``        — ApiRoute -> FunctionDefinition / CodeFile
* ``reads_config``  — FunctionDefinition -> ConfigKey

Anything that can't be resolved within the repo (stdlib calls,
third-party imports) is dropped silently.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from typing import Any, Iterable, List
from uuid import NAMESPACE_OID, uuid5

from server.code.services.language_adapters import ParsedFile

logger = logging.getLogger(__name__)


# ── Node + edge helpers ────────────────────────────────────────────


@dataclass
class _NodeRef:
    """A graph node carried through resolution.

    ``id`` is the stable uuid5 string; ``payload`` is the JSON dict
    shipped to the upstream wrapper. Keeping both means resolution code
    can reference ``ref.id`` while the build collects ``ref.payload``.
    """

    id: str
    type: str
    fields: dict

    @property
    def payload(self) -> dict[str, Any]:
        return {"id": self.id, "type": self.type, "fields": self.fields}


def _mk_node(node_type: str, seed: str, fields: dict) -> _NodeRef:
    return _NodeRef(id=str(uuid5(NAMESPACE_OID, seed)), type=node_type, fields=fields)


def _edge(source_id: str, target_id: str, relationship: str, props: dict) -> dict:
    """Build an edge dict in the shape the upstream wrapper expects."""
    base = {
        "relationship_name": relationship,
        "source_node_id": str(source_id),
        "target_node_id": str(target_id),
    }
    base.update(props)
    return {
        "source_id": str(source_id),
        "target_id": str(target_id),
        "relationship": relationship,
        "properties": base,
    }


# ── Build artifacts ────────────────────────────────────────────────


@dataclass
class GraphBuild:
    """Output of :func:`build_graph`.

    ``nodes`` and ``edges`` are JSON-serialisable dicts ready to POST
    to the upstream ``/api/v1/code/datapoints`` endpoint.
    """

    nodes: list[dict] = field(default_factory=list)
    edges: list[dict] = field(default_factory=list)

    # Diagnostic counters surfaced through the job status endpoint.
    counts_files: int = 0
    counts_functions: int = 0
    counts_classes: int = 0
    counts_imports_resolved: int = 0
    counts_imports_unresolved: int = 0
    counts_calls_resolved: int = 0
    counts_calls_unresolved: int = 0
    counts_inherits_resolved: int = 0
    counts_tests: int = 0
    counts_routes: int = 0
    counts_config_keys: int = 0
    counts_reads_config: int = 0

    def counts(self) -> dict[str, int]:
        return {
            "files": self.counts_files,
            "functions": self.counts_functions,
            "classes": self.counts_classes,
            "imports_resolved": self.counts_imports_resolved,
            "imports_unresolved": self.counts_imports_unresolved,
            "calls_resolved": self.counts_calls_resolved,
            "calls_unresolved": self.counts_calls_unresolved,
            "inherits_resolved": self.counts_inherits_resolved,
            "tests": self.counts_tests,
            "routes": self.counts_routes,
            "config_keys": self.counts_config_keys,
            "reads_config": self.counts_reads_config,
            "nodes": len(self.nodes),
            "edges": len(self.edges),
        }


# ── Public entrypoint ──────────────────────────────────────────────


def build_graph(
    repo_name: str,
    repo_url: str | None,
    parsed_files: list[ParsedFile],
) -> GraphBuild:
    """Turn a list of ``ParsedFile``s into JSON nodes + typed edges."""
    build = GraphBuild()

    # Repository root node.
    repo_path = repo_url or repo_name
    repo_node = _mk_node("Repository", f"repo:{repo_name}", {"path": repo_path})
    build.nodes.append(repo_node.payload)

    # First pass: emit CodeFile + symbol nodes, build the in-memory
    # symbol indexes the second pass uses to resolve names.
    file_by_path: dict[str, _FileBucket] = {}
    name_index: dict[str, list[str]] = {}  # symbol name -> [qualified]
    qualified_index: dict[str, _SymbolEntry] = {}

    for pf in parsed_files:
        bucket = _materialise_file(pf, repo_node=repo_node)
        build.nodes.append(bucket.code_file.payload)
        build.nodes.extend(s.payload for s in bucket.symbols)
        build.nodes.extend(i.payload for i in bucket.import_nodes)

        # ``part_of`` edge: CodeFile -> Repository.
        build.edges.append(
            _edge(bucket.code_file.id, repo_node.id, "part_of", {})
        )

        # ``defines`` edges: CodeFile -> each contained symbol.
        for sym_entry in bucket.entries:
            build.edges.append(
                _edge(bucket.code_file.id, sym_entry.node.id, "defines", {})
            )

        # ``defines`` edges: CodeFile -> each ImportStatement node, so the
        # import nodes aren't orphaned floaters in the graph view.
        for imp_node in bucket.import_nodes:
            build.edges.append(
                _edge(bucket.code_file.id, imp_node.id, "defines", {})
            )

        file_by_path[pf.relative_path] = bucket
        build.counts_files += 1
        build.counts_functions += sum(
            1 for e in bucket.entries if e.kind == "function"
        )
        build.counts_classes += sum(
            1 for e in bucket.entries if e.kind == "class"
        )

        for entry in bucket.entries:
            qualified_index[entry.qualified] = entry
            name_index.setdefault(entry.short_name, []).append(entry.qualified)

    # Second pass: resolve names -> qualified IDs and emit edges.
    for pf in parsed_files:
        bucket = file_by_path[pf.relative_path]

        # Imports: file -> file (resolved by relative path / module).
        for imp in pf.imports:
            target_path = _resolve_import_target(
                pf.relative_path, pf.language, imp.module, file_by_path
            )
            if target_path is None:
                build.counts_imports_unresolved += 1
                continue
            target_bucket = file_by_path[target_path]
            build.edges.append(
                _edge(
                    bucket.code_file.id,
                    target_bucket.code_file.id,
                    "imports",
                    {"module": imp.module},
                )
            )
            build.counts_imports_resolved += 1

        # Calls: function -> function (or class).
        for entry in bucket.entries:
            if entry.kind != "function":
                continue
            seen_targets: set[str] = set()
            for callee in entry.parsed.calls:
                target = _resolve_call(
                    callee,
                    caller_file=pf,
                    file_by_path=file_by_path,
                    name_index=name_index,
                    qualified_index=qualified_index,
                )
                if target is None:
                    build.counts_calls_unresolved += 1
                    continue
                if target.qualified in seen_targets:
                    continue
                seen_targets.add(target.qualified)
                build.edges.append(
                    _edge(
                        entry.node.id,
                        target.node.id,
                        "calls",
                        {"ambiguous": target.ambiguous},
                    )
                )
                build.counts_calls_resolved += 1

        # Inheritance: class -> class.
        for entry in bucket.entries:
            if entry.kind != "class":
                continue
            for base_name in entry.parsed.bases:
                target = _resolve_class_base(
                    base_name,
                    caller_file=pf,
                    file_by_path=file_by_path,
                    name_index=name_index,
                )
                if target is None:
                    continue
                build.edges.append(
                    _edge(entry.node.id, target.node.id, "inherits", {})
                )
                build.counts_inherits_resolved += 1

    # Third pass: richer-ontology entities (Tests / API routes / Config).
    _emit_test_route_config(
        build=build,
        parsed_files=parsed_files,
        file_by_path=file_by_path,
        name_index=name_index,
        qualified_index=qualified_index,
    )

    logger.info(
        "[SYMBOLS] files=%d functions=%d classes=%d "
        "imports(resolved=%d / unresolved=%d) "
        "calls(resolved=%d / unresolved=%d) inherits=%d "
        "tests=%d routes=%d config_keys=%d reads_config=%d",
        build.counts_files,
        build.counts_functions,
        build.counts_classes,
        build.counts_imports_resolved,
        build.counts_imports_unresolved,
        build.counts_calls_resolved,
        build.counts_calls_unresolved,
        build.counts_inherits_resolved,
        build.counts_tests,
        build.counts_routes,
        build.counts_config_keys,
        build.counts_reads_config,
    )

    # ── Defensive prune before handing the build off ───────────────
    # Drop self-loops (recursive calls, circular imports) and global
    # duplicate (source, target, relationship) triples — both can trip
    # the upstream Ladybug/Kuzu CSR adjacency builder.
    seen_triples: set[tuple[str, str, str]] = set()
    deduped_edges: list[dict] = []
    self_loops_dropped = 0
    duplicates_dropped = 0
    for edge in build.edges:
        src = edge["source_id"]
        tgt = edge["target_id"]
        rel = edge["relationship"]
        if src == tgt:
            self_loops_dropped += 1
            continue
        key = (src, tgt, rel)
        if key in seen_triples:
            duplicates_dropped += 1
            continue
        seen_triples.add(key)
        deduped_edges.append(edge)

    if self_loops_dropped or duplicates_dropped:
        logger.info(
            "[SYMBOLS] Pruned %d self-loop + %d duplicate edge(s) "
            "(from %d -> %d) before handoff.",
            self_loops_dropped,
            duplicates_dropped,
            len(build.edges),
            len(deduped_edges),
        )

    build.edges = deduped_edges
    return build


def _emit_test_route_config(
    *,
    build: GraphBuild,
    parsed_files: list[ParsedFile],
    file_by_path: dict[str, "_FileBucket"],
    name_index: dict[str, list[str]],
    qualified_index: dict[str, "_SymbolEntry"],
) -> None:
    """Emit TestSymbol / ApiRoute / ConfigKey nodes + their edges."""
    # Per-dataset ConfigKey dedup table (lowercased key).
    config_nodes: dict[str, _NodeRef] = {}

    for pf in parsed_files:
        bucket = file_by_path.get(pf.relative_path)
        if bucket is None:
            continue

        # ── TestSymbol nodes + ``tests`` edges ──────────────────
        for entry in bucket.entries:
            if entry.kind != "function":
                continue
            parsed_sym = entry.parsed
            if not getattr(parsed_sym, "is_test", False):
                continue

            target_entry: _SymbolEntry | None = None
            target_label = parsed_sym.test_target
            if target_label:
                target_entry = _resolve_call(
                    target_label,
                    caller_file=pf,
                    file_by_path=file_by_path,
                    name_index=name_index,
                    qualified_index=qualified_index,
                )

            test_node = _mk_node(
                "TestSymbol",
                f"test:{entry.qualified}",
                {
                    "name": parsed_sym.name,
                    "qualified_name": entry.qualified,
                    "framework": parsed_sym.test_framework,
                    "file_path": pf.relative_path,
                    "start_line": parsed_sym.start_line,
                    "end_line": parsed_sym.end_line,
                    "source_code": parsed_sym.source_code[:8_000],
                    "tests_symbol": (
                        target_entry.qualified if target_entry else None
                    ),
                },
            )
            build.nodes.append(test_node.payload)
            build.counts_tests += 1

            # ``defines`` so the test node lives under its file.
            build.edges.append(
                _edge(bucket.code_file.id, test_node.id, "defines", {})
            )

            # ``tests`` edge — production symbol or CodeFile fallback.
            if target_entry is not None:
                build.edges.append(
                    _edge(test_node.id, target_entry.node.id, "tests", {})
                )
            else:
                build.edges.append(
                    _edge(
                        test_node.id,
                        bucket.code_file.id,
                        "tests",
                        {"unresolved_target": True},
                    )
                )

        # ── ConfigKey nodes + ``reads_config`` edges ────────────
        for entry in bucket.entries:
            if entry.kind != "function":
                continue
            for raw_key in getattr(entry.parsed, "config_reads", []):
                key = (raw_key or "").strip()
                if not key:
                    continue
                norm_key = key.lower()
                cfg = config_nodes.get(norm_key)
                if cfg is None:
                    cfg = _mk_node(
                        "ConfigKey",
                        f"config:{norm_key}",
                        {"name": key, "key": key},
                    )
                    config_nodes[norm_key] = cfg
                    build.nodes.append(cfg.payload)
                    build.counts_config_keys += 1
                build.edges.append(
                    _edge(
                        entry.node.id,
                        cfg.id,
                        "reads_config",
                        {"key": key},
                    )
                )
                build.counts_reads_config += 1

        # ── ApiRoute nodes + ``serves`` edges ───────────────────
        for route in getattr(pf, "api_routes", []):
            handler_entry: _SymbolEntry | None = None
            if route.handler_name:
                handler_entry = _resolve_call(
                    route.handler_name,
                    caller_file=pf,
                    file_by_path=file_by_path,
                    name_index=name_index,
                    qualified_index=qualified_index,
                )

            route_label = f"{route.http_method} {route.route_path}"
            route_node = _mk_node(
                "ApiRoute",
                f"route:{pf.relative_path}:{route.http_method}:{route.route_path}:{route.line}",
                {
                    "name": route_label,
                    "http_method": route.http_method,
                    "route_path": route.route_path,
                    "framework": route.framework,
                    "handler_symbol": (
                        handler_entry.qualified if handler_entry else None
                    ),
                    "file_path": pf.relative_path,
                    "line": route.line,
                    "source_code": route.source_snippet,
                },
            )
            build.nodes.append(route_node.payload)
            build.counts_routes += 1

            build.edges.append(
                _edge(bucket.code_file.id, route_node.id, "defines", {})
            )

            if handler_entry is not None:
                build.edges.append(
                    _edge(route_node.id, handler_entry.node.id, "serves", {})
                )
            else:
                build.edges.append(
                    _edge(
                        route_node.id,
                        bucket.code_file.id,
                        "serves",
                        {"unresolved_handler": True},
                    )
                )


# ── Internals ──────────────────────────────────────────────────────


@dataclass
class _SymbolEntry:
    """One resolved function/class with its qualified name + node ref."""

    qualified: str  # ``<relative_path>::<ClassName>.<symbol>`` etc.
    short_name: str  # just the leaf identifier
    kind: str  # "function" | "class"
    file_path: str
    parsed: object  # ParsedSymbol
    node: _NodeRef  # FunctionDefinition | ClassDefinition node ref
    ambiguous: bool = False


@dataclass
class _FileBucket:
    """All the per-file pieces produced during first-pass materialisation."""

    code_file: _NodeRef
    symbols: list[_NodeRef] = field(default_factory=list)
    import_nodes: list[_NodeRef] = field(default_factory=list)
    entries: list[_SymbolEntry] = field(default_factory=list)


def _materialise_file(pf: ParsedFile, *, repo_node: _NodeRef) -> _FileBucket:
    """First-pass: build the CodeFile + symbol node refs for one file."""
    code_file = _mk_node(
        "CodeFile",
        f"file:{pf.relative_path}",
        {
            "name": os.path.basename(pf.relative_path),
            "file_path": pf.relative_path,
            "language": pf.language,
            "source_code": pf.source_code[:200_000],  # hard cap for safety
        },
    )

    bucket = _FileBucket(code_file=code_file)

    # Classes first so methods can reference them.
    for cls in pf.classes:
        qualified = f"{pf.relative_path}::{cls.name}"
        node = _mk_node(
            "ClassDefinition",
            f"class:{qualified}",
            {
                "name": cls.name,
                "start_point": [cls.start_line, 0],
                "end_point": [cls.end_line, 0],
                "source_code": cls.source_code,
                "file_path": pf.relative_path,
            },
        )
        bucket.symbols.append(node)
        bucket.entries.append(
            _SymbolEntry(
                qualified=qualified,
                short_name=cls.name,
                kind="class",
                file_path=pf.relative_path,
                parsed=cls,
                node=node,
            )
        )

    for func in pf.functions:
        if func.parent_class:
            qualified = f"{pf.relative_path}::{func.parent_class}.{func.name}"
        else:
            qualified = f"{pf.relative_path}::{func.name}"
        node = _mk_node(
            "FunctionDefinition",
            f"func:{qualified}",
            {
                "name": func.name,
                "start_point": [func.start_line, 0],
                "end_point": [func.end_line, 0],
                "source_code": func.source_code,
                "file_path": pf.relative_path,
            },
        )
        bucket.symbols.append(node)
        bucket.entries.append(
            _SymbolEntry(
                qualified=qualified,
                short_name=func.name,
                kind="function",
                file_path=pf.relative_path,
                parsed=func,
                node=node,
            )
        )

    for imp in pf.imports:
        bucket.import_nodes.append(
            _mk_node(
                "ImportStatement",
                f"import:{pf.relative_path}:{imp.line}:{imp.module}",
                {
                    "name": (
                        imp.module.rsplit(".", 1)[-1] if imp.module else "import"
                    ),
                    "module": imp.module,
                    "start_point": [imp.line, 0],
                    "end_point": [imp.line, 0],
                    "source_code": (
                        f"{imp.module} ({', '.join(imp.names)})"
                        if imp.names
                        else imp.module
                    ),
                    "file_path": pf.relative_path,
                },
            )
        )

    return bucket


# ── Resolution helpers ─────────────────────────────────────────────


def _resolve_import_target(
    caller_rel: str,
    language: str,
    module: str,
    file_by_path: dict[str, _FileBucket],
) -> str | None:
    """Best-effort module-name -> repo-relative-path resolution."""
    if not module:
        return None

    caller_dir = os.path.dirname(caller_rel).replace("\\", "/")

    if language == "python":
        rel = module.replace(".", "/")
        candidates = [f"{rel}.py", f"{rel}/__init__.py"]
        for cand in candidates:
            if cand in file_by_path:
                return cand
        return None

    if language in ("javascript", "typescript"):
        return _resolve_js_module(caller_dir, module, file_by_path)

    if language == "java":
        tail = module.rsplit(".", 1)[-1]
        if tail in ("*",):
            return None
        suffix = f"/{tail}.java"
        for path in file_by_path:
            if path.endswith(suffix) or path == f"{tail}.java":
                return path
        return None

    return None


def _resolve_js_module(
    caller_dir: str,
    module: str,
    file_by_path: dict[str, _FileBucket],
) -> str | None:
    """Best-effort JS/TS module path resolution."""
    if not (module.startswith("./") or module.startswith("../") or module.startswith("/")):
        return None

    raw = os.path.normpath(os.path.join(caller_dir, module)).replace("\\", "/")
    raw = raw.lstrip("/")

    candidates = [
        raw,
        f"{raw}.ts",
        f"{raw}.tsx",
        f"{raw}.js",
        f"{raw}.jsx",
        f"{raw}/index.ts",
        f"{raw}/index.tsx",
        f"{raw}/index.js",
        f"{raw}/index.jsx",
    ]
    for cand in candidates:
        if cand in file_by_path:
            return cand
    return None


def _resolve_call(
    callee: str,
    *,
    caller_file: ParsedFile,
    file_by_path: dict[str, _FileBucket],
    name_index: dict[str, list[str]],
    qualified_index: dict[str, _SymbolEntry],
) -> _SymbolEntry | None:
    """Best-effort callee-name -> _SymbolEntry resolution."""
    candidates_in_file: list[str] = []
    for entry in file_by_path[caller_file.relative_path].entries:
        if entry.short_name == callee:
            candidates_in_file.append(entry.qualified)
    if candidates_in_file:
        return _resolve_to_entry(
            candidates_in_file, qualified_index, ambiguous=False
        )

    imported_targets = _imported_files(caller_file, file_by_path)
    for target_path in imported_targets:
        for entry in file_by_path[target_path].entries:
            if entry.short_name == callee:
                return entry

    candidates = name_index.get(callee, [])
    if not candidates:
        return None
    if len(candidates) == 1:
        return qualified_index.get(candidates[0])
    return _resolve_to_entry(candidates, qualified_index, ambiguous=True)


def _resolve_class_base(
    base_name: str,
    *,
    caller_file: ParsedFile,
    file_by_path: dict[str, _FileBucket],
    name_index: dict[str, list[str]],
) -> _SymbolEntry | None:
    """Like _resolve_call but restricted to class definitions."""
    for entry in file_by_path[caller_file.relative_path].entries:
        if entry.kind == "class" and entry.short_name == base_name:
            return entry

    for target_path in _imported_files(caller_file, file_by_path):
        for entry in file_by_path[target_path].entries:
            if entry.kind == "class" and entry.short_name == base_name:
                return entry

    for qualified in name_index.get(base_name, []):
        for f in file_by_path.values():
            for e in f.entries:
                if e.qualified == qualified and e.kind == "class":
                    return e
    return None


def _imported_files(
    caller_file: ParsedFile,
    file_by_path: dict[str, _FileBucket],
) -> Iterable[str]:
    """Yield repo-relative paths of files the caller imports."""
    for imp in caller_file.imports:
        target = _resolve_import_target(
            caller_file.relative_path,
            caller_file.language,
            imp.module,
            file_by_path,
        )
        if target:
            yield target


def _resolve_to_entry(
    qualified_names: List[str],
    qualified_index: dict[str, _SymbolEntry],
    ambiguous: bool,
) -> _SymbolEntry | None:
    """Pick the first qualified name that resolves to a real entry."""
    for q in qualified_names:
        entry = qualified_index.get(q)
        if entry is not None:
            if ambiguous:
                return _SymbolEntry(
                    qualified=entry.qualified,
                    short_name=entry.short_name,
                    kind=entry.kind,
                    file_path=entry.file_path,
                    parsed=entry.parsed,
                    node=entry.node,
                    ambiguous=True,
                )
            return entry
    return None
