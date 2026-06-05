"""Request bodies for Cognee-Migration."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class MigrateRequest(BaseModel):
    """Trigger a relational-DB → cognee-graph migration.

    Mirrors the env-var contract documented at
    https://docs.cognee.ai/examples/relational-db-migration but lifts
    every field into the request body so multiple migrations against
    different DBs can run from a single Cognee-Migration process
    without env-var thrash.

    The ``dataset_name`` is the cognee dataset that will own the
    resulting nodes + edges. Re-running with the same name will
    *append* into the same dataset rather than create a second
    parallel one — this matches cognee's own ingestion semantics
    and lets you iterate on a DB schema without piling up orphans.
    """

    dataset_name: str = Field(
        ...,
        min_length=1,
        max_length=120,
        description=(
            "Human-readable cognee dataset name. Becomes the key used "
            "everywhere downstream (datasets list, /graph/data, "
            "Cognee-Service /search)."
        ),
    )

    # ── Source DB connection ───────────────────────────────────────
    # ``postgres`` is the primary target for the test page; ``sqlite``
    # is kept as an escape hatch (cognee supports it) but the UI
    # doesn't surface it by default.
    db_provider: Literal["postgres", "sqlite"] = "postgres"

    # Postgres path (required when provider == postgres). All optional
    # at the schema level so an SQLite request validates too; the
    # runner enforces "postgres needs host+port+db_name" at call
    # time with a clear error.
    db_host: str | None = None
    db_port: int | None = 5432
    db_username: str | None = None
    db_password: str | None = None
    db_name: str | None = None

    # SQLite path — directory + filename (cognee's own convention).
    # Ignored when provider == postgres.
    db_path: str | None = None

    schema_only: bool = Field(
        default=False,
        description=(
            "When true, only structural metadata (DatabaseSchema, "
            "SchemaTable, SchemaRelationship) is ingested — no row "
            "nodes. Useful for exploring large DBs without paying the "
            "embedding cost of every row."
        ),
    )

    # ── Table allow-list ──────────────────────────────────────────
    # Lets the operator scope a migration to one or a handful of
    # tables, which is the only practical way to demo / debug a
    # full-data (row-level) migration. Migrating an entire 41-table
    # production schema with rows + column-values can produce 50k+
    # nodes — past the point any browser-side force-layout can
    # render usefully. Restricting to e.g. ``LiteLLM_TeamTable``
    # keeps the resulting graph at ~50–200 nodes: a real,
    # presentable picture of rows, columns, and FK arrows.
    #
    # ``None`` (the default) means "migrate every table in the
    # extracted schema" — preserves the existing behaviour for any
    # caller that doesn't supply this field. An empty list is
    # treated identically to ``None`` for the same reason; we never
    # silently migrate "nothing" because that'd be confusing.
    tables: list[str] | None = Field(
        default=None,
        description=(
            "Optional allow-list of source-table names to migrate. "
            "When set, every other table extracted from the source "
            "DB is skipped before migrate_relational_database is "
            "called. Matched case-sensitively against the keys "
            "cognee's schema-extractor produces (which preserves "
            "the DB's original case)."
        ),
    )

    @field_validator("tables", mode="before")
    @classmethod
    def _normalise_tables(cls, value: object) -> list[str] | None:
        """Accept both a list and a comma-separated string from the UI.

        The test-graph page passes a plain comma-separated text input
        for usability; FastAPI/pydantic clients hit the JSON list
        path directly. Coercing here keeps both shapes working
        without forcing the UI to do its own splitting + JSON-encode
        dance.
        """
        if value is None:
            return None
        if isinstance(value, str):
            parts = [p.strip() for p in value.split(",")]
            parts = [p for p in parts if p]
            return parts or None
        if isinstance(value, (list, tuple)):
            parts = [str(v).strip() for v in value if str(v).strip()]
            return parts or None
        raise ValueError(
            "`tables` must be a list of strings or a comma-separated "
            "string."
        )
