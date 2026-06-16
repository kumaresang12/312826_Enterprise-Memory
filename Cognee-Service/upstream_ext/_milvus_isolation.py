"""Shared Milvus per-dataset isolation strategy (database vs collection).

cognee's multi-tenant routing builds a per-dataset vector engine whose
``database_name`` is the dataset token (``ds_<uuid>``, produced by
``MilvusDatasetDatabaseHandler``). Two strategies map that token onto Milvus,
selected by the ``MILVUS_DATASET_ISOLATION`` env var:

* ``collection`` (default) - ALL datasets share ONE Milvus database
  (``MILVUS_DATABASE``, default ``default``); each dataset's collections are
  prefixed with ``ds_<uuid>__``. Avoids Milvus's max-database cap (~64 by
  default) and scales on the much higher per-instance collection limit.

* ``database`` - each dataset gets its OWN Milvus database (``ds_<uuid>``);
  collection names are cognee's defaults. Strongest (namespace) isolation but
  bounded by the database cap.

The same number of collections exists either way (one set per dataset); the
modes differ only in whether those collections are grouped into many databases
or namespaced by a prefix inside one database.

Both Milvus adapters (gRPC and REST) own a :class:`NamingStrategy` that
resolves, per call, the effective database and the physical collection name.
The dataset-database handler stays mode-agnostic: it always returns the
``ds_<uuid>`` token, and ``create_database_if_missing`` / ``prune`` /
``drop_database`` on the adapter do the right thing for the active mode.
"""

from __future__ import annotations

import os
import re

ISOLATION_DATABASE = "database"
ISOLATION_COLLECTION = "collection"
_DEFAULT_DB = "default"


def sanitize_identifier(name: str | None) -> str:
    """Coerce a name into a valid Milvus database/collection identifier.

    Milvus identifiers allow only letters/digits/underscores and must start
    with a letter or underscore. Empty/None -> ``default``. Dataset ids (UUIDs
    with hyphens) become ``ds_<...>`` via the handler; we sanitize here too as
    a safety net.
    """
    if not name:
        return _DEFAULT_DB
    safe = re.sub(r"[^A-Za-z0-9_]", "_", str(name))
    if not safe:
        return _DEFAULT_DB
    if not (safe[0].isalpha() or safe[0] == "_"):
        safe = f"db_{safe}"
    return safe[:255]


def isolation_mode() -> str:
    """Active isolation mode from ``MILVUS_DATASET_ISOLATION`` (default collection)."""
    mode = os.getenv("MILVUS_DATASET_ISOLATION", ISOLATION_COLLECTION).strip().lower()
    return ISOLATION_DATABASE if mode == ISOLATION_DATABASE else ISOLATION_COLLECTION


def shared_database() -> str:
    """Shared Milvus database used in collection mode (``MILVUS_DATABASE``)."""
    return sanitize_identifier(os.getenv("MILVUS_DATABASE", _DEFAULT_DB))


class NamingStrategy:
    """Resolves the effective Milvus database + collection names for one adapter
    instance, given the dataset token cognee passed as ``database_name``."""

    def __init__(self, database_name: str | None):
        self.mode = isolation_mode()
        self.shared_db = shared_database()
        self.token = sanitize_identifier(database_name)
        # A "real" per-dataset token is anything that isn't the shared/default
        # database (i.e. the global / access-control-off engine).
        self.is_dataset = self.token not in (_DEFAULT_DB, self.shared_db)

    @property
    def effective_db(self) -> str:
        """The Milvus database this instance reads/writes."""
        if self.mode == ISOLATION_DATABASE:
            return self.token  # ds_<uuid> (per dataset) or "default" (global)
        return self.shared_db  # collection mode: one shared database

    @property
    def collection_prefix(self) -> str:
        """Prefix applied to collection names (collection mode, per dataset)."""
        if self.mode == ISOLATION_COLLECTION and self.is_dataset:
            return f"{self.token}__"
        return ""

    def collection(self, name: str) -> str:
        """Physical collection name for a logical (cognee-facing) name."""
        return f"{self.collection_prefix}{name}"

    def owns_collection(self, physical_name: str) -> bool:
        """Whether a physical collection belongs to this instance's scope.

        Used by ``prune`` so a per-dataset delete (collection mode) drops only
        that dataset's prefixed collections, never another dataset's. With no
        prefix (database mode, or the global engine) the instance owns every
        collection in its database.
        """
        prefix = self.collection_prefix
        if prefix:
            return physical_name.startswith(prefix)
        return True

    @property
    def manages_own_database(self) -> bool:
        """Whether create/drop-database operate on a dedicated per-dataset db.

        True only in database mode for a real dataset token. In collection mode
        the database is shared, so dropping it on a per-dataset delete would
        wipe every tenant — hence drop is a no-op there.
        """
        return self.mode == ISOLATION_DATABASE and self.token != _DEFAULT_DB
