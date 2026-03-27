"""
Milvus Vector Store Adapter - Semantic storage with Zilliz Serverless
Modular design for vector embeddings storage and similarity search
"""

import logging
import re
from typing import List, Optional, Dict, Any
from pymilvus import (
    Collection, FieldSchema, CollectionSchema, DataType,
    connections, utility, Function, FunctionType
)
import os
from datetime import datetime
import psycopg2
from psycopg2 import sql

# Regex to detect project collection naming convention:
#   {tenant}_{ctx}_{lang}_PR_XXXXXX_XX
_PROJECT_COLLECTION_SUFFIX_RE = re.compile(r'_PR_\d{6}_\d{2}$')


def _is_project_collection(collection_name: str) -> bool:
    """Check if a Milvus collection is project-scoped.

    Matches the ``{tenant}_{ctx}_{lang}_PR_XXXXXX_XX`` naming convention.
    """
    return bool(_PROJECT_COLLECTION_SUFFIX_RE.search(collection_name))
import numpy as np
from scipy.sparse import csr_matrix
from src.reinvention_ai_enterprise_memory.config.database import get_table_name

logger = logging.getLogger(__name__)


class MilvusAdapter:
    """Singleton Milvus adapter for vector storage"""
    
    _instance: Optional['MilvusAdapter'] = None
    _connection_alias = "default"
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(MilvusAdapter, cls).__new__(cls)
        return cls._instance
    
    def __init__(self):
        """Initialize Milvus connection"""
        try:
            # Get connection parameters
            url = os.getenv('MILVUS_URL')
            token = os.getenv('MILVUS_TOKEN')
            # db_name = os.getenv('MILVUS_DB')
            
            if not url or not token:
                raise ValueError("MILVUS_URL and MILVUS_TOKEN environment variables required")
            
            # Connect to Milvus
            connections.connect(
                alias=self._connection_alias,
                uri=url,
                token=token
            )
            
            logger.info(f"Milvus connection established: {url}")
            
            # Initialize PostgreSQL connection for querying ingestions table
            # This is needed to determine which version is marked as is_latest
            try:
                self.pg_connection = psycopg2.connect(
                    host=os.getenv('POSTGRES_HOST'),
                    port=int(os.getenv('POSTGRES_PORT')),
                    database=os.getenv('POSTGRES_DB'),
                    user=os.getenv('POSTGRES_USER'),
                    password=os.getenv('POSTGRES_PASSWORD')
                )
                self.pg_cursor = self.pg_connection.cursor()
                logger.info("PostgreSQL connection initialized for ingestions table queries")
            except Exception as pg_error:
                logger.error(f"Failed to initialize PostgreSQL connection: {pg_error}")
                self.pg_connection = None
                self.pg_cursor = None
            
        except Exception as e:
            logger.error(f"Failed to connect to Milvus: {e}")
            raise
    
    def create_collection(
        self,
        collection_name: str,
        dimension: int = 1024,
        description: str = ""
    ) -> bool:
        """
        Create a new collection for embeddings
        
        Args:
            collection_name: Name of the collection
            dimension: Embedding dimension (default: 1024 for Cohere)
            description: Collection description
            
        Returns:
            Success status
        """
        try:
            # Check if collection already exists
            try:
                if utility.has_collection(collection_name, using=self._connection_alias):
                    logger.info(f"Collection already exists: {collection_name}")
                    try:
                        existing_collection = Collection(collection_name, using=self._connection_alias)
                        fields = getattr(existing_collection.schema, "fields", []) or []
                        has_dense_vector = any(getattr(f, "name", None) == "dense_vector" for f in fields)
                        has_legacy_embedding = any(getattr(f, "name", None) == "embedding" for f in fields)
                        has_sparse_vector = any(getattr(f, "name", None) == "sparse_vector" for f in fields)
                        has_legacy_sparse_embedding = any(getattr(f, "name", None) == "sparse_embedding" for f in fields)

                        if not has_dense_vector and not has_legacy_embedding:
                            logger.error(
                                "Collection %s does not define a supported dense vector field "
                                "('dense_vector' or legacy 'embedding'). "
                                "Please migrate or recreate the collection.",
                                collection_name,
                            )
                            return False

                        if not has_sparse_vector and not has_legacy_sparse_embedding:
                            logger.error(
                                "Collection %s does not define a supported sparse vector field "
                                "('sparse_vector' or legacy 'sparse_embedding'). "
                                "Please migrate or recreate the collection for hybrid retrieval.",
                                collection_name,
                            )
                            return False

                        has_bm25_function = False
                        try:
                            functions = getattr(existing_collection.schema, "functions", None) or []
                            for function in functions:
                                function_type = str(getattr(function, "function_type", "")).upper()
                                input_fields = getattr(function, "input_field_names", []) or []
                                output_fields = getattr(function, "output_field_names", []) or []
                                if isinstance(input_fields, str):
                                    input_fields = [input_fields]
                                if isinstance(output_fields, str):
                                    output_fields = [output_fields]
                                if (
                                    "BM25" in function_type
                                    and "text" in [str(item) for item in input_fields]
                                    and (
                                        "sparse_vector" in [str(item) for item in output_fields]
                                        or "sparse_embedding" in [str(item) for item in output_fields]
                                    )
                                ):
                                    has_bm25_function = True
                                    break
                        except Exception:
                            has_bm25_function = False

                        if not has_bm25_function:
                            logger.error(
                                "Collection %s is missing BM25 function mapping (text -> sparse field). "
                                "Please migrate or recreate collection to enable BM25+vector hybrid search.",
                                collection_name,
                            )
                            return False
                    except Exception as schema_check_error:
                        logger.warning("Unable to inspect collection schema for %s: %s", collection_name, schema_check_error)
                    return True
            except Exception as check_error:
                logger.debug(f"Error checking if collection exists: {check_error}")
                # Continue anyway - might be a transient error
            
            # Define fields
            # project_id field is only included for project-scoped collections
            # (detected by _PR_XXXXXX_XX suffix)
            is_project_collection = _is_project_collection(collection_name)

            fields = [
                FieldSchema(
                    name="id",
                    dtype=DataType.INT64,
                    is_primary=True,
                    auto_id=True
                ),
            ]

            if is_project_collection:
                fields.append(
                    FieldSchema(
                        name="project_id",
                        dtype=DataType.VARCHAR,
                        max_length=256,
                        default_value="",
                        index=True
                    )
                )

            fields += [
                FieldSchema(
                    name="ingestion_id",
                    dtype=DataType.VARCHAR,
                    max_length=256,
                    index=True
                ),
                FieldSchema(
                    name="tenant_id",
                    dtype=DataType.VARCHAR,
                    max_length=256,
                    index=True
                ),
                FieldSchema(
                    name="chunk_id",
                    dtype=DataType.INT64
                ),
                FieldSchema(
                    name="dense_vector",
                    dtype=DataType.FLOAT_VECTOR,
                    dim=dimension
                ),
                FieldSchema(
                    name="sparse_vector",
                    dtype=DataType.SPARSE_FLOAT_VECTOR,
                ),
                FieldSchema(
                    name="text",
                    dtype=DataType.VARCHAR,
                    max_length=65535,
                    enable_match=True,
                    enable_analyzer=True,
                ),
                FieldSchema(
                    name="metadata",
                    dtype=DataType.JSON
                ),
                FieldSchema(
                    name="created_at",
                    dtype=DataType.INT64
                )
            ]
            
            # Create schema
            schema = CollectionSchema(
                fields=fields,
                description=description,
                enable_dynamic_field=True
            )

            try:
                schema.add_function(
                    Function(
                        name="bm25_text_to_sparse",
                        function_type=FunctionType.BM25,
                        input_field_names=["text"],
                        output_field_names=["sparse_vector"],
                    )
                )
            except Exception as bm25_function_error:
                logger.warning(
                    "Failed to add BM25 function in schema for %s: %s",
                    collection_name,
                    bm25_function_error,
                )
            
            # Create collection
            collection = Collection(
                name=collection_name,
                schema=schema,
                using=self._connection_alias
            )
            # if not collection.is_loaded:
            # Create index on dense vector field
            index_params = {
                "metric_type": "IP",
                "index_type": "FLAT",
                "params": {}
            }
            collection.create_index(
                field_name="dense_vector",
                index_params=index_params
            )

            try:
                collection.create_index(
                    field_name="sparse_vector",
                    index_params={
                        "index_type": "SPARSE_INVERTED_INDEX",
                        "metric_type": "BM25",
                        "params": {},
                    },
                )
            except Exception as sparse_index_error:
                logger.warning("Failed to create sparse index on %s: %s", collection_name, sparse_index_error)
            
            collection.load()
            logger.info(f"Collection created: {collection_name} (dim={dimension})")
            return True
            
        except Exception as e:
            error_msg = str(e)
            # Check if error is due to collection limit
            if "exceeded the limit number of collections" in error_msg:
                logger.error(f"Milvus collection limit exceeded: {error_msg}")
                logger.error(f"Your Milvus instance has reached the maximum number of collections allowed")
                logger.error(f"Please delete old collections or upgrade your Milvus plan")
                return False
            else:
                logger.error(f"Failed to create collection: {error_msg}")
                return False
    
    # currently we are not using drop_collection method to drop the collection but the logic is kept
    # in case we want to implement a manual drop collection endpoint in the future
    # or need to do cleanup of orphaned collections
    def drop_collection(self, collection_name: str) -> bool:
        """
        Drop a Milvus collection. Used for rollback when project initialization
        fails after collection creation (e.g., if PostgreSQL insert fails).
        
        Args:
            collection_name: Name of the collection to drop
            
        Returns:
            True if dropped successfully, False otherwise
        """
        try:
            if utility.has_collection(collection_name, using=self._connection_alias):
                utility.drop_collection(collection_name, using=self._connection_alias)
                logger.info(f"Collection dropped: {collection_name}")
            else:
                logger.info(f"Collection does not exist, nothing to drop: {collection_name}")
            return True
        except Exception as e:
            logger.error(f"Failed to drop collection {collection_name}: {e}")
            return False

    def insert_embeddings(
        self,
        collection_name: str,
        embeddings_data: List[Dict[str, Any]]
    ) -> bool:
        """
        Insert embeddings into collection
        
        Args:
            collection_name: Collection name
            embeddings_data: List of embedding records with keys:
                - ingestion_id (str)
                - tenant_id (str)
                - chunk_id (int)
                - embedding (List[float])
                - text (str)
                - metadata (dict)
                
        Returns:
            Success status
        """
        try:
            collection = Collection(
                collection_name,
                using=self._connection_alias
            )
            collection.load()

            schema_field_names = {field.name for field in collection.schema.fields}
            dense_field_name = "dense_vector" if "dense_vector" in schema_field_names else "embedding"
            sparse_field_name = "sparse_vector" if "sparse_vector" in schema_field_names else "sparse_embedding"

            # Convert embeddings_data to row format for insert_rows
            rows = []
            current_time = int(datetime.utcnow().timestamp() * 1000)

            def _normalize_sparse_vector(value: Any) -> Any:
                """Normalize sparse vector payload for PyMilvus insert."""
                if value is None:
                    return None

                if isinstance(value, csr_matrix):
                    return value

                if isinstance(value, dict):
                    if len(value) == 0:
                        return csr_matrix((1, 1), dtype=np.float32)
                    return value

                return value
            
            # project_id is only a field on project-scoped collections
            # (detected by _PR_XXXXXX_XX suffix).
            # Including it for normal collections would cause a schema mismatch in Milvus.
            is_project_collection = _is_project_collection(collection_name)

            for record in embeddings_data:
                row = {
                    "ingestion_id": record.get("ingestion_id"),
                    "tenant_id": record.get("tenant_id"),
                    "chunk_id": int(record.get("chunk_id", 0)),
                    "text": record.get("text", ""),
                    "metadata": record.get("metadata", {}),
                    "created_at": current_time
                }

                if is_project_collection and record.get("project_id"):
                    row["project_id"] = record.get("project_id")

                row[dense_field_name] = record.get("dense_vector", record.get("embedding", []))

                sparse_vector = _normalize_sparse_vector(
                    record.get("sparse_vector", record.get("sparse_embedding"))
                )
                if sparse_vector is not None:
                    row[sparse_field_name] = sparse_vector
                rows.append(row)
            
            # Insert rows
            collection.insert(rows)
            collection.flush()
            
            logger.info(f"Inserted {len(embeddings_data)} embeddings into {collection_name}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to insert embeddings: {e}")
            return False
    
    def search_similar_semantic(
        self,
        collection_name: str,
        query_embedding: List[float],
        tenant_id: str,
        top_k: int = 10,
        specified_version: Optional[int] = None,
        ingestion_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Search for similar embeddings with version filtering and latest version selection.
        When version is -1, returns latest version of each document.
        When version is specified, returns only that version.
        When ingestion_id is provided, search is filtered server-side to that ingestion prefix.
        
        Uses pymilvus native search with client-side version management.
        Returns an empty list if pymilvus search fails.
        
        Args:
            collection_name: Collection name
            query_embedding: Query embedding vector
            tenant_id: Tenant identifier
            top_k: Number of results to return
            specified_version: Specific version to search (optional, None if -1)
            ingestion_id: Base ingestion ID to filter against (matches stored IDs like {ingestion_id}_*)
            
        Returns:
            List of similar documents sorted by similarity score
        """
        try:
            # Extract classification_context and language from collection name
            # Normal format:  _<tenant>_<context>_<lang>_embeddings
            # Project format:  <tenant>_<context>_<lang>_PR_XXXXXX_XX
            if _PROJECT_COLLECTION_SUFFIX_RE.search(collection_name):
                parts = collection_name.split('_')
                # [tenant, ctx, lang, 'PR', 'XXXXXX', 'XX']
                if len(parts) < 6:
                    logger.error(f"Invalid project collection name format: {collection_name}")
                    return []
                classification_context = parts[1]
                language = parts[2]
            else:
                parts = collection_name.lstrip('_').rsplit('_embeddings', 1)[0].split('_')
                if len(parts) < 3:
                    logger.error(f"Invalid collection name format: {collection_name}. Expected format: _<tenant>_<context>_<language>_embeddings")
                    return []
                classification_context = parts[1]
                language = parts[2]
            
            # Try to use pymilvus first
            try:
                return self._search_hybrid_pymilvus(
                    collection_name, query_embedding, tenant_id,
                    classification_context, language,
                    top_k, specified_version, ingestion_id
                )
            except Exception as e:
                logger.error(
                    "Pymilvus search failed; returning empty result set",
                    exc_info=True,
                    extra={
                        "collection_name": collection_name,
                        "tenant_id": tenant_id,
                        "classification_context": classification_context,
                        "language": language,
                        "top_k": top_k,
                        "specified_version": specified_version,
                        "ingestion_id_provided": bool(ingestion_id),
                        "error": str(e),
                    },
                )
                return []
            
        except Exception as e:
            logger.error(f"Failed to perform search: {e}", exc_info=True)
            return []


    def _search_hybrid_pymilvus(
        self,
        collection_name: str,
        query_embedding: List[float],
        tenant_id: str,
        classification_context: str,
        language: str,
        top_k: int = 10,
        specified_version: Optional[int] = None,
        ingestion_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Search using pymilvus with version filtering and latest version selection.
        Applies optional server-side ingestion_id and version filtering via expr.
        Raises on pymilvus failures; caller handles fallback behavior.
        """
        try:
            from pymilvus import Collection
            import json
            
            logger.info(f"Using pymilvus search for {collection_name}")
            
            collection = Collection(
                collection_name,
                using=self._connection_alias
            )

            collection.load()


            # Build expression/filter for ingestion and version
            expr_parts = []
            if ingestion_id:
                ingestion_id_escaped = (
                    ingestion_id
                    .replace('\\', '\\\\')
                    .replace('"', '\\"')
                    .replace('%', '\\%')
                    .replace('_', '\\_')
                )
                expr_parts.append(f'ingestion_id like "{ingestion_id_escaped}"')
            if specified_version is not None:
                expr_parts.append(f'metadata["version"] == {specified_version}')

            expr = " and ".join(expr_parts) if expr_parts else None
            logger.info(f"Search with filter expression: {expr if expr else 'NONE'}")
            
            # Fetch more results for client-side reranking/filtering
            limit = top_k * 10 if specified_version is None else top_k
            
            logger.info(f"Executing search with limit={limit}, top_k={top_k}")
            
            # project_id field only exists on project-scoped collections
            is_project_collection = _is_project_collection(collection_name)
            output_fields = ["id", "ingestion_id", "tenant_id", "chunk_id", "text", "metadata", "created_at"]
            if is_project_collection:
                output_fields.append("project_id")

            # Execute search
            results = collection.search(
                data=[query_embedding],
                anns_field="dense_vector",
                param={"metric_type": "IP", "nprobe": 10},
                limit=limit,
                expr=expr,
                output_fields=output_fields
            )
            
            # Format results
            similar_docs = []
            latest_per_ingestion = {}
            
            if results and len(results) > 0:
                for hit in results[0]:
                    # Extract entity data
                    entity = hit.entity
                    
                    # Parse metadata
                    metadata_raw = entity.get('metadata', {})
                    if isinstance(metadata_raw, str):
                        try:
                            metadata = json.loads(metadata_raw)
                        except (json.JSONDecodeError, TypeError, ValueError):
                            metadata = {}
                    else:
                        metadata = metadata_raw or {}
                    
                    result_version = metadata.get('version', 0) if metadata else 0
                    ingestion_id = entity.get('ingestion_id')
                    score = hit.distance
                    
                    # Track latest version when not filtering by specific version
                    if specified_version is None and ingestion_id:
                        if ingestion_id not in latest_per_ingestion:
                            latest_per_ingestion[ingestion_id] = result_version
                        elif result_version > latest_per_ingestion[ingestion_id]:
                            latest_per_ingestion[ingestion_id] = result_version
                    
                    similar_docs.append({
                        "id": hit.id,
                        "score": score,
                        "ingestion_id": ingestion_id,
                        "tenant_id": entity.get('tenant_id'),
                        "chunk_id": entity.get('chunk_id'),
                        "text": entity.get('text'),
                        "metadata": entity.get('metadata'),
                        "version": result_version,
                        "project_id": entity.get('project_id') if is_project_collection else None,
                    })
            
            # Filter to latest versions if no specific version requested
            # For project collections, skip DB lookup — they don't use the is_latest tracking table
            if specified_version is None and latest_per_ingestion and not is_project_collection:
                # Extract base ingestion IDs from results
                base_ids_in_results = set()
                for doc in similar_docs:
                    full_id = doc['ingestion_id']
                    base_id = self._extract_base_ingestion_id(full_id)
                    base_ids_in_results.add(base_id)
                
                # Query database to get which versions are marked as is_latest
                latest_versions_from_db = self._get_latest_versions_from_db(
                    tenant_id=tenant_id,
                    classification_context=classification_context,
                    language=language,
                    base_ingestion_ids=list(base_ids_in_results)
                )
                
                # Filter to keep only chunks from versions marked as is_latest in DB
                filtered_docs = []
                for doc in similar_docs:
                    full_id = doc['ingestion_id']
                    base_id = self._extract_base_ingestion_id(full_id)
                    doc_version = doc['version']
                    
                    # Get the latest version from database
                    db_latest_version = latest_versions_from_db.get(base_id)
                    
                    # Only keep if this chunk's version matches the is_latest version from DB
                    if db_latest_version is not None and doc_version == db_latest_version:
                        filtered_docs.append(doc)
                
                # Sort by score and limit
                filtered_docs.sort(key=lambda x: x.get('score', 0), reverse=True)
                similar_docs = filtered_docs[:top_k]
                logger.info(f"Filtered to latest versions: {len(similar_docs)} documents from {len(base_ids_in_results)} unique (using DB is_latest flag)")
            else:
                # Project collections (and cases with no versioning): sort and trim to top_k
                similar_docs.sort(key=lambda x: x.get('score', 0), reverse=True)
                similar_docs = similar_docs[:top_k]

            logger.info(f"Search found {len(similar_docs)} documents")
            return similar_docs
            
        except Exception as e:
            logger.error(f"Pymilvus search failed: {e}", exc_info=True)
            raise
    
    
    def delete_by_ingestion_id(
        self,
        collection_name: str,
        ingestion_id: str
    ) -> bool:
        """
        Delete all embeddings for an ingestion
        
        Args:
            collection_name: Collection name
            ingestion_id: Ingestion ID to delete
            
        Returns:
            Success status
        """
        try:
            collection = Collection(
                collection_name,
                using=self._connection_alias
            )
            collection.load()

            # Delete with filter
            collection.delete(f'ingestion_id == "{ingestion_id}"')
            collection.flush()
            
            logger.info(f"Deleted embeddings for ingestion: {ingestion_id}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to delete embeddings: {e}")
            return False

    def delete_by_ingestion_and_version(
        self,
        collection_name: str,
        ingestion_id: str,
        version: int,
    ) -> bool:
        """Delete embeddings for one ingestion/version pair."""
        try:
            collection = Collection(collection_name, using=self._connection_alias)
            collection.load()

            ingestion_id_escaped = ingestion_id.replace('"', '\\"')
            expr = (
                f'ingestion_id == "{ingestion_id_escaped}" '
                f'and metadata["version"] == {int(version)}'
            )
            collection.delete(expr)
            collection.flush()

            logger.info(
                "Deleted embeddings for ingestion=%s version=%s in collection=%s",
                ingestion_id,
                version,
                collection_name,
            )
            return True
        except Exception as e:
            logger.error(f"Failed to delete embeddings for ingestion/version: {e}")
            return False
    
    def get_collection_stats(self, collection_name: str) -> Optional[Dict[str, Any]]:
        """Get collection statistics"""
        try:
            collection = Collection(
                collection_name,
                using=self._connection_alias
            )
            collection.load()

            num_entities = collection.num_entities
            
            return {
                "collection_name": collection_name,
                "num_entities": num_entities
            }
        except Exception as e:
            logger.error(f"Failed to get collection stats: {e}")
            return None
    
    def close(self):
        """Close Milvus connection"""
        try:
            connections.disconnect(alias=self._connection_alias)
            logger.info("Milvus connection closed")
        except Exception as e:
            logger.error(f"Failed to close Milvus connection: {e}")
    
    @staticmethod
    def _extract_base_ingestion_id(full_ingestion_id: str) -> str:
        """
        Extract base ingestion_id from versioned ID.
        
        Format: "uuid_v0_hash" or "uuid_v1_hash" -> "uuid"
        
        Args:
            full_ingestion_id: Full ingestion ID with version suffix
            
        Returns:
            Base ingestion ID (UUID without version)
        """
        if not full_ingestion_id:
            return full_ingestion_id
        
        # Format: "8ff197a5-f6c3-47f2-8c97-6f99d53cb2b8_v0_36e10319"
        # Extract: "8ff197a5-f6c3-47f2-8c97-6f99d53cb2b8"
        parts = full_ingestion_id.split('_v')
        if len(parts) > 1:
            # Found version suffix, return everything before _v
            return parts[0]
        
        # No version suffix, return as-is
        return full_ingestion_id
    
    def _get_latest_versions_from_db(
        self,
        tenant_id: str,
        classification_context: str,
        language: str,
        base_ingestion_ids: List[str]
    ) -> Dict[str, int]:
        """
        Query PostgreSQL ingestions table to get which version is marked as is_latest for each ingestion_id.
        
        Args:
            tenant_id: Tenant identifier
            classification_context: Classification context  
            language: Language code
            base_ingestion_ids: List of base ingestion IDs (UUIDs without version suffix)
            
        Returns:
            Dict mapping base_ingestion_id -> latest version number
        """
        if not self.pg_cursor or not base_ingestion_ids:
            return {}
        
        try:
            # Build table name using the proper function
            table_name = get_table_name(tenant_id, classification_context, language, "ingestions")
            
            # Query for is_latest=TRUE records
            query = sql.SQL(
                "SELECT ingestion_id, version FROM {} WHERE ingestion_id = ANY(%s) AND is_latest = TRUE"
            ).format(sql.Identifier(table_name))
            
            self.pg_cursor.execute(query, (base_ingestion_ids,))
            results = self.pg_cursor.fetchall()
            
            # Build mapping
            latest_versions = {row[0]: row[1] for row in results}
            
            logger.info(
                f"Queried ingestions table {table_name}: found latest versions for "
                f"{len(latest_versions)} out of {len(base_ingestion_ids)} ingestions"
            )
            
            return latest_versions
            
        except Exception as e:
            logger.error(f"Error querying ingestions table: {e}", exc_info=True)
            return {}


def get_milvus_adapter() -> MilvusAdapter:
    """Factory function to get Milvus adapter singleton"""
    return MilvusAdapter()
