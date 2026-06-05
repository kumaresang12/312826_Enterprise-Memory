"""Cognee SDK overrides that bypass known-broken upstream code.

Why "bypass" instead of "monkey-patch"
--------------------------------------

We originally tried to monkey-patch
``cognee.tasks.ingestion.migrate_relational_database.complete_database_ingestion``
via ``setattr``. That **looked** applied (the assertion checking
``__module__`` passed, the [PATCH] log lines fired) but the unpatched
function still executed at request time — Postgres kept seeing the
unquoted identifier and erroring out. Probable cause: cognee or one
of its plugins re-imports / rebinds the symbol after our patch runs,
or the call resolves via a path other than the module global we
patched. Rather than spelunk through cognee's import graph forever,
we now own the call ourselves.

This module exports a drop-in replacement,
:func:`migrate_relational_database`, that:

1. Builds row-fetch SQL with **quoted identifiers** so mixed-case
   Postgres tables (LiteLLM, Prisma, Hibernate, Django with
   ``Meta.db_table``) actually resolve.
2. Skips orphan FK references with a debug log instead of aborting
   the whole migration on the first dangling row.
3. Re-uses cognee's downstream batch graph writes
   (``add_nodes`` / ``add_edges`` / ``index_data_points`` /
   ``index_graph_edges``) and its ``schema_only_ingestion`` so we
   don't drift from the rest of the SDK's data model.

``migration_runner.py`` imports this ``migrate_relational_database``
directly. Cognee's broken version is never on the call path.

Note on cognee version skew
---------------------------

If cognee changes the contract of ``index_data_points`` /
``index_graph_edges`` / ``graph_db.add_nodes`` / etc., this module
will break loudly with an ``AttributeError`` or signature mismatch
at first request — that's intentional. We'd rather you find out at
the first migrate than silently lose graph edges.
"""

from __future__ import annotations

import logging
from typing import Any
from uuid import NAMESPACE_OID, uuid5

logger = logging.getLogger(__name__)


def apply_all() -> None:
    """Apply boot-time patches that this process needs.

    Currently:

    * Logs a confirmation line for the bypass of cognee's broken
      ``migrate_relational_database`` (this module exports a
      drop-in replacement that ``migration_runner.py`` imports
      directly, so no monkey-patch is needed there).
    * Wraps ``litellm.aembedding`` (and the sync ``litellm.embedding``
      twin) to strip the ``dimensions`` kwarg before the call. This
      is the same fix ``run_upstream_cognee.py`` applies for the
      Cognee-Service / upstream process; Cognee-Migration runs
      cognee + litellm in-process, so it needs its own copy.

    Idempotent — safe to call multiple times. The litellm patch
    attaches a marker attribute and short-circuits on the second
    call.
    """
    logger.info(
        "[OVERRIDE] cognee migrate_relational_database bypass is "
        "active — migration_runner uses app._cognee_patches."
        "migrate_relational_database, NOT the upstream version."
    )
    _apply_litellm_dimensions_patch()


