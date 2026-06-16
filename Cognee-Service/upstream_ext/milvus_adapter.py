"""Milvus vector-store adapter for upstream cognee 1.1.

Why this lives here (and is not ``pip install``ed)
=================================================

cognee ships only LanceDB / PGVector / ChromaDB / Neptune in its core
``create_vector_engine`` factory; every other vector store is a
*community adapter*. The published package
``cognee-community-vector-adapter-milvus`` would be the normal install,
BUT its metadata HARD-PINS ``cognee==0.5.5`` and caps Python at 3.13 —
so a plain ``pip install`` would downgrade this deployment's
``cognee==1.1.0`` (detonating every launcher monkey-patch and the
``upstream_ext`` code-graph endpoints) and pip would refuse the wheel on
this Python 3.14 venv anyway.

So we VENDOR the adapter here (it is tiny and pure-Python) and adapt it
to cognee 1.1's ``VectorDBInterface``. The only runtime dependency is
``pymilvus``; ``milvus-lite`` is NOT required because we target a
remote/cloud Milvus endpoint.
"""

from __future__ import annotations

import asyncio
import os
from typing import Any, List, Optional, cast

from pymilvus import MilvusClient
from pymilvus.orm.types import DataType

from cognee.infrastructure.databases.exceptions import MissingQueryParameterError
from cognee.infrastructure.databases.vector.embeddings.EmbeddingEngine import (
    EmbeddingEngine,
)
from cognee.infrastructure.databases.vector.models.ScoredResult import ScoredResult
from cognee.infrastructure.engine import DataPoint
from cognee.infrastructure.engine.utils import parse_id
from cognee.shared.logging_utils import get_logger

from upstream_ext._milvus_isolation import NamingStrategy

logger = get_logger("MilvusAdapter")


