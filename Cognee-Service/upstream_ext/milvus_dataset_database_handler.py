"""Milvus dataset-database handler for cognee multi-tenant access control.

Why this exists
===============
When ``ENABLE_BACKEND_ACCESS_CONTROL=true`` cognee enforces per-dataset data
isolation by giving every dataset its OWN backing database. The wiring point
is the *dataset-database handler*: ``get_or_create_dataset_database`` looks up
``supported_dataset_database_handlers[VECTOR_DATASET_DATABASE_HANDLER]`` and
calls ``handler.create_dataset(dataset_id, user)`` once per dataset, storing
the returned connection dict as a ``DatasetDatabase`` row. Per-dataset routing
(``set_database_global_context_variables``) then builds the vector engine with
``vector_db_name = dataset_database.vector_database_name``.

cognee core only ships handlers for ``lancedb`` / ``pgvector`` (vector) — there
is no ``milvus`` handler, so ``multi_user_support_possible()`` raises and
access control can't be enabled with Milvus. This handler fills that gap.

Isolation model (configurable)
==============================
This handler always returns the dataset token ``ds_<uuid>`` as
``vector_database_name``. How that token is realized in Milvus is chosen by
``MILVUS_DATASET_ISOLATION`` and handled inside the adapters
(``_milvus_isolation.NamingStrategy``):

* ``collection`` (default) - all datasets share one Milvus database
  (``MILVUS_DATABASE``); each dataset's collections are prefixed
  ``ds_<uuid>__``. Avoids Milvus's max-database cap.
* ``database`` - each dataset gets its own Milvus database ``ds_<uuid>`` (the
  analog of LanceDB's per-dataset ``.lance.db`` file / pgvector's per-dataset
  database).

The handler stays mode-agnostic: ``create_dataset`` calls
``engine.create_database_if_missing()`` (provisions the per-dataset db in
database mode, or ensures the shared db in collection mode), and
``delete_dataset`` calls ``engine.prune()`` then ``engine.drop_database()``
(prune drops the dataset's prefixed collections in collection mode, or all
collections in database mode; drop_database removes the per-dataset db in
database mode and is a no-op in collection mode).

Registered at startup via ``use_dataset_database_handler("milvus", ...)`` in
``run_upstream_cognee.py`` (``_apply_milvus_dataset_database_handler_patch``).
"""

from __future__ import annotations

from typing import Optional
from uuid import UUID

from cognee.infrastructure.databases.dataset_database_handler import (
    DatasetDatabaseHandlerInterface,
)
from cognee.infrastructure.databases.vector import get_vectordb_config
from cognee.infrastructure.databases.vector.create_vector_engine import (
    create_vector_engine,
)
from cognee.modules.users.models import DatasetDatabase, User
from cognee.shared.logging_utils import get_logger

logger = get_logger("MilvusDatasetDatabaseHandler")


def _dataset_db_name(dataset_id: UUID) -> str:
    """Per-dataset Milvus database name.

    Milvus identifiers allow only letters/digits/underscores and must start
    with a letter/underscore, so UUID hyphens are replaced with underscores
    and prefixed with ``ds_``.
    """
    return "ds_" + str(dataset_id).replace("-", "_")


class MilvusDatasetDatabaseHandler(DatasetDatabaseHandlerInterface):
    """Maps each cognee dataset to its own Milvus database."""

    @classmethod
    async def create_dataset(cls, dataset_id: Optional[UUID], user: Optional[User]) -> dict:
        vector_config = get_vectordb_config()

        if vector_config.vector_db_provider != "milvus":
            raise ValueError(
                "MilvusDatasetDatabaseHandler can only be used with the 'milvus' "
                f"vector database provider (got '{vector_config.vector_db_provider}')."
            )

        db_name = _dataset_db_name(dataset_id)

        # Ensure the backing Milvus database exists. In database mode this is
        # the per-dataset ds_<uuid> db; in collection mode it's the shared db
        # (and ds_<uuid> becomes a collection prefix). The engine is cached by
        # create_vector_engine and reused by per-dataset routing.
        engine = create_vector_engine(
            vector_db_provider="milvus",
            vector_db_url=vector_config.vector_db_url,
            vector_db_name=db_name,
            vector_db_key=vector_config.vector_db_key or "",
        )
        await engine.create_database_if_missing()
        logger.info("Ensured Milvus storage for dataset %s (token '%s')", dataset_id, db_name)

        return {
            "vector_database_provider": vector_config.vector_db_provider,
            "vector_database_url": vector_config.vector_db_url,
            "vector_database_key": vector_config.vector_db_key,
            "vector_database_name": db_name,
            "vector_dataset_database_handler": "milvus",
        }

    @classmethod
    async def delete_dataset(cls, dataset_database: DatasetDatabase) -> None:
        engine = create_vector_engine(
            vector_db_provider=dataset_database.vector_database_provider,
            vector_db_url=dataset_database.vector_database_url,
            vector_db_name=dataset_database.vector_database_name,
            vector_db_key=dataset_database.vector_database_key or "",
        )
        # Drop collections, then the Milvus database itself.
        await engine.prune()
        await engine.drop_database()
        logger.info(
            "Deleted Milvus database '%s' for dataset %s",
            dataset_database.vector_database_name,
            getattr(dataset_database, "dataset_id", None),
        )