def _apply_litellm_dimensions_patch() -> None:
    """Strip ``dimensions=`` from litellm embedding calls.

    Why
    ---
    Cognee's ``LiteLLMEmbeddingEngine`` always passes
    ``dimensions=<embed_dim>`` to ``litellm.aembedding``. LiteLLM's
    OpenAI-compatibility validator rejects ``dimensions`` for any
    model whose name doesn't pattern-match ``text-embedding-3-*``
    (it's a hardcoded allow-list in litellm). That kills every
    embedding call routed through our LiteLLM proxy with the
    ``openai/cohere.embed-multilingual-v3`` model id, with this
    error:

        litellm.UnsupportedParamsError: Setting dimensions is not
        supported for OpenAI `text-embedding-3` and later models.

    The hint litellm prints ("set litellm.drop_params = True") does
    NOT actually work — cognee's engine builds the kwargs dict
    explicitly, so litellm sees ``dimensions`` as a required user
    parameter and refuses to drop it.

    We do the drop ourselves: wrap ``litellm.aembedding`` (and the
    sync ``embedding``) so the kwarg is removed before the inner
    function ever sees it.

    Idempotent
    ----------
    A marker attribute (``_dim_strip_patched=True``) on the patched
    callable prevents double-wrapping when ``apply_all`` is invoked
    more than once per process (boot + startup hook).
    """
    try:
        import litellm  # type: ignore
    except ImportError:
        logger.error(
            "[PATCH/LITELLM] litellm is not importable — is the "
            "cognee venv active? Run "
            "C:\\Projects\\Reinv.AI\\cognee\\.venv\\Scripts\\Activate.ps1 "
            "first."
        )
        return

    # Async path — this is the one cognee actually calls.
    if not getattr(litellm.aembedding, "_dim_strip_patched", False):
        _original_aembedding = litellm.aembedding

        async def _patched_aembedding(*args: Any, **kwargs: Any) -> Any:
            kwargs.pop("dimensions", None)
            return await _original_aembedding(*args, **kwargs)

        _patched_aembedding._dim_strip_patched = True  # type: ignore[attr-defined]
        _patched_aembedding.__wrapped__ = _original_aembedding  # type: ignore[attr-defined]
        litellm.aembedding = _patched_aembedding
        logger.info(
            "[PATCH/LITELLM] wrapped litellm.aembedding to strip "
            "the unsupported 'dimensions' kwarg before each call."
        )

    # Sync path — belt-and-suspenders in case any cognee codepath
    # (or its dependencies) ever falls back to the sync API.
    if hasattr(litellm, "embedding") and not getattr(
        litellm.embedding, "_dim_strip_patched", False
    ):
        _original_embedding = litellm.embedding

        def _patched_embedding(*args: Any, **kwargs: Any) -> Any:
            kwargs.pop("dimensions", None)
            return _original_embedding(*args, **kwargs)

        _patched_embedding._dim_strip_patched = True  # type: ignore[attr-defined]
        _patched_embedding.__wrapped__ = _original_embedding  # type: ignore[attr-defined]
        litellm.embedding = _patched_embedding
        logger.info(
            "[PATCH/LITELLM] wrapped litellm.embedding (sync) to "
            "strip the unsupported 'dimensions' kwarg before each call."
        )


async def migrate_relational_database(
    graph_db,
    schema,
    migrate_column_data: bool = True,
    schema_only: bool = False,
):
    """Drop-in replacement for cognee's ``migrate_relational_database``.

    Identical semantics to upstream:

      * For ``schema_only=True``, delegates to cognee's
        ``schema_only_ingestion`` (that path doesn't query user data,
        so the quoted-identifier bug doesn't affect it).
      * Otherwise, calls our :func:`_complete_database_ingestion`
        which is byte-for-byte equivalent to upstream **except**
        every SQL identifier is wrapped in ``"…"``.
      * Dedupes the edge list, batch-writes nodes and edges, then
        indexes both for vector search.
      * Returns whatever ``graph_db.get_graph_data()`` returns —
        same response shape callers already consume.

    Imports are done lazily so importing this module never requires
    cognee to be importable at app boot. ``apply_all()`` is the only
    boot-time hook and it doesn't touch cognee.
    """
    # Lazy SDK imports — see module docstring for why this isn't at
    # module top-level.
    from cognee.tasks.ingestion.migrate_relational_database import (
        schema_only_ingestion,
    )
    from cognee.tasks.storage.index_data_points import index_data_points
    from cognee.tasks.storage.index_graph_edges import index_graph_edges

    if schema_only:
        logger.info("[OVERRIDE/MIGRATE] schema_only=True — skipping row scan")
        node_mapping, edge_mapping = await schema_only_ingestion(schema)
    else:
        node_mapping, edge_mapping = await _complete_database_ingestion(
            schema, migrate_column_data
        )

    # Per-type breakdown so we can see what schema_only_ingestion
    # actually produced. Useful when cognee silently drops node
    # types between add_nodes() and get_graph_data().
    type_counts: dict[str, int] = {}
    for n in node_mapping.values():
        t = getattr(n, "type", type(n).__name__)
        type_counts[t] = type_counts.get(t, 0) + 1
    logger.info(
        "[OVERRIDE/PHASE] Writing %d node(s) to graph store — breakdown: %s",
        len(node_mapping),
        ", ".join(f"{k}={v}" for k, v in sorted(type_counts.items())),
    )
    await graph_db.add_nodes(list(node_mapping.values()))

    deduped_edges = _remove_duplicate_edges(edge_mapping)
    logger.info(
        "[OVERRIDE/PHASE] Writing %d edge(s) to graph store "
        "(%d duplicate(s) removed)…",
        len(deduped_edges),
        len(edge_mapping) - len(deduped_edges),
    )
    await graph_db.add_edges(deduped_edges)

    logger.info(
        "[OVERRIDE/PHASE] Indexing data-point embeddings "
        "(may take a while on large graphs)…"
    )
    await index_data_points(list(node_mapping.values()))

    logger.info("[OVERRIDE/PHASE] Indexing graph-edge embeddings…")
    await index_graph_edges()

    logger.info(
        "[OVERRIDE/MIGRATE] DONE — node_count=%d edge_count=%d",
        len(node_mapping),
        len(deduped_edges),
    )

    # Read-back diagnostics. Cognee 1.1's get_graph_data sometimes
    # returns a per-type subset (e.g. only TableType / SchemaTable
    # nodes) even when we just persisted DatabaseSchema /
    # SchemaRelationship too. Surface that asymmetry so callers can
    # decide whether to query the engine directly.
    result = await graph_db.get_graph_data()
    try:
        nodes_back, edges_back = result if isinstance(result, tuple) else (
            (result or {}).get("nodes", []),
            (result or {}).get("edges", []),
        )
        readback_counts: dict[str, int] = {}
        for n in nodes_back or []:
            t = None
            if isinstance(n, dict):
                t = n.get("type") or (n.get("properties") or {}).get("type")
            else:
                t = getattr(n, "type", type(n).__name__)
            t = t or "?"
            readback_counts[t] = readback_counts.get(t, 0) + 1
        logger.info(
            "[OVERRIDE/READBACK] get_graph_data returned %d node(s) / "
            "%d edge(s) — breakdown: %s",
            len(nodes_back or []),
            len(edges_back or []),
            ", ".join(f"{k}={v}" for k, v in sorted(readback_counts.items()))
            or "<empty>",
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "[OVERRIDE/READBACK] could not introspect get_graph_data "
            "result (%s); returning as-is",
            exc,
        )
    return result