class MilvusAdapter:
    """VectorDBInterface-compatible adapter backed by Milvus (pymilvus)."""

    name = "Milvus"

    def __init__(
        self,
        url: str,
        api_key: str | None,
        embedding_engine: EmbeddingEngine,
        database_name: str = "cognee",
    ):
        self.url = url
        self.api_key = api_key
        self.database_name = database_name
        self._naming = NamingStrategy(database_name)
        self.embedding_engine = embedding_engine
        self.VECTOR_DB_LOCK = asyncio.Lock()
        self.client: MilvusClient | None = None

    def _coll(self, name: str) -> str:
        return self._naming.collection(name)

    def _admin_client(self) -> MilvusClient:
        if self.api_key:
            return MilvusClient(uri=self.url, token=self.api_key)
        return MilvusClient(uri=self.url)

    def _ensure_database(self, db_name: str) -> None:
        if db_name == "default":
            return
        admin = self._admin_client()
        try:
            if db_name not in admin.list_databases():
                admin.create_database(db_name)
                logger.info("Created Milvus database: %s", db_name)
        finally:
            try:
                admin.close()
            except Exception:
                pass

    def get_milvus_client(self) -> MilvusClient:
        if not self.url.startswith("http"):
            db_dir = os.path.dirname(self.url)
            if db_dir:
                try:
                    os.makedirs(db_dir, exist_ok=True)
                except OSError as exc:
                    logger.warning("Could not create Milvus db dir %s: %s", db_dir, exc)

        if self.client is None:
            db_name = self._naming.effective_db
            self._ensure_database(db_name)
            kwargs: dict[str, Any] = {"uri": self.url}
            if self.api_key:
                kwargs["token"] = self.api_key
            if db_name != "default":
                kwargs["db_name"] = db_name
            self.client = MilvusClient(**kwargs)

        return self.client

    async def create_database_if_missing(self) -> None:
        self.get_milvus_client()

    async def drop_database(self) -> None:
        if not self._naming.manages_own_database:
            return
        db_name = self._naming.effective_db
        client = self.get_milvus_client()
        try:
            for collection_name in client.list_collections():
                client.drop_collection(collection_name)
        except Exception as exc:
            logger.warning("Error dropping collections in db %s: %s", db_name, exc)
        try:
            client.close()
        except Exception:
            pass
        self.client = None

        admin = self._admin_client()
        try:
            if db_name in admin.list_databases():
                admin.drop_database(db_name)
                logger.info("Dropped Milvus database: %s", db_name)
        finally:
            try:
                admin.close()
            except Exception:
                pass

    async def embed_data(self, data: list[str]) -> list[list[float]]:
        result = await self.embedding_engine.embed_text(data)
        return cast("list[list[float]]", result)

    async def has_collection(self, collection_name: str) -> bool:
        client = self.get_milvus_client()
        try:
            return self._coll(collection_name) in client.list_collections()
        except Exception as exc:
            logger.error("Error checking collection existence: %s", exc)
            return False

    async def create_collection(
        self,
        collection_name: str,
        payload_schema: object | None = None,
    ) -> None:
        async with self.VECTOR_DB_LOCK:
            client = self.get_milvus_client()

            if await self.has_collection(collection_name):
                return

            vector_dim = 1536
            if hasattr(self.embedding_engine, "get_vector_size"):
                try:
                    vector_dim = self.embedding_engine.get_vector_size()
                except Exception as exc:
                    logger.error("Failed to get vector dimension: %s", exc)
                    raise

            physical = self._coll(collection_name)
            schema = client.create_schema()
            schema.add_field("id", DataType.VARCHAR, is_primary=True, max_length=65535)
            schema.add_field("vector", DataType.FLOAT_VECTOR, dim=vector_dim)
            schema.add_field("text", DataType.VARCHAR, max_length=65535)
            schema.add_field("metadata", DataType.JSON)

            client.create_collection(collection_name=physical, schema=schema)
            logger.info("Created Milvus collection: %s", physical)

    async def create_data_points(
        self,
        collection_name: str,
        data_points: list[DataPoint],
    ) -> None:
        if not data_points:
            return

        if not await self.has_collection(collection_name):
            await self.create_collection(collection_name)
            await self.create_vector_index(collection_name)

        client = self.get_milvus_client()
        physical = self._coll(collection_name)

        data_vectors = await self.embed_data(
            [DataPoint.get_embeddable_data(data_point) for data_point in data_points]
        )

        rows = []
        for data_point, embedding in zip(data_points, data_vectors, strict=False):
            index_fields = data_point.metadata.get("index_fields", ["text"]) or ["text"]
            rows.append(
                {
                    "id": str(data_point.id),
                    "text": getattr(data_point, index_fields[0], ""),
                    "vector": embedding,
                    "metadata": data_point.metadata,
                }
            )

        client.upsert(collection_name=physical, data=rows)
        client.flush(physical)

    async def create_vector_index(
        self,
        index_name: str,
        index_property_name: str = "vector",
    ) -> None:
        client = self.get_milvus_client()
        target = (
            index_name
            if index_property_name == "vector"
            else f"{index_name}_{index_property_name}"
        )

        if not await self.has_collection(target):
            await self.create_collection(target)

        physical = self._coll(target)
        index_params = client.prepare_index_params()
        index_params.add_index(
            field_name="vector",
            index_type="IVF_FLAT",
            metric_type="COSINE",
            params={"nlist": 1024},
        )
        client.create_index(collection_name=physical, index_params=index_params)

    async def index_data_points(
        self,
        index_name: str,
        index_property_name: str,
        data_points: list[DataPoint],
    ) -> None:
        await self.create_data_points(
            collection_name=f"{index_name}_{index_property_name}",
            data_points=data_points,
        )

    async def retrieve(self, collection_name: str, data_point_ids: list[str]):
        if not await self.has_collection(collection_name):
            return []

        client = self.get_milvus_client()
        results = client.get(
            collection_name=self._coll(collection_name),
            ids=data_point_ids,
            output_fields=["id", "text", "metadata"],
        )

        return [
            ScoredResult(
                id=parse_id(result["id"]),
                payload={
                    "text": result.get("text"),
                    "metadata": result.get("metadata"),
                },
                score=0,
            )
            for result in results
        ]

    async def search(
        self,
        collection_name: str,
        query_text: str | None = None,
        query_vector: list[float] | None = None,
        limit: int | None = 10,
        with_vector: bool = False,
        include_payload: bool = False,
        node_name: Optional[List[str]] = None,
        node_name_filter_operator: str = "OR",
        **kwargs: object,
    ):
        if not await self.has_collection(collection_name):
            return []

        if query_vector is not None:
            search_vector = query_vector
        elif query_text is not None:
            search_vector = (await self.embed_data([query_text]))[0]
        else:
            raise MissingQueryParameterError()

        client = self.get_milvus_client()
        physical = self._coll(collection_name)
        client.load_collection(physical)

        if limit is None:
            stats = client.get_collection_stats(physical)
            limit = stats["row_count"]
        if limit <= 0:
            return []

        search_params = {"metric_type": "COSINE", "params": {"nprobe": 10}}
        output_fields = ["id", "text", "metadata"] if include_payload else ["id"]
        if with_vector:
            output_fields.append("vector")

        results = client.search(
            collection_name=physical,
            data=[search_vector],
            anns_field="vector",
            search_params=search_params,
            limit=limit,
            output_fields=output_fields,
        )

        return [self._to_scored_result(hit, include_payload, with_vector) for hit in results[0]]

    async def batch_search(
        self,
        collection_name: str,
        query_texts: list[str],
        limit: int | None = 10,
        with_vectors: bool = False,
        include_payload: bool = False,
        node_name: Optional[List[str]] = None,
        **kwargs: object,
    ):
        if not await self.has_collection(collection_name):
            return []

        query_vectors = await self.embed_data(query_texts)
        client = self.get_milvus_client()
        physical = self._coll(collection_name)
        client.load_collection(physical)

        if limit is None:
            stats = client.get_collection_stats(physical)
            limit = stats["row_count"]
        if limit <= 0:
            return []

        search_params = {"metric_type": "COSINE", "params": {"nprobe": 10}}
        output_fields = ["id", "text", "metadata"] if include_payload else ["id"]
        if with_vectors:
            output_fields.append("vector")

        results = client.search(
            collection_name=physical,
            data=query_vectors,
            anns_field="vector",
            search_params=search_params,
            limit=limit,
            output_fields=output_fields,
        )

        return [
            [self._to_scored_result(hit, include_payload, with_vectors) for hit in query_results]
            for query_results in results
        ]

    @staticmethod
    def _to_scored_result(hit: Any, include_payload: bool, with_vector: bool) -> ScoredResult:
        payload: dict[str, Any] = {}
        if include_payload:
            payload = {"text": hit.get("text"), "metadata": hit.get("metadata")}
        if with_vector:
            payload["vector"] = hit.get("vector")
        return ScoredResult(id=parse_id(hit["id"]), payload=payload, score=hit["distance"])

    async def delete_data_points(self, collection_name: str, data_point_ids: list[str]) -> None:
        if not await self.has_collection(collection_name):
            return
        client = self.get_milvus_client()
        physical = self._coll(collection_name)
        client.delete(
            collection_name=physical,
            ids=[str(dpid) for dpid in data_point_ids],
        )

    async def prune(self) -> None:
        """Drop collections owned by this instance.

        Database mode (or the global engine): drops every collection in the
        bound database. Collection mode, per-dataset: drops ONLY this dataset's
        ``ds_<uuid>__`` prefixed collections, never another tenant's.
        """
        client = self.get_milvus_client()
        for collection_name in client.list_collections():
            if not self._naming.owns_collection(collection_name):
                continue
            client.drop_collection(collection_name)

    async def close(self) -> None:
        if self.client is not None:
            try:
                self.client.close()
            except Exception:
                pass
            self.client = None
