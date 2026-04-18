from __future__ import annotations

import asyncio
import json

from pymilvus import Collection, CollectionSchema, DataType, FieldSchema, connections, utility

from src.config import settings
from src.rag.embeddings import deterministic_embedding


class RagClient:
    def __init__(self) -> None:
        self.alias = "mem3078"
        self.collection: Collection | None = None
        self._init_lock = asyncio.Lock()

    def _connect(self) -> None:
        if not connections.has_connection(self.alias):
            connections.connect(
                alias=self.alias,
                host=settings.milvus_host,
                port=str(settings.milvus_port),
            )

    def _ensure_collection(self) -> None:
        self._connect()
        if not utility.has_collection(settings.milvus_collection, using=self.alias):
            fields = [
                FieldSchema(name="id", dtype=DataType.VARCHAR, is_primary=True, auto_id=False, max_length=128),
                FieldSchema(name="tenant_id", dtype=DataType.VARCHAR, max_length=128),
                FieldSchema(name="project_id", dtype=DataType.VARCHAR, max_length=128),
                FieldSchema(name="content", dtype=DataType.VARCHAR, max_length=4096),
                FieldSchema(name="metadata_json", dtype=DataType.VARCHAR, max_length=4096),
                FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=settings.milvus_embedding_dim),
            ]
            schema = CollectionSchema(fields=fields, description="RAG corpus for MEM-3078")
            collection = Collection(name=settings.milvus_collection, schema=schema, using=self.alias)
            collection.create_index(
                field_name="embedding",
                index_params={
                    "index_type": "HNSW",
                    "metric_type": "COSINE",
                    "params": {"M": 16, "efConstruction": 200},
                },
            )
        else:
            collection = Collection(name=settings.milvus_collection, using=self.alias)

        collection.load()
        self.collection = collection

    async def initialize(self) -> None:
        async with self._init_lock:
            if self.collection is not None:
                return
            await asyncio.to_thread(self._ensure_collection)
            await asyncio.to_thread(self._seed_documents)

    def _seed_documents(self) -> None:
        assert self.collection is not None
        existing = self.collection.query(
            expr='tenant_id == "tenant-a" and project_id == "project-1"',
            output_fields=["id"],
            limit=1,
        )
        if existing:
            return

        corpus = [
            (
                "doc-1",
                "tenant-a",
                "project-1",
                "Context frame planning should prioritize delivery milestones, dependency sequencing, and operational risk controls.",
                {"source": "playbook", "section": "planning-core"},
            ),
            (
                "doc-2",
                "tenant-a",
                "project-1",
                "For enterprise rollout, define phase gates, owner accountability, and checkpoint reviews for each major workstream.",
                {"source": "playbook", "section": "rollout"},
            ),
            (
                "doc-3",
                "tenant-a",
                "project-1",
                "Risk mitigation should include data quality validation, downstream service fallback, and progressive rollout strategy.",
                {"source": "risk-doc", "section": "mitigation"},
            ),
            (
                "doc-4",
                "tenant-a",
                "project-1",
                "Journey-aware recommendations are strongest when historical outcomes, blockers, and handoffs are included in context.",
                {"source": "journey-guide", "section": "historical-signal"},
            ),
            (
                "doc-5",
                "tenant-a",
                "project-1",
                "Cache strategy should optimize repeated planning prompts and preserve freshness through TTL plus invalidation hooks.",
                {"source": "perf-guide", "section": "cache-strategy"},
            ),
        ]

        rows = []
        for doc_id, tenant_id, project_id, content, metadata in corpus:
            rows.append(
                {
                    "id": doc_id,
                    "tenant_id": tenant_id,
                    "project_id": project_id,
                    "content": content,
                    "metadata_json": json.dumps(metadata),
                    "embedding": deterministic_embedding(content, settings.milvus_embedding_dim),
                }
            )

        self.collection.insert(rows)
        self.collection.flush()

    def _search(self, tenant_id: str, project_id: str, query_embedding: list[float]):
        assert self.collection is not None
        expr = f'tenant_id == "{tenant_id}" and project_id == "{project_id}"'
        return self.collection.search(
            data=[query_embedding],
            anns_field="embedding",
            param={"metric_type": "COSINE", "params": {"ef": 64}},
            limit=settings.milvus_top_k,
            expr=expr,
            output_fields=["id", "content", "metadata_json"],
        )

    async def close(self) -> None:
        if self.collection is not None:
            await asyncio.to_thread(self.collection.release)
            self.collection = None
        if connections.has_connection(self.alias):
            connections.disconnect(self.alias)

    async def query(self, tenant_id: str, project_id: str, user_query: str) -> dict:
        if self.collection is None:
            await self.initialize()

        assert self.collection is not None
        query_embedding = deterministic_embedding(user_query, settings.milvus_embedding_dim)

        results = await asyncio.to_thread(self._search, tenant_id, project_id, query_embedding)

        hits = []
        for hit in results[0]:
            entity = hit.entity
            metadata_json = entity.get("metadata_json")
            metadata = json.loads(metadata_json) if metadata_json else {}
            content = entity.get("content") or ""
            hits.append(
                {
                    "id": entity.get("id"),
                    "score": round(float(hit.score), 4),
                    "snippet": (content[:220] + "...") if len(content) > 220 else content,
                    "metadata": metadata,
                }
            )

        return {
            "tenant_id": tenant_id,
            "project_id": project_id,
            "query": user_query,
            "documents": hits,
        }