def _remove_duplicate_edges(edge_mapping):
    """Identical to upstream's nested ``_remove_duplicate_edges``.

    Copied here (instead of importing) so we don't depend on a
    nested function in cognee that may move or change signature.
    """
    seen = set()
    unique = []
    for tup in edge_mapping:
        source_id, target_id, rel_name, rel_dict = tup
        rel_dict_hashable = frozenset(sorted(rel_dict.items()))
        hashable_tup = (source_id, target_id, rel_name, rel_dict_hashable)
        if hashable_tup not in seen:
            seen.add(hashable_tup)
            unique.append(tup)
    return unique


async def _complete_database_ingestion(schema, migrate_column_data):
    """The actual fix.

    Differences vs. cognee's upstream ``complete_database_ingestion``:

    * ``SELECT * FROM {t};`` → ``SELECT * FROM "{t}";``
    * The FK JOIN's table names, primary-key column, FK column, and
      ref column are all wrapped in ``"…"``.
    * The FK loop logs-and-skips orphan source / target rows instead
      of raising ``KeyError`` (LiteLLM's schema has a few naturally
      orphaned references).

    Everything else (node construction, edge mapping, primary-key
    handling, column-value emission) is byte-for-byte upstream so
    the downstream graph + vector pipeline keeps working unchanged.
    """
    # Lazy SDK imports — same reasoning as the outer function.
    from sqlalchemy import text
    from cognee.modules.engine.models import ColumnValue, TableRow, TableType
    from cognee.infrastructure.databases.relational.get_migration_relational_engine import (  # noqa: E501
        get_migration_relational_engine,
    )

    engine = get_migration_relational_engine()
    node_mapping = {}
    edge_mapping = []
    total_tables = len(schema)
    async with engine.engine.begin() as cursor:
        # First, create table type nodes for all tables
        for idx, (table_name, details) in enumerate(schema.items(), start=1):
            table_node = TableType(
                id=uuid5(NAMESPACE_OID, name=table_name),
                name=table_name,
                description=(
                    f'Relational database table with the following name: '
                    f'"{table_name}".'
                ),
            )
            node_mapping[table_name] = table_node

            # PATCH: quote the identifier so mixed-case names survive
            # Postgres' lowercase-folding rules.
            sql = f'SELECT * FROM "{table_name}";'
            logger.info(
                "[OVERRIDE/TABLE] (%d/%d) fetching rows for %s …",
                idx,
                total_tables,
                table_name,
            )
            rows_result = await cursor.execute(text(sql))
            rows = rows_result.fetchall()
            logger.info(
                "[OVERRIDE/TABLE] (%d/%d) %s → %d row(s); "
                "building nodes…",
                idx,
                total_tables,
                table_name,
                len(rows),
            )

            for row in rows:
                row_properties = {
                    col["name"]: row[idx]
                    for idx, col in enumerate(details["columns"])
                }

                if not details["primary_key"]:
                    primary_key_col = details["columns"][0]["name"]
                    primary_key_value = row_properties[primary_key_col]
                else:
                    primary_key_col = details["primary_key"]
                    primary_key_value = row_properties[primary_key_col]

                node_id = f"{table_name}:{primary_key_value}"

                row_node = TableRow(
                    id=uuid5(NAMESPACE_OID, name=node_id),
                    name=node_id,
                    is_a=table_node,
                    properties=str(row_properties),
                    description=(
                        f'Row in relational database table from the '
                        f'table with the name: "{table_name}" with the '
                        f'following row data {str(row_properties)} '
                        f'where the dictionary key value is the column '
                        f'name and the value is the column value. This '
                        f'row has the id of: {node_id}'
                    ),
                )

                node_mapping[node_id] = row_node

                edge_mapping.append(
                    (
                        row_node.id,
                        table_node.id,
                        "is_part_of",
                        dict(
                            relationship_name="is_part_of",
                            source_node_id=row_node.id,
                            target_node_id=table_node.id,
                        ),
                    )
                )

                if migrate_column_data:
                    foreign_keys = [
                        fk["ref_column"]
                        for fk in details.get("foreign_keys", [])
                    ]
                    for key, value in row_properties.items():
                        if key is primary_key_col or key in foreign_keys:
                            continue

                        column_node_id = f"{table_name}:{key}:{value}"
                        column_node = ColumnValue(
                            id=uuid5(NAMESPACE_OID, name=column_node_id),
                            name=column_node_id,
                            properties=f"{key} {value} {table_name}",
                            description=(
                                f"column from relational database "
                                f"table={table_name}. Column name={key} "
                                f"and value={value}. This column has "
                                f"the following ID: {column_node_id}"
                            ),
                        )
                        node_mapping[column_node_id] = column_node

                        edge_mapping.append(
                            (
                                row_node.id,
                                column_node.id,
                                key,
                                dict(
                                    relationship_name=key,
                                    source_node_id=row_node.id,
                                    target_node_id=column_node.id,
                                ),
                            )
                        )

        logger.info(
            "[OVERRIDE/PHASE] Row scan complete: %d node(s) so far. "
            "Resolving foreign-key edges…",
            len(node_mapping),
        )

        # Process foreign key relationships after all nodes exist
        for table_name, details in schema.items():
            for fk in details.get("foreign_keys", []):
                alias_1 = f"{table_name}_e1"
                alias_2 = f"{fk['ref_table']}_e2"

                if not details["primary_key"]:
                    primary_key_col = details["columns"][0]["name"]
                else:
                    primary_key_col = details["primary_key"]

                # PATCH: quote every identifier that originates from
                # the user's schema. Aliases stay unquoted — we
                # generate them ourselves and keep them lowercase /
                # ASCII-safe (alphanumeric + underscore).
                fk_sql = (
                    f'SELECT {alias_1}."{primary_key_col}" AS source_id, '
                    f'{alias_2}."{fk["ref_column"]}" AS ref_value '
                    f'FROM "{table_name}" AS {alias_1} '
                    f'JOIN "{fk["ref_table"]}" AS {alias_2} '
                    f'ON {alias_1}."{fk["column"]}" '
                    f'= {alias_2}."{fk["ref_column"]}";'
                )
                logger.debug("[OVERRIDE/SQL/FK] %s", fk_sql)
                fk_result = await cursor.execute(text(fk_sql))
                relations = fk_result.fetchall()

                for source_id, ref_value in relations:
                    source_node_id = f"{table_name}:{source_id}"
                    target_node_id = f"{fk['ref_table']}:{ref_value}"

                    # Defensive: skip FK rows pointing at a row we
                    # never ingested. Upstream raises KeyError here;
                    # we log-and-continue so one orphan doesn't
                    # abort the whole migration.
                    if source_node_id not in node_mapping:
                        logger.debug(
                            "[OVERRIDE/FK] skip orphan source %s",
                            source_node_id,
                        )
                        continue
                    if target_node_id not in node_mapping:
                        logger.debug(
                            "[OVERRIDE/FK] skip orphan target %s",
                            target_node_id,
                        )
                        continue

                    source_node = node_mapping[source_node_id]
                    target_node = node_mapping[target_node_id]

                    edge_mapping.append(
                        (
                            source_node.id,
                            target_node.id,
                            fk["column"],
                            dict(
                                source_node_id=source_node.id,
                                target_node_id=target_node.id,
                                relationship_name=fk["column"],
                            ),
                        )
                    )
        return node_mapping, edge_mapping
