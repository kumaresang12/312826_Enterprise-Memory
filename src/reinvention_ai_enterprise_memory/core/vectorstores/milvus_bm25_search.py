"""Hybrid retrieval pipeline using Milvus dense + sparse + RRF search."""

import json
import logging
import os
import re
from typing import Any

from pymilvus import AnnSearchRequest, Collection, MilvusClient, RRFRanker
from src.reinvention_ai_enterprise_memory.core.adapters.milvus_adapter import get_milvus_adapter

logger = logging.getLogger(__name__)


class MilvusBM25SearchAdapter:
    """Retriever that supports sparse, dense, and hybrid search in Milvus."""

    def __init__(self) -> None:
        self.milvus = get_milvus_adapter()

        milvus_uri = os.getenv("MILVUS_URL")
        milvus_token = os.getenv("MILVUS_TOKEN")
        client_kwargs: dict[str, Any] = {}
        if milvus_uri:
            client_kwargs["uri"] = milvus_uri
        if milvus_token:
            client_kwargs["token"] = milvus_token

        self.client = MilvusClient(**client_kwargs) if client_kwargs else MilvusClient()

    @staticmethod
    def _build_filter_expr(
        available_fields: set[str],
        ingestion_ids: list[str] | str | None = None,
        specified_version: int | None = None,
    ) -> str | None:
        """Build Milvus filter expression with support for multiple ingestion IDs.
        
        Args:
            available_fields: Set of available field names
            ingestion_ids: Single ingestion ID (str), list of IDs, or None
            specified_version: Specific version to filter by
            
        Returns:
            Filter expression string or None
        """
        expr_parts: list[str] = []

        # Normalize ingestion_ids to list format
        if ingestion_ids is not None:
            if isinstance(ingestion_ids, str):
                ids_list = [ingestion_ids]
            elif isinstance(ingestion_ids, list):
                ids_list = ingestion_ids
            else:
                ids_list = []
            
            # Build OR conditions for multiple ingestion IDs
            if ids_list:
                id_conditions = []
                for ingestion_id in ids_list:
                    if not ingestion_id:  # Skip empty strings
                        continue
                    ingestion_id_escaped = (
                        ingestion_id.replace("\\", "\\\\")
                        .replace('"', '\\"')
                        .replace("%", "\\%")
                        .replace("_", "\\_")
                    )
                    id_conditions.append(
                        f'(ingestion_id == "{ingestion_id_escaped}" '
                        f'or ingestion_id like "{ingestion_id_escaped}_%")'
                    )
                
                if id_conditions:
                    # Wrap all ID conditions in parentheses and join with OR
                    expr_parts.append("(" + " or ".join(id_conditions) + ")")

        if specified_version is not None:
            if "version" in available_fields:
                expr_parts.append(f'version == {int(specified_version)}')
            else:
                expr_parts.append(f'metadata["version"] == {int(specified_version)}')

        return " and ".join(expr_parts) if expr_parts else None

    @staticmethod
    def _pick_field_name(available_fields: set[str], candidates: list[str], fallback: str) -> str:
        for candidate in candidates:
            if candidate in available_fields:
                return candidate
        return fallback

    @staticmethod
    def _is_sparse_text_type_mismatch(error: Exception) -> bool:
        message = str(error)
        return (
            "vector type must be the same" in message
            and "search info type VARCHAR" in message
            and "VECTOR_SPARSE" in message
        )

    @staticmethod
    def _is_metric_type_mismatch(error: Exception) -> bool:
        return "metric type not match" in str(error)

    @staticmethod
    def _extract_expected_metric(error: Exception) -> str | None:
        message = str(error)
        match = re.search(r"expected=([A-Z]+)", message)
        return match.group(1) if match else None

    @staticmethod
    def _parse_metadata(metadata_raw: Any) -> dict[str, Any]:
        if isinstance(metadata_raw, dict):
            return metadata_raw
        if isinstance(metadata_raw, str):
            try:
                parsed = json.loads(metadata_raw)
                return parsed if isinstance(parsed, dict) else {}
            except (json.JSONDecodeError, TypeError, ValueError):
                return {}
        return {}

    def _resolve_dense_metric(
        self, collection: Collection, dense_field: str, default_metric: str = "IP"
    ) -> str:
        try:
            indexes = getattr(collection, "indexes", None) or []
            for index in indexes:
                if getattr(index, "field_name", None) != dense_field:
                    continue

                params_obj = getattr(index, "params", None)
                if isinstance(params_obj, dict):
                    metric_type = params_obj.get("metric_type")
                    if isinstance(metric_type, str) and metric_type:
                        return metric_type.upper()

                if isinstance(params_obj, str):
                    try:
                        parsed_params = json.loads(params_obj)
                        if isinstance(parsed_params, dict):
                            metric_type = parsed_params.get("metric_type")
                            if isinstance(metric_type, str) and metric_type:
                                return metric_type.upper()
                    except Exception:
                        pass
        except Exception:
            pass
        return default_metric

    def _resolve_collection_fields(self, collection_name: str) -> dict[str, Any]:
        collection = Collection(name=collection_name)
        collection.load()
        available_fields = {field.name for field in collection.schema.fields}

        text_field = self._pick_field_name(available_fields, ["content", "text"], "content")
        dense_field = self._pick_field_name(
            available_fields, ["dense_vector", "embedding"], "dense_vector"
        )
        sparse_field = self._pick_field_name(
            available_fields, ["sparse_vector", "sparse_embedding"], "sparse_vector"
        )
        id_field = self._pick_field_name(available_fields, ["pk", "id"], "pk")

        output_fields = [
            text_field,
            "original_uuid",
            "doc_id",
            "chunk_id",
            "original_index",
            "ingestion_id",
            "document_id",
            "tenant_id",
            "version",
            "metadata",
            dense_field,  # Include dense_vector for semantic deduplication
        ]
        output_fields = [field for field in output_fields if field in available_fields]

        return {
            "collection": collection,
            "available_fields": available_fields,
            "text_field": text_field,
            "dense_field": dense_field,
            "sparse_field": sparse_field,
            "id_field": id_field,
            "output_fields": output_fields,
        }

    def _fetch_embeddings_for_results(
        self, 
        collection_name: str, 
        results: list[dict[str, Any]], 
        dense_field: str = "dense_vector"
    ) -> list[dict[str, Any]]:
        """
        Fetch embeddings for search results using Collection.query().
        Required because MilvusClient.search() doesn't return vector fields.
        
        Args:
            collection_name: Milvus collection name
            results: List of search results (must have 'id' field)
            dense_field: Name of the dense vector field
            
        Returns:
            Results with 'embedding' field populated
        """
        if not results:
            return results
        
        # Get IDs of all results
        ids = [r.get("id") for r in results if r.get("id") is not None]
        if not ids:
            logger.warning("No valid IDs found in results - cannot fetch embeddings")
            return results
        
        try:
            # Fetch only dense_vector field for these IDs using Collection.query()
            collection = Collection(name=collection_name)
            collection.load()
            
            # Build expression for ID filtering
            # Format IDs properly for the expression
            id_list_str = str(ids)
            expr = f"id in {id_list_str}"
            
            logger.info(
                f"Fetching embeddings for {len(ids)} chunks from {collection_name} "
                f"(field: {dense_field})"
            )
            
            query_results = collection.query(
                expr=expr, 
                output_fields=["id", dense_field]
            )
            
            # Build ID -> embedding map
            embedding_map = {}
            embeddings_found = 0
            for r in query_results:
                emb = r.get(dense_field)
                if emb is not None:
                    embedding_map[r["id"]] = emb
                    embeddings_found += 1
            
            logger.info(
                f"Successfully fetched {embeddings_found}/{len(ids)} embeddings "
                f"for semantic deduplication"
            )
            
            # Merge embeddings into results
            for result in results:
                result["embedding"] = embedding_map.get(result.get("id"))
            
            return results
            
        except Exception as e:
            logger.error(
                f"Failed to fetch embeddings for {collection_name}: {e}",
                exc_info=True
            )
            # Return results without embeddings rather than failing
            return results

    def _normalize_rows(self, results: Any, id_field: str, text_field: str, dense_field: str = "dense_vector") -> list[dict[str, Any]]:
        hits = results[0] if results and len(results) > 0 else []

        rows: list[dict[str, Any]] = []
        for doc in hits:
            entity = doc.get("entity", {})
            text_value = entity.get(text_field, "")
            metadata = self._parse_metadata(entity.get("metadata", {}))
            rows.append(
                {
                    "id": entity.get(id_field, doc.get("id")),
                    "doc_id": entity.get("doc_id") or entity.get("ingestion_id"),
                    "chunk_id": entity.get("chunk_id"),
                    "text": text_value,
                    "content": text_value,
                    "ingestion_id": entity.get("ingestion_id"),
                    "tenant_id": entity.get("tenant_id"),
                    "metadata": entity.get("metadata", {}) or {},
                    "document_id": entity.get("document_id", metadata.get("document_id")),
                    "version": entity.get("version", metadata.get("version", 0)),
                    "score": float(doc.get("distance", 0.0) or 0.0),
                    "embedding": entity.get(dense_field),  # Will be None for MilvusClient - fetched separately
                }
            )
        return rows

    def search(
        self,
        collection_name: str,
        query: str,
        k: int = 20,
        mode: str = "hybrid",
        query_embedding: list[float] | None = None,
        ingestion_ids: list[str] | str | None = None,
        specified_version: int | None = None,
    ) -> list[dict[str, Any]]:
        if mode not in {"sparse", "dense", "hybrid"}:
            raise ValueError("Invalid mode. Use 'sparse', 'dense', or 'hybrid'.")

        field_config = self._resolve_collection_fields(collection_name)
        sparse_field = field_config["sparse_field"]
        dense_field = field_config["dense_field"]
        text_field = field_config["text_field"]
        id_field = field_config["id_field"]
        output_fields = field_config["output_fields"]
        available_fields = field_config["available_fields"]

        if mode in {"dense", "hybrid"} and query_embedding is None:
            raise ValueError("query_embedding is required for dense and hybrid modes")

        expr = self._build_filter_expr(
            available_fields=available_fields,
            ingestion_ids=ingestion_ids,
            specified_version=specified_version,
        )
        logger.info(
            "BM25 search using expr: %s",
            expr if expr else "NONE",
        )
        dense_metric = self._resolve_dense_metric(
            field_config["collection"], dense_field, default_metric="IP"
        )
        effective_query_embedding = query_embedding or []

        search_kwargs: dict[str, Any] = {
            "collection_name": collection_name,
            "limit": max(1, k),
            "output_fields": output_fields,
        }
        if expr:
            search_kwargs["filter"] = expr

        if mode == "sparse":
            results = self.client.search(
                data=[query],
                anns_field=sparse_field,
                search_params={"metric_type": "BM25"},
                **search_kwargs,
            )

        elif mode == "dense":
            try:
                results = self.client.search(
                    data=[effective_query_embedding],
                    anns_field=dense_field,
                    search_params={"metric_type": dense_metric},
                    **search_kwargs,
                )
            except Exception as dense_error:
                if not self._is_metric_type_mismatch(dense_error):
                    raise
                expected_metric = self._extract_expected_metric(dense_error)
                if not expected_metric:
                    raise
                results = self.client.search(
                    data=[effective_query_embedding],
                    anns_field=dense_field,
                    search_params={"metric_type": expected_metric},
                    **search_kwargs,
                )

        else:
            sparse_req = AnnSearchRequest(
                [query], sparse_field, {"metric_type": "BM25"}, expr=expr, limit=max(1, k)
            )
            dense_req = AnnSearchRequest(
                [effective_query_embedding],
                dense_field,
                {"metric_type": dense_metric},
                expr=expr,
                limit=max(1, k),
            )

            hybrid_kwargs: dict[str, Any] = {
                "ranker": RRFRanker(),
                "limit": max(1, k),
                "output_fields": output_fields,
            }

            try:
                results = self.client.hybrid_search(
                    collection_name,
                    [sparse_req, dense_req],
                    **hybrid_kwargs,
                )
            except Exception as hybrid_error:
                if self._is_sparse_text_type_mismatch(hybrid_error):
                    message = (
                        f"Hybrid search failed because sparse BM25 query is not supported for "
                        f"collection {collection_name} field {sparse_field}."
                    )
                    logger.error(message)
                    raise RuntimeError(message) from hybrid_error

                if not self._is_metric_type_mismatch(hybrid_error):
                    raise

                expected_metric = self._extract_expected_metric(hybrid_error)
                if not expected_metric:
                    raise

                dense_req = AnnSearchRequest(
                    [effective_query_embedding],
                    dense_field,
                    {"metric_type": expected_metric},
                    expr=expr,
                    limit=max(1, k),
                )
                results = self.client.hybrid_search(
                    collection_name,
                    [sparse_req, dense_req],
                    **hybrid_kwargs,
                )

        # Normalize results first
        normalized_results = self._normalize_rows(results, id_field=id_field, text_field=text_field, dense_field=dense_field)
        
        # For dense and hybrid modes, fetch embeddings separately
        # (MilvusClient doesn't return vector fields in search results)
        if mode in {"dense", "hybrid"}:
            normalized_results = self._fetch_embeddings_for_results(
                collection_name=collection_name,
                results=normalized_results,
                dense_field=dense_field
            )
        
        return normalized_results

    def search_bm25(
        self,
        collection_name: str,
        query: str,
        tenant_id: str,
        top_k: int = 10,
        threshold: float = 0.0,
        ingestion_ids: list[str] | str | None = None,
        specified_version: int | None = None,
    ) -> list[dict[str, Any]]:
        try:
            expr = self._build_filter_expr(
                available_fields=self._resolve_collection_fields(collection_name)[
                    "available_fields"
                ],
                ingestion_ids=ingestion_ids,
                specified_version=specified_version,
            )
            logger.info(
                "BM25 search using expr: %s",
                expr if expr else "NONE",
            )

            rows = self.search(
                collection_name=collection_name,
                query=query,
                k=top_k,
                mode="sparse",
                ingestion_ids=ingestion_ids,
                specified_version=specified_version,
            )

            ranked_results: list[dict[str, Any]] = []
            for row in rows:
                score = float(row.get("score", 0.0) or 0.0)
                if score < threshold:
                    continue

                metadata = self._parse_metadata(row.get("metadata", {}))
                ranked_results.append(
                    {
                        "id": row.get("id"),
                        "text": row.get("text", ""),
                        "ingestion_id": row.get("ingestion_id"),
                        "chunk_id": row.get("chunk_id"),
                        "tenant_id": row.get("tenant_id"),
                        "metadata": row.get("metadata", {}),
                        "bm25_score": score,
                        "file_name": metadata.get("file_name", ""),
                        "page_number": metadata.get("page_number"),
                        "topic_id": metadata.get("topic_id"),
                        "version": int(row.get("version", metadata.get("version", 1)) or 1),
                        "source_id": metadata.get("source_id"),
                    }
                )

            return ranked_results

        except Exception as error:
            logger.error(
                "Error performing BM25 search in %s: %s", collection_name, error, exc_info=True
            )
            return []

    def search_bm25_with_filters(
        self,
        collection_name: str,
        query: str,
        tenant_id: str,
        filters: dict[str, Any] | None = None,
        top_k: int = 10,
    ) -> list[dict[str, Any]]:
        try:
            bm25_results = self.search_bm25(
                collection_name=collection_name,
                query=query,
                tenant_id=tenant_id,
                top_k=top_k * 3,
            )

            if not bm25_results or not filters:
                return bm25_results[:top_k]

            return self._apply_filters(bm25_results, filters)[:top_k]

        except Exception as error:
            logger.error("Error in BM25 search with filters: %s", error, exc_info=True)
            return []

    def _apply_filters(
        self, results: list[dict[str, Any]], filters: dict[str, Any]
    ) -> list[dict[str, Any]]:
        filtered = results

        if filters.get("ingestion_id"):
            ingestion_id = filters["ingestion_id"]
            filtered = [
                row
                for row in filtered
                if row.get("ingestion_id") == ingestion_id
                or str(row.get("ingestion_id", "")).startswith(ingestion_id)
            ]

        if filters.get("source_id"):
            source_id = filters["source_id"]
            filtered = [row for row in filtered if str(row.get("id", "")) == str(source_id)]

        if filters.get("topic_id"):
            topic_id = filters["topic_id"]
            filtered = [
                row for row in filtered if row.get("metadata", {}).get("topic_id") == topic_id
            ]

        return filtered

    def hybrid_search(
        self,
        collection_name: str,
        query: str,
        query_embedding: list[float],
        tenant_id: str | None = None,
        classification_context: str | None = None,
        language: str | None = None,
        top_k: int = 10,
        vector_weight: float = 0.6,
        bm25_weight: float = 0.4,
        threshold: float = 0.0,
        ingestion_ids: list[str] | str | None = None,
        specified_version: int | None = None,
    ) -> list[dict[str, Any]]:
        try:
            fusion_k = max(1, top_k * 3)

            dense_rows = self.search(
                collection_name=collection_name,
                query=query,
                query_embedding=query_embedding,
                k=fusion_k,
                mode="dense",
                ingestion_ids=ingestion_ids,
                specified_version=specified_version,
            )

            sparse_rows = self.search(
                collection_name=collection_name,
                query=query,
                query_embedding=query_embedding,
                k=fusion_k,
                mode="sparse",
                ingestion_ids=ingestion_ids,
                specified_version=specified_version,
            )

            def _normalize_scores(rows: list[dict[str, Any]]) -> dict[str, float]:
                if not rows:
                    return {}

                raw_scores: list[float] = [float(item.get("score", 0.0) or 0.0) for item in rows]
                min_score = min(raw_scores)
                max_score = max(raw_scores)

                normalized: dict[str, float] = {}
                for item, raw_score in zip(rows, raw_scores):
                    row_id = str(item.get("id"))
                    if row_id == "None":
                        continue

                    if max_score == min_score:
                        normalized[row_id] = 1.0
                    else:
                        normalized[row_id] = (raw_score - min_score) / (max_score - min_score)

                return normalized

            normalized_dense = _normalize_scores(dense_rows)
            normalized_sparse = _normalize_scores(sparse_rows)

            weight_sum = float(vector_weight + bm25_weight)
            if weight_sum <= 0:
                dense_weight = 0.5
                sparse_weight = 0.5
            else:
                dense_weight = float(vector_weight) / weight_sum
                sparse_weight = float(bm25_weight) / weight_sum

            row_by_id: dict[str, dict[str, Any]] = {}
            for row in dense_rows + sparse_rows:
                row_id = str(row.get("id"))
                if row_id == "None":
                    continue
                if row_id not in row_by_id:
                    row_by_id[row_id] = row

            fused_rows: list[dict[str, Any]] = []
            for row_id, row in row_by_id.items():
                dense_score = normalized_dense.get(row_id, 0.0)
                sparse_score = normalized_sparse.get(row_id, 0.0)
                fused_score = (dense_weight * dense_score) + (sparse_weight * sparse_score)

                if fused_score < threshold:
                    continue

                fused_row = dict(row)
                fused_row["score"] = fused_score
                fused_rows.append(fused_row)

            fused_rows.sort(key=lambda item: float(item.get("score", 0.0) or 0.0), reverse=True)
            # Latest-only semantics (when specified_version is None):
            # filter to the maximum `version` per ingestion series.
            if specified_version is None:
                def _base_ingestion_id(full_ingestion_id: Any) -> str:
                    s = str(full_ingestion_id or "")
                    return s.split("_v", 1)[0]

                latest_by_base: dict[str, int] = {}
                for r in fused_rows:
                    base_id = _base_ingestion_id(r.get("ingestion_id"))
                    v = r.get("version")
                    if v is None:
                        v = (self._parse_metadata(r.get("metadata", {})).get("version", 0))
                    v = int(v or 0)
                    if base_id not in latest_by_base or v > latest_by_base[base_id]:
                        latest_by_base[base_id] = v

                fused_rows = [
                    r
                    for r in fused_rows
                    if int(r.get("version") or 0) == latest_by_base.get(_base_ingestion_id(r.get("ingestion_id")), -1)
                ]

            rows = fused_rows[:top_k]

            hybrid_results: list[dict[str, Any]] = []
            for row in rows:
                score = float(row.get("score", 0.0) or 0.0)

                metadata = self._parse_metadata(row.get("metadata", {}))
                hybrid_results.append(
                    {
                        "id": row.get("id"),
                        "chunk_id": row.get("chunk_id"),
                        "text": row.get("text", ""),
                        "ingestion_id": row.get("ingestion_id"),
                        "tenant_id": row.get("tenant_id"),
                        "metadata": row.get("metadata", {}),
                        "score": score,
                        "file_name": metadata.get("file_name", ""),
                        "page_number": metadata.get("page_number"),
                        "topic_id": metadata.get("topic_id"),
                        "version": int(row.get("version", metadata.get("version", 1)) or 1),
                        "source_id": metadata.get("source_id"),
                        "embedding": row.get("embedding"),  # Include embedding for deduplication
                    }
                )

            return hybrid_results

        except Exception as error:
            logger.error("Error in hybrid search: %s", error, exc_info=True)
            return []
