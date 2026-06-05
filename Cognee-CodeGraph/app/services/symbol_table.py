"""Two-pass resolver: ParsedFile -> graph nodes + typed edges.

The language adapters extract bare names (``calls`` of "foo",
``imports`` of "../utils"). This module is the second pass that
maps those names to concrete ``CodeFile`` / ``FunctionDefinition`` /
``ClassDefinition`` node IDs so the call-/import-/inherits-edges in
the graph point at real targets instead of strings.

Edge types produced
-------------------

* ``defines``       — CodeFile -> FunctionDefinition | ClassDefinition
* ``part_of``       — CodeFile -> Repository
* ``imports``       — CodeFile -> CodeFile (resolved within repo only)
* ``calls``         — FunctionDefinition -> FunctionDefinition (or
                      ClassDefinition for class instantiations)
* ``inherits``      — ClassDefinition -> ClassDefinition
* ``tests``         — TestSymbol -> FunctionDefinition (when the
                      under-test name resolves) OR TestSymbol ->
                      CodeFile fallback when only the file is known
* ``serves``        — ApiRoute -> FunctionDefinition (or ClassDefinition
                      for class-handler-style routes). Falls back to
                      ApiRoute -> CodeFile if the handler cannot be
                      resolved within the repo.
* ``reads_config``  — FunctionDefinition -> ConfigKey

Anything that can't be resolved within the repo (stdlib calls,
third-party imports) is dropped silently. The README documents this
as a POC-scope limitation; in v2 we could keep "external boundary"
placeholder nodes so the LLM at least sees where the blast radius
hits the outside world.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from typing import Iterable, List
from uuid import NAMESPACE_OID, uuid5

from app.services.code_entities import ApiRoute, ConfigKey, TestSymbol
from app.services.language_adapters import ParsedFile

logger = logging.getLogger(__name__)


# ── Build artifacts ────────────────────────────────────────────────


@dataclass
class GraphBuild:
    """Output of :func:`build_graph`.

    ``nodes`` are :class:`DataPoint` instances ready for
    ``add_data_points``. ``custom_edges`` are tuples in the shape
    cognee's graph adapter expects:
    ``(source_id, target_id, relationship_name, properties_dict)``.
    """

    nodes: list = field(default_factory=list)
    custom_edges: list[tuple] = field(default_factory=list)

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


# ── Public entrypoint ──────────────────────────────────────────────


def build_graph(
    repo_name: str,
    repo_url: str | None,
    parsed_files: list[ParsedFile],
) -> GraphBuild:
    """Turn a list of ``ParsedFile``s into nodes + custom edges.

    Lazy-imports cognee's DataPoint subclasses so a missing SDK
    install fails loudly here (with a clean error) instead of at
    process boot.
    """
    try:
        from cognee.shared.CodeGraphEntities import (
            ClassDefinition,
            CodeFile,
            FunctionDefinition,
            ImportStatement,
            Repository,
        )
    except ImportError as exc:
        raise RuntimeError(
            "Could not import cognee.shared.CodeGraphEntities. "
            "Activate the cognee venv and reinstall cognee. "
            f"Underlying error: {exc}"
        ) from exc

    build = GraphBuild()

    # Repository root node.
    repo_id = uuid5(NAMESPACE_OID, f"repo:{repo_name}")
    repo_path = repo_url or repo_name
    repo_node = Repository(id=repo_id, path=repo_path)
    build.nodes.append(repo_node)

    # First pass: emit CodeFile + symbol nodes, build the in-memory
    # symbol indexes the second pass uses to resolve names.
    file_by_path: dict[str, _FileBucket] = {}
    name_index: dict[str, list[str]] = {}  # symbol name -> [qualified_id]
    qualified_index: dict[str, _SymbolEntry] = {}

    for pf in parsed_files:
        bucket = _materialise_file(
            pf,
            repo_node=repo_node,
            CodeFile=CodeFile,
            FunctionDefinition=FunctionDefinition,
            ClassDefinition=ClassDefinition,
            ImportStatement=ImportStatement,
        )
        build.nodes.append(bucket.code_file)
        build.nodes.extend(bucket.symbols)
        build.nodes.extend(bucket.import_nodes)

        # ``part_of`` edge: CodeFile -> Repository.
        build.custom_edges.append(
            _edge(
                bucket.code_file.id,
                repo_node.id,
                "part_of",
                {"source_node_id": str(bucket.code_file.id),
                 "target_node_id": str(repo_node.id)},
            )
        )

        # ``defines`` edges: CodeFile -> each contained symbol.
        for sym_entry in bucket.entries:
            build.custom_edges.append(
                _edge(
                    bucket.code_file.id,
                    sym_entry.node.id,
                    "defines",
                    {
                        "source_node_id": str(bucket.code_file.id),
                        "target_node_id": str(sym_entry.node.id),
                    },
                )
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
        for imp_idx, imp in enumerate(pf.imports):
            target_path = _resolve_import_target(
                pf.relative_path, pf.language, imp.module, file_by_path
            )
            if target_path is None:
                build.counts_imports_unresolved += 1
                continue
            target_bucket = file_by_path[target_path]
            build.custom_edges.append(
                _edge(
                    bucket.code_file.id,
                    target_bucket.code_file.id,
                    "imports",
                    {
                        "source_node_id": str(bucket.code_file.id),
                        "target_node_id": str(target_bucket.code_file.id),
                        "module": imp.module,
                    },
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
                    # Already emitted this call edge — de-dup at the
                    # caller level so 10 invocations of the same
                    # helper produce one edge, not ten.
                    continue
                seen_targets.add(target.qualified)
                build.custom_edges.append(
                    _edge(
                        entry.node.id,
                        target.node.id,
                        "calls",
                        {
                            "source_node_id": str(entry.node.id),
                            "target_node_id": str(target.node.id),
                            "ambiguous": target.ambiguous,
                        },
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
                build.custom_edges.append(
                    _edge(
                        entry.node.id,
                        target.node.id,
                        "inherits",
                        {
                            "source_node_id": str(entry.node.id),
                            "target_node_id": str(target.node.id),
                        },
                    )
                )
                build.counts_inherits_resolved += 1

    # Third pass: richer-ontology entities (Tests / API routes /
    # Config keys). We do this after the call/import passes so the
    # symbol indexes are fully populated when we resolve test
    # targets and route handlers.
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

    # ── Defensive prune before handing the build to cognee ─────────
    #
    # 1. Self-loops (``source == target``). Recursive functions
    #    produce ``calls`` edges that loop back on themselves;
    #    circular imports can do the same; a class accidentally
    #    name-matching its own base produces a self ``inherits``.
    #    Kuzu/Ladybug's CSR adjacency builder has an
    #    UNREACHABLE_CODE assertion (``csr_node_group.cpp:416``)
    #    that fires on self-loops in certain layouts — and a
    #    self-loop is useless for impact-BFS anyway because the
    #    walker would just revisit the same node.
    # 2. Global ``(source, target, relationship_name)`` duplicates.
    #    The call resolver dedups within one caller's edge set, but
    #    nothing prevents two distinct file passes from emitting
    #    the exact same triple. Ladybug's CSR can choke on duplicate
    #    rows for the same relationship key.
    #
    # We do this in one chokepoint at the end so the per-call-site
    # appenders above stay readable and a single audit covers every
    # emitted edge type.
    seen_triples: set[tuple[str, str, str]] = set()
    deduped_edges: list[tuple] = []
    self_loops_dropped = 0
    duplicates_dropped = 0
    for edge in build.custom_edges:
        src, tgt, rel, _props = edge
        if src == tgt:
            self_loops_dropped += 1
            continue
        key = (str(src), str(tgt), rel)
        if key in seen_triples:
            duplicates_dropped += 1
            continue
        seen_triples.add(key)
        deduped_edges.append(edge)

    if self_loops_dropped or duplicates_dropped:
        logger.info(
            "[SYMBOLS] Pruned %d self-loop + %d duplicate edge(s) "
            "(from %d -> %d) before handing off to cognee.",
            self_loops_dropped,
            duplicates_dropped,
            len(build.custom_edges),
            len(deduped_edges),
        )

    build.custom_edges = deduped_edges

    return build


def _emit_test_route_config(
    *,
    build: GraphBuild,
    parsed_files: list[ParsedFile],
    file_by_path: dict[str, "_FileBucket"],
    name_index: dict[str, list[str]],
    qualified_index: dict[str, "_SymbolEntry"],
) -> None:
    """Emit TestSymbol / ApiRoute / ConfigKey nodes + their edges.

    Pulled into its own helper so :func:`build_graph` stays focused
    on the core code-structure pass. The ordering here matters:

    1. ConfigKey nodes are deduped per (dataset, key) so we always
       resolve a node id from a key string the same way.
    2. TestSymbol nodes are emitted per test method/function.
    3. ApiRoute nodes are emitted per route declaration.

    Edges:

    * ``tests``         — TestSymbol -> resolved production symbol or
                          CodeFile fallback.
    * ``serves``        — ApiRoute -> resolved handler symbol or
                          CodeFile fallback.
    * ``reads_config``  — FunctionDefinition -> ConfigKey.
    """
    # Per-dataset ConfigKey dedup table. Keyed by lowercased key
    # string so ``API_KEY`` and ``Api_Key`` collapse onto one node;
    # production code occasionally mixes casing for the same knob.
    config_nodes: dict[str, ConfigKey] = {}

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

            test_id = uuid5(
                NAMESPACE_OID, f"test:{entry.qualified}"
            )
            test_node = TestSymbol(
                id=test_id,
                name=parsed_sym.name,
                qualified_name=entry.qualified,
                framework=parsed_sym.test_framework,
                file_path=pf.relative_path,
                start_line=parsed_sym.start_line,
                end_line=parsed_sym.end_line,
                source_code=parsed_sym.source_code[:8_000],
            )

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
            if target_entry is not None:
                test_node.tests_symbol = target_entry.qualified
            build.nodes.append(test_node)
            build.counts_tests += 1

            # ``defines`` edge so the test node lives under the file
            # in the graph navigator, matching how production
            # symbols are attached.
            build.custom_edges.append(
                _edge(
                    bucket.code_file.id,
                    test_node.id,
                    "defines",
                    {
                        "source_node_id": str(bucket.code_file.id),
                        "target_node_id": str(test_node.id),
                    },
                )
            )

            # ``tests`` edge — production symbol when we resolved one,
            # CodeFile fallback otherwise (so impact still traverses
            # ``X -> file -> tests`` even when name resolution fails).
            if target_entry is not None:
                build.custom_edges.append(
                    _edge(
                        test_node.id,
                        target_entry.node.id,
                        "tests",
                        {
                            "source_node_id": str(test_node.id),
                            "target_node_id": str(target_entry.node.id),
                        },
                    )
                )
            else:
                build.custom_edges.append(
                    _edge(
                        test_node.id,
                        bucket.code_file.id,
                        "tests",
                        {
                            "source_node_id": str(test_node.id),
                            "target_node_id": str(bucket.code_file.id),
                            "unresolved_target": True,
                        },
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
                    cfg = ConfigKey(
                        id=uuid5(NAMESPACE_OID, f"config:{norm_key}"),
                        name=key,
                        key=key,
                    )
                    config_nodes[norm_key] = cfg
                    build.nodes.append(cfg)
                    build.counts_config_keys += 1
                build.custom_edges.append(
                    _edge(
                        entry.node.id,
                        cfg.id,
                        "reads_config",
                        {
                            "source_node_id": str(entry.node.id),
                            "target_node_id": str(cfg.id),
                            "key": key,
                        },
                    )
                )
                build.counts_reads_config += 1

        # ── ApiRoute nodes + ``serves`` edges ───────────────────
        for route in getattr(pf, "api_routes", []):
            route_id = uuid5(
                NAMESPACE_OID,
                f"route:{pf.relative_path}:{route.http_method}:{route.route_path}:{route.line}",
            )
            route_label = f"{route.http_method} {route.route_path}"
            route_node = ApiRoute(
                id=route_id,
                name=route_label,
                http_method=route.http_method,
                route_path=route.route_path,
                framework=route.framework,
                handler_symbol=None,
                file_path=pf.relative_path,
                line=route.line,
                source_code=route.source_snippet,
            )

            handler_entry: _SymbolEntry | None = None
            if route.handler_name:
                handler_entry = _resolve_call(
                    route.handler_name,
                    caller_file=pf,
                    file_by_path=file_by_path,
                    name_index=name_index,
                    qualified_index=qualified_index,
                )
            if handler_entry is not None:
                route_node.handler_symbol = handler_entry.qualified

            build.nodes.append(route_node)
            build.counts_routes += 1

            # File anchor so the route appears under its source file
            # in the graph navigator.
            build.custom_edges.append(
                _edge(
                    bucket.code_file.id,
                    route_node.id,
                    "defines",
                    {
                        "source_node_id": str(bucket.code_file.id),
                        "target_node_id": str(route_node.id),
                    },
                )
            )

            if handler_entry is not None:
                build.custom_edges.append(
                    _edge(
                        route_node.id,
                        handler_entry.node.id,
                        "serves",
                        {
                            "source_node_id": str(route_node.id),
                            "target_node_id": str(handler_entry.node.id),
                        },
                    )
                )
            else:
                build.custom_edges.append(
                    _edge(
                        route_node.id,
                        bucket.code_file.id,
                        "serves",
                        {
                            "source_node_id": str(route_node.id),
                            "target_node_id": str(bucket.code_file.id),
                            "unresolved_handler": True,
                        },
                    )
                )


# ── Internals ──────────────────────────────────────────────────────


@dataclass
class _SymbolEntry:
    """One resolved function/class with its qualified name + DataPoint."""

    qualified: str  # ``<relative_path>::<ClassName>.<symbol>`` etc.
    short_name: str  # just the leaf identifier
    kind: str  # "function" | "class"
    file_path: str
    parsed: object  # ParsedSymbol
    node: object  # FunctionDefinition | ClassDefinition
    ambiguous: bool = False


@dataclass
class _FileBucket:
    """All the per-file pieces produced during first-pass materialisation."""

    code_file: object
    symbols: list = field(default_factory=list)
    import_nodes: list = field(default_factory=list)
    entries: list[_SymbolEntry] = field(default_factory=list)


def _materialise_file(
    pf: ParsedFile,
    *,
    repo_node,
    CodeFile,
    FunctionDefinition,
    ClassDefinition,
    ImportStatement,
) -> _FileBucket:
    """First-pass: build the CodeFile + symbol DataPoints for one file."""
    file_id = uuid5(NAMESPACE_OID, f"file:{pf.relative_path}")
    code_file = CodeFile(
        id=file_id,
        name=os.path.basename(pf.relative_path),
        file_path=pf.relative_path,
        language=pf.language,
        source_code=pf.source_code[:200_000],  # extra hard cap for safety
        part_of=repo_node,
    )

    bucket = _FileBucket(code_file=code_file)

    # Classes first so methods can reference them via parent_class
    # below.
    for cls in pf.classes:
        qualified = f"{pf.relative_path}::{cls.name}"
        node = ClassDefinition(
            id=uuid5(NAMESPACE_OID, f"class:{qualified}"),
            name=cls.name,
            start_point=(cls.start_line, 0),
            end_point=(cls.end_line, 0),
            source_code=cls.source_code,
            file_path=pf.relative_path,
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
            qualified = (
                f"{pf.relative_path}::{func.parent_class}.{func.name}"
            )
        else:
            qualified = f"{pf.relative_path}::{func.name}"
        node = FunctionDefinition(
            id=uuid5(NAMESPACE_OID, f"func:{qualified}"),
            name=func.name,
            start_point=(func.start_line, 0),
            end_point=(func.end_line, 0),
            source_code=func.source_code,
            file_path=pf.relative_path,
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
        # We keep one ImportStatement node per import-line; it's
        # primarily for vector-search context (CodeSummary will pick
        # up the source_code) and for end-users browsing the graph.
        # The resolved file->file ``imports`` edge is what powers
        # impact analysis.
        bucket.import_nodes.append(
            ImportStatement(
                id=uuid5(
                    NAMESPACE_OID,
                    f"import:{pf.relative_path}:{imp.line}:{imp.module}",
                ),
                name=imp.module.rsplit(".", 1)[-1] if imp.module else "import",
                module=imp.module,
                start_point=(imp.line, 0),
                end_point=(imp.line, 0),
                source_code=f"{imp.module} ({', '.join(imp.names)})"
                if imp.names
                else imp.module,
                file_path=pf.relative_path,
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
    """Best-effort module-name -> repo-relative-path resolution.

    Each language gets its own strategy. None means "imports
    something outside the repo (stdlib / third-party) — drop it."
    """
    if not module:
        return None

    caller_dir = os.path.dirname(caller_rel).replace("\\", "/")

    if language == "python":
        # ``a.b.c`` -> ``a/b/c.py`` or ``a/b/c/__init__.py``.
        rel = module.replace(".", "/")
        candidates = [f"{rel}.py", f"{rel}/__init__.py"]
        for cand in candidates:
            if cand in file_by_path:
                return cand
        return None

    if language in ("javascript", "typescript"):
        return _resolve_js_module(caller_dir, module, file_by_path)

    if language == "java":
        # ``a.b.C`` -> ``**/C.java``. Walk the FQN tail and pick the
        # first file whose path ends in ``/C.java``.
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
    """Best-effort JS/TS module path resolution.

    Handles relative imports (``./foo``, ``../bar/baz``) by joining
    against the caller's directory and trying common file
    extensions and ``index`` fallbacks. Bare specifiers (``react``,
    ``@scope/pkg``) are treated as third-party and return None.
    """
    if not (module.startswith("./") or module.startswith("../") or module.startswith("/")):
        # Bare specifier — third-party.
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
    """Best-effort callee-name -> _SymbolEntry resolution.

    Priority:
      1. Same-file match (most common, never ambiguous).
      2. Imports of the caller's file (use the import to scope the
         search to the imported file's symbols).
      3. Repo-wide unique match.
      4. Repo-wide first match (flag as ambiguous).
    """
    candidates_in_file: list[str] = []
    for entry in file_by_path[caller_file.relative_path].entries:
        if entry.short_name == callee:
            candidates_in_file.append(entry.qualified)
    if candidates_in_file:
        return _resolve_to_entry(
            candidates_in_file, qualified_index, ambiguous=False
        )

    # Imports-scoped match: for each imports edge the caller has,
    # look at the imported file's defined symbols.
    imported_targets = _imported_files(
        caller_file, file_by_path
    )
    for target_path in imported_targets:
        for entry in file_by_path[target_path].entries:
            if entry.short_name == callee:
                return entry

    # Repo-wide.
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
    # Same-file class match.
    for entry in file_by_path[caller_file.relative_path].entries:
        if entry.kind == "class" and entry.short_name == base_name:
            return entry

    # Imports of the caller's file.
    for target_path in _imported_files(caller_file, file_by_path):
        for entry in file_by_path[target_path].entries:
            if entry.kind == "class" and entry.short_name == base_name:
                return entry

    # Repo-wide first class match.
    for qualified in name_index.get(base_name, []):
        entry = file_by_path  # placeholder so mypy is happy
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
                # Don't mutate the shared entry — clone the flag onto
                # the returned reference so the edge picks it up.
                entry_flagged = _SymbolEntry(
                    qualified=entry.qualified,
                    short_name=entry.short_name,
                    kind=entry.kind,
                    file_path=entry.file_path,
                    parsed=entry.parsed,
                    node=entry.node,
                    ambiguous=True,
                )
                return entry_flagged
            return entry
    return None


def _edge(source_id, target_id, relationship: str, props: dict) -> tuple:
    """Pack a tuple in the shape cognee's graph adapter accepts."""
    base = {"relationship_name": relationship}
    base.update(props)
    return (source_id, target_id, relationship, base)
