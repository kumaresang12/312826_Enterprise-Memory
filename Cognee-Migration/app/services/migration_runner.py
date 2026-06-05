"""Runs a Postgres / SQLite → cognee-graph migration.

The actual heavy lifting is done by cognee's
``migrate_relational_database`` task. This module owns everything
*around* that call:

* Resolving the service-account user (so the resulting dataset is
  owned by the same identity Cognee-Service authenticates as).
* Finding-or-creating the named dataset with full ACL permissions
  granted to that user.
* Mutating cognee's :func:`get_migration_config` singleton with the
  caller-supplied DB connection (under ``MIGRATION_LOCK`` because
  the config is global).
* Scoping the migration to the dataset's per-dataset graph/vector
  stores via :func:`set_database_global_context_variables`.
* Re-reading the resulting graph to assemble a useful response
  (table list + node/edge counts).

Everything below is intentionally written so a misconfigured cognee
env raises a clear error at the first SDK call inside the lock,
rather than corrupting global state mid-migration.
"""

from __future__ import annotations

import logging
from typing import Any

from app.dependencies import MIGRATION_LOCK, get_service_account_user
from app.models.requests import MigrateRequest
from app.models.responses import MigrateResponse

logger = logging.getLogger(__name__)


async def run_migration(req: MigrateRequest) -> MigrateResponse:
    """Execute a relational-DB → graph migration end-to-end.

    Synchronous from the HTTP caller's perspective — the request
    hangs until cognee finishes (which can take seconds-to-minutes
    depending on row count). A future iteration can wrap this in a
    background task with a polling endpoint; the rest of the surface
    won't need to change.
    """
    _validate_db_connection(req)

    # Imported here so the FastAPI process can start even when cognee
    # is in a half-broken state. The first migrate request will
    # then surface a clean ImportError instead of crashing boot.
    try:
        from cognee.context_global_variables import (
            set_database_global_context_variables,
        )
        from cognee.infrastructure.databases.graph import get_graph_engine
        from cognee.infrastructure.databases.relational.config import (
            get_migration_config,
        )
        from cognee.infrastructure.databases.relational.get_migration_relational_engine import (
            get_migration_relational_engine,
        )
        from cognee.modules.data.methods import (
            create_authorized_dataset,
            get_authorized_dataset_by_name,
        )
        # NOTE: we deliberately import migrate_relational_database
        # from OUR _cognee_patches module, not from cognee. Cognee's
        # upstream implementation builds row-fetch SQL with unquoted
        # identifiers and fails on any mixed-case Postgres table
        # (LiteLLM, Prisma, Hibernate, …). Our version uses quoted
        # identifiers everywhere user data is referenced. See
        # app/_cognee_patches.py for the full story.
        from app._cognee_patches import migrate_relational_database
    except ImportError as exc:
        # By far the most common deployment mistake for this service:
        # it was started from the Cognee-Service venv (which has
        # fastapi + httpx but NOT cognee) instead of the cognee venv.
        # Pretty-print the fix so the operator doesn't have to dig
        # through the README on a hot path.
        raise RuntimeError(
            "Could not import the cognee SDK — Cognee-Migration is "
            "running in a venv that doesn't have it installed. Activate "
            "the cognee venv (typically "
            "C:\\Projects\\Reinv.AI\\cognee\\.venv\\Scripts\\Activate.ps1) "
            "and restart `python -m app.main`. Underlying error: "
            f"{exc}"
        ) from exc

    # Sanity check: the migrate_relational_database we just imported
    # MUST be ours, not cognee's. If someone refactors this file in
    # the future and accidentally re-imports the broken upstream
    # function from cognee.tasks.ingestion.migrate_relational_database,
    # we'd silently regress to "relation does not exist" errors on
    # mixed-case Postgres tables. Fail fast here instead.
    if migrate_relational_database.__module__ != "app._cognee_patches":
        raise RuntimeError(
            "migrate_relational_database is not the override version "
            f"(module={migrate_relational_database.__module__}). "
            "Re-import from app._cognee_patches, not from cognee."
        )

    user = await get_service_account_user()

    # We hold the global lock for the entire SDK section: mutating
    # ``get_migration_config()`` (an lru_cache'd singleton),
    # ``create_relational_engine`` (lru_cache keyed on connection
    # params), and the per-dataset ContextVar setup must all happen
    # atomically with respect to a second concurrent migration. The
    # lock is process-wide; if you ever scale this out, partition by
    # ``(host, db_name)`` instead.
    async with MIGRATION_LOCK:
        dataset = await get_authorized_dataset_by_name(
            req.dataset_name, user, "write"
        )
        if dataset is None:
            logger.info(
                "[MIGRATE] Creating new dataset %s for user %s",
                req.dataset_name,
                user.id,
            )
            dataset = await create_authorized_dataset(req.dataset_name, user)
        else:
            logger.info(
                "[MIGRATE] Re-using existing dataset %s (id=%s) — "
                "migration will append into the same graph",
                req.dataset_name,
                dataset.id,
            )

        # Stuff caller-supplied connection params into cognee's
        # singleton migration config. Direct attribute assignment is
        # the documented way — see
        # https://docs.cognee.ai/examples/relational-db-migration.
        migration_config = get_migration_config()
        migration_config.migration_db_provider = req.db_provider
        if req.db_provider == "postgres":
            migration_config.migration_db_host = req.db_host
            migration_config.migration_db_port = (
                str(req.db_port) if req.db_port is not None else None
            )
            migration_config.migration_db_username = req.db_username
            migration_config.migration_db_password = req.db_password
            migration_config.migration_db_name = req.db_name
            migration_config.migration_db_path = None
        else:  # sqlite
            migration_config.migration_db_path = req.db_path
            migration_config.migration_db_name = req.db_name
            migration_config.migration_db_host = None
            migration_config.migration_db_port = None
            migration_config.migration_db_username = None
            migration_config.migration_db_password = None

        logger.info(
            "[MIGRATE] Starting migration provider=%s db=%s schema_only=%s "
            "dataset=%s (id=%s)",
            req.db_provider,
            req.db_name,
            req.schema_only,
            req.dataset_name,
            dataset.id,
        )

        # ``async with`` (NOT ``await``) is the modern, non-deprecated
        # form — it releases the per-dataset queue slot on exit.
        async with set_database_global_context_variables(dataset.id, user.id):
            engine = get_migration_relational_engine()
            schema = await engine.extract_schema()
            all_tables = (
                sorted(schema.keys()) if isinstance(schema, dict) else []
            )
            logger.info(
                "[MIGRATE] Extracted schema with %d table(s): %s",
                len(all_tables),
                all_tables[:20] + (["…"] if len(all_tables) > 20 else []),
            )

            # Apply caller-supplied table allow-list (if any). We
            # filter the schema dict BEFORE calling cognee/our
            # override so neither has to know about the allow-list
            # — keeps the contract with cognee untouched.
            if req.tables:
                requested = set(req.tables)
                schema_dict = (
                    schema if isinstance(schema, dict) else {}
                )
                schema = {
                    name: details
                    for name, details in schema_dict.items()
                    if name in requested
                }
                missing = sorted(requested - set(schema.keys()))
                if missing:
                    raise ValueError(
                        "These tables were requested but were not in "
                        "the extracted schema: "
                        + ", ".join(repr(m) for m in missing)
                        + ". Available table names (first 20): "
                        + ", ".join(all_tables[:20])
                        + ("…" if len(all_tables) > 20 else "")
                    )
                tables = sorted(schema.keys())
                logger.info(
                    "[MIGRATE] Filtered to %d table(s) via allow-list: %s",
                    len(tables),
                    tables,
                )
            else:
                tables = all_tables

            graph = await get_graph_engine()
            nodes, edges = await migrate_relational_database(
                graph,
                schema=schema,
                schema_only=req.schema_only,
            )

    # ``nodes`` / ``edges`` returned from ``migrate_relational_database``
    # come from ``graph.get_graph_data()`` — but the shape varies a
    # bit between graph backends. Be defensive with len() so the
    # response stays useful even if the adapter returns a generator.
    nodes_count = _safe_len(nodes)
    edges_count = _safe_len(edges)

    logger.info(
        "[MIGRATE] Done — dataset=%s nodes=%d edges=%d",
        req.dataset_name,
        nodes_count,
        edges_count,
    )

    return MigrateResponse(
        dataset_name=req.dataset_name,
        dataset_id=str(dataset.id),
        nodes_count=nodes_count,
        edges_count=edges_count,
        tables=tables,
    )


def _validate_db_connection(req: MigrateRequest) -> None:
    """Surface a clear 400 before we touch any cognee SDK state.

    We don't want a malformed Postgres request to leak halfway into
    cognee's lru-cached engine factory — it would poison the cache
    for the lifetime of the process.
    """
    if req.db_provider == "postgres":
        missing = [
            field
            for field in ("db_host", "db_port", "db_name")
            if not getattr(req, field)
        ]
        if missing:
            raise ValueError(
                "Postgres migration requires "
                + ", ".join(missing)
                + ". Got: "
                + repr({k: getattr(req, k) for k in missing})
            )
    elif req.db_provider == "sqlite":
        if not req.db_name:
            raise ValueError("SQLite migration requires db_name.")
    else:
        raise ValueError(f"Unsupported db_provider: {req.db_provider!r}")


def _safe_len(seq: Any) -> int:
    try:
        return len(seq)
    except TypeError:
        return sum(1 for _ in seq) if seq is not None else 0
