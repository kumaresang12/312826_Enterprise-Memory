"""Milvus vector-store adapter over the RESTful API (cognee 1.1)."""

from __future__ import annotations

import asyncio
import json
from typing import Any, List, Optional
from uuid import UUID

import httpx

from cognee.infrastructure.databases.exceptions import MissingQueryParameterError
from cognee.infrastructure.databases.vector.embeddings.EmbeddingEngine import (
    EmbeddingEngine,
)
from cognee.infrastructure.databases.vector.models.ScoredResult import ScoredResult
from cognee.infrastructure.engine import DataPoint
from cognee.infrastructure.engine.utils import parse_id
from cognee.shared.logging_utils import get_logger

from upstream_ext._milvus_isolation import NamingStrategy

logger = get_logger("MilvusRestAdapter")

_HTTP_TIMEOUT = 120.0
_HTTP_RETRIES = 3
_KEEPALIVE_EXPIRY = 30.0


class MilvusRestAdapter:
    """VectorDBInterface-compatible adapter backed by Milvus REST API."""

    name = "MilvusREST"

    def __init__(
        self,
        url: str,
        api_key: str | None,
        embedding_engine: EmbeddingEngine,
        database_name: str = "default",
    ):
        base = url.rstrip("/")
        if not base.endswith("/v2/vectordb"):
            base = f"{base}/v2/vectordb"
        self.base_url = base
        self.api_key = api_key
        self.database_name = database_name
        self._naming = NamingStrategy(database_name)
        self._db = self._naming.effective_db
        self._db_ensured = False
        self.embedding_engine = embedding_engine
        self.VECTOR_DB_LOCK = asyncio.Lock()
        self._http: httpx.AsyncClient | None = None

    def _coll(self, name: str) -> str:
        return self._naming.collection(name)

    def _client(self) -> httpx.AsyncClient:
        if self._http is None:
            headers = {}
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
            transport = httpx.AsyncHTTPTransport(
                retries=_HTTP_RETRIES,
                limits=httpx.Limits(
                    max_keepalive_connections=5,
                    keepalive_expiry=_KEEPALIVE_EXPIRY,
                ),
            )
            self._http = httpx.AsyncClient(
                base_url=self.base_url,
                headers=headers,
                timeout=_HTTP_TIMEOUT,
                transport=transport,
            )
        return self._http

    async def _reset_client(self) -> None:
        if self._http is not None:
            try:
                await self._http.aclose()
            except Exception:
                pass
            self._http = None

    async def _post(self, path: str, payload: dict[str, Any], with_db: bool = True) -> Any:
        if with_db and self._db != "default":
            payload = {**payload, "dbName": self._db}

        last_exc: Exception | None = None
        for attempt in range(_HTTP_RETRIES + 1):
            try:
                resp = await self._client().post(path, json=payload)
                resp.raise_for_status()
                body = resp.json()
                code = body.get("code")
                if code not in (0, 200):
                    raise RuntimeError(f"Milvus REST {path} failed (code={code}): {body}")
                return body.get("data")
            except (httpx.TransportError, httpx.RemoteProtocolError) as exc:
                last_exc = exc
                logger.warning(
                    "Milvus REST %s transport error (attempt %d/%d): %s",
                    path,
                    attempt + 1,
                    _HTTP_RETRIES + 1,
                    exc,
                )
                await self._reset_client()
                if attempt < _HTTP_RETRIES:
                    await asyncio.sleep(min(2**attempt, 5))
        raise last_exc  # type: ignore[misc]

    async def _ensure_database(self) -> None:
        if self._db == "default" or self._db_ensured:
            return
        async with self.VECTOR_DB_LOCK:
            if self._db_ensured:
                return
            existing = await self._post("/databases/list", {}, with_db=False) or []
            if self._db not in existing:
                try:
                    await self._post("/databases/create", {"dbName": self._db}, with_db=False)
                except RuntimeError as exc:
                    if "already exist" not in str(exc).lower():
                        raise
            self._db_ensured = True

    async def create_database_if_missing(self) -> None:
        await self._ensure_database()

    async def drop_database(self) -> None:
        if not self._naming.manages_own_database:
            return
        try:
            names = await self._post("/collections/list", {}) or []
            for collection_name in names:
                await self._post("/collections/drop", {"collectionName": collection_name})
        except Exception as exc:
            logger.warning("Error dropping collections in db %s: %s", self._db, exc)

        try:
            await self._post("/databases/drop", {"dbName": self._db}, with_db=False)
        except RuntimeError as exc:
            if "not exist" not in str(exc).lower():
                raise
        self._db_ensured = False

    @staticmethod
    def _parse_metadata(value: Any) -> Any:
        if isinstance(value, str):
            try:
                return json.loads(value)
            except (ValueError, TypeError):
                return value
        return value

    async def embed_data(self, data: list[str]) -> list[list[float]]:
        return await self.embedding_engine.embed_text(data)

    async def has_collection(self, collection_name: str) -> bool:
        try:
            data = await self._post(
                "/collections/has", {"collectionName": self._coll(collection_name)}
            )
        except Exception as exc:
            logger.error("Error checking collection %s: %s", collection_name, exc)
            return False
        return bool(data and data.get("has"))

    async def create_collection(
        self,
        collection_name: str,
        payload_schema: object | None = None,
    ) -> None:
        await self._ensure_database()
        async with self.VECTOR_DB_LOCK:
            if await self.has_collection(collection_name):
                return

            vector_dim = 1536
            if hasattr(self.embedding_engine, "get_vector_size"):
                vector_dim = self.embedding_engine.get_vector_size()

            physical = self._coll(collection_name)
            payload = {
                "collectionName": physical,
                "schema": {
                    "autoID": False,
                    "enableDynamicField": False,
                    "fields": [
                        {
                            "fieldName": "id",
                            "dataType": "VarChar",
                            "isPrimary": True,
                            "elementTypeParams": {"max_length": 65535},
                        },
                        {
                            "fieldName": "vector",
                            "dataType": "FloatVector",
                            "elementTypeParams": {"dim": int(vector_dim)},
                        },
                        {
                            "fieldName": "text",
                            "dataType": "VarChar",
                            "elementTypeParams": {"max_length": 65535},
                        },
                        {"fieldName": "metadata", "dataType": "JSON"},
                    ],
                },
                "indexParams": [
                    {
                        "fieldName": "vector",
                        "metricType": "COSINE",
                        "indexName": "vector",
                        "indexType": "AUTOINDEX",
                    }
                ],
            }
            try:
                await self._post("/collections/create", payload)
            except RuntimeError as exc:
                if "already exist" in str(exc).lower():
                    return
                raise

    async def create_data_points(
        self,
        collection_name: str,
        data_points: list[DataPoint],
    ) -> None:
        if not data_points:
            return

        if not await self.has_collection(collection_name):
            await self.create_collection(collection_name)

        data_vectors = await self.embed_data(
            [DataPoint.get_embeddable_data(data_point) for data_point in data_points]
        )

        rows = []
        for data_point, embedding in zip(data_points, data_vectors, strict=False):
            index_fields = data_point.metadata.get("index_fields", ["text"]) or ["text"]
            rows.append(
                {
                    "id": str(data_point.id),
                    "vector": list(embedding),
                    "text": getattr(data_point, index_fields[0], "") or "",
                    "metadata": data_point.metadata,
                }
            )

        await self._post(
            "/entities/upsert",
            {"collectionName": self._coll(collection_name), "data": rows},
        )

    async def create_vector_index(
        self,
        index_name: str,
        index_property_name: str = "vector",
    ) -> None:
        target = index_name if index_property_name == "vector" else f"{index_name}_{index_property_name}"
        if not await self.has_collection(target):
            await self.create_collection(target)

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

        data = await self._post(
            "/entities/get",
            {
                "collectionName": self._coll(collection_name),
                "id": [str(i) for i in data_point_ids],
                "outputFields": ["id", "text", "metadata"],
            },
        )
        return [
            ScoredResult(
                id=parse_id(row["id"]),
                payload={
                    "text": row.get("text"),
                    "metadata": self._parse_metadata(row.get("metadata")),
                },
                score=0,
            )
            for row in (data or [])
        ]

    async def search(
        self,
        collection_name: str,
        query_text: str | None = None,
        query_vector: list[float] | None = None,
        limit: int | None = 15,
        with_vector: bool = False,
        include_payload: bool = False,
        node_name: Optional[List[str]] = None,
        node_name_filter_operator: str = "OR",
        **kwargs: object,
    ):
        if not await self.has_collection(collection_name):
            return []

        if query_vector is not None:
            search_vector = list(query_vector)
        elif query_text is not None:
            search_vector = list((await self.embed_data([query_text]))[0])
        else:
            raise MissingQueryParameterError()

        if limit is not None and limit <= 0:
            return []

        output_fields = ["id", "text", "metadata"] if include_payload else ["id"]
        if with_vector:
            output_fields.append("vector")

        payload = {
            "collectionName": self._coll(collection_name),
            "data": [search_vector],
            "annsField": "vector",
            "limit": limit if limit is not None else 16384,
            "outputFields": output_fields,
            "searchParams": {"metricType": "COSINE"},
        }
        data = await self._post("/entities/search", payload)
        return [self._to_scored_result(hit, include_payload, with_vector) for hit in (data or [])]

    async def batch_search(
        self,
        collection_name: str,
        query_texts: list[str],
        limit: int | None = None,
        with_vectors: bool = False,
        include_payload: bool = False,
        node_name: Optional[List[str]] = None,
        **kwargs: object,
    ):
        query_vectors = await self.embed_data(query_texts)
        return await asyncio.gather(
            *[
                self.search(
                    collection_name=collection_name,
                    query_vector=query_vector,
                    limit=limit,
                    with_vector=with_vectors,
                    include_payload=include_payload,
                    node_name=node_name,
                )
                for query_vector in query_vectors
            ]
        )

    def _to_scored_result(self, hit: dict, include_payload: bool, with_vector: bool) -> ScoredResult:
        payload: dict[str, Any] = {}
        if include_payload:
            payload = {
                "text": hit.get("text"),
                "metadata": self._parse_metadata(hit.get("metadata")),
            }
        if with_vector:
            payload["vector"] = hit.get("vector")
        similarity = float(hit.get("distance", 0.0))
        return ScoredResult(id=parse_id(hit["id"]), payload=payload, score=1.0 - similarity)

    async def delete_data_points(self, collection_name: str, data_point_ids: list[UUID | str]):
        if not await self.has_collection(collection_name):
            return
        ids = ", ".join(f'"{str(i)}"' for i in data_point_ids)
        await self._post(
            "/entities/delete",
            {"collectionName": self._coll(collection_name), "filter": f"id in [{ids}]"},
        )

    async def prune(self) -> None:
        names = await self._post("/collections/list", {}) or []
        for collection_name in names:
            if not self._naming.owns_collection(collection_name):
                continue
            await self._post("/collections/drop", {"collectionName": collection_name})

    async def close(self) -> None:
        if self._http is not None:
            await self._http.aclose()
            self._http = None
