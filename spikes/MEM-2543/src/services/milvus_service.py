import logging

from pymilvus import CollectionSchema, DataType, FieldSchema, Function, FunctionType, MilvusClient

from src.configuration.config import (
    COLLECTION_METHODS,
    COLLECTION_STANDARD_APPROACHES,
    EMBEDDING_DIMENSIONS,
    HNSW_EF_CONSTRUCTION,
    HNSW_M,
    HNSW_METRIC_TYPE,
    MILVUS_DB,
    MILVUS_TOKEN,
    MILVUS_URL,
)

logger = logging.getLogger(__name__)


def get_milvus_client() -> MilvusClient:
    """Create and return a MilvusClient instance."""
    return MilvusClient(
        uri=MILVUS_URL,
        token=MILVUS_TOKEN,
        db_name=MILVUS_DB,
    )


def check_milvus_health() -> bool:
    """Check Milvus connectivity by listing collections."""
    try:
        client = get_milvus_client()
        client.list_collections()
        return True
    except Exception:
        logger.exception("Milvus health check failed")
        return False


def create_methods_collection(client: MilvusClient) -> None:
    """Create the methods collection (holds method + deliverable chunks)."""
    if client.has_collection(COLLECTION_METHODS):
        logger.info("Collection '%s' already exists, dropping", COLLECTION_METHODS)
        client.drop_collection(COLLECTION_METHODS)

    fields = [
        FieldSchema(name="chunk_id", dtype=DataType.VARCHAR, max_length=128, is_primary=True),
        FieldSchema(name="nid", dtype=DataType.INT64),
        FieldSchema(name="bundle", dtype=DataType.VARCHAR, max_length=32),
        FieldSchema(name="title", dtype=DataType.VARCHAR, max_length=512),
        FieldSchema(
            name="text",
            dtype=DataType.VARCHAR,
            max_length=65535,
            enable_analyzer=True,
            enable_match=True,
        ),
        FieldSchema(
            name="dense_vector", dtype=DataType.FLOAT_VECTOR, dim=EMBEDDING_DIMENSIONS
        ),
        FieldSchema(name="sparse_vector", dtype=DataType.SPARSE_FLOAT_VECTOR),
        FieldSchema(name="section_type", dtype=DataType.VARCHAR, max_length=64),
        FieldSchema(name="method_group", dtype=DataType.VARCHAR, max_length=128),
        FieldSchema(
            name="standard_approaches",
            dtype=DataType.ARRAY,
            element_type=DataType.VARCHAR,
            max_capacity=30,
            max_length=128,
        ),
        FieldSchema(
            name="upstream_method_ids",
            dtype=DataType.ARRAY,
            element_type=DataType.INT64,
            max_capacity=50,
        ),
        FieldSchema(
            name="downstream_method_ids",
            dtype=DataType.ARRAY,
            element_type=DataType.INT64,
            max_capacity=200,
        ),
        FieldSchema(name="is_cross_cutting", dtype=DataType.BOOL),
        FieldSchema(name="is_variant", dtype=DataType.BOOL),
        FieldSchema(name="parent_nid", dtype=DataType.INT64),
        FieldSchema(name="placement_detail", dtype=DataType.JSON),
        FieldSchema(name="url", dtype=DataType.VARCHAR, max_length=512),
    ]

    schema = CollectionSchema(fields=fields, enable_dynamic_field=False)

    # BM25 function: text -> sparse_vector
    bm25_fn = Function(
        name="text_bm25",
        input_field_names=["text"],
        output_field_names=["sparse_vector"],
        function_type=FunctionType.BM25,
    )
    schema.add_function(bm25_fn)

    client.create_collection(collection_name=COLLECTION_METHODS, schema=schema)

    # HNSW index on dense_vector
    index_params = client.prepare_index_params()
    index_params.add_index(
        field_name="dense_vector",
        index_type="HNSW",
        metric_type=HNSW_METRIC_TYPE,
        params={"M": HNSW_M, "efConstruction": HNSW_EF_CONSTRUCTION},
    )
    index_params.add_index(
        field_name="sparse_vector",
        index_type="SPARSE_INVERTED_INDEX",
        metric_type="BM25",
    )
    client.create_index(collection_name=COLLECTION_METHODS, index_params=index_params)

    logger.info("Created collection '%s' with HNSW + BM25 indexes", COLLECTION_METHODS)


def create_standard_approaches_collection(client: MilvusClient) -> None:
    """Create the standard_approaches collection."""
    if client.has_collection(COLLECTION_STANDARD_APPROACHES):
        logger.info(
            "Collection '%s' already exists, dropping", COLLECTION_STANDARD_APPROACHES
        )
        client.drop_collection(COLLECTION_STANDARD_APPROACHES)

    fields = [
        FieldSchema(name="sa_id", dtype=DataType.VARCHAR, max_length=128, is_primary=True),
        FieldSchema(name="title", dtype=DataType.VARCHAR, max_length=256),
        FieldSchema(
            name="text",
            dtype=DataType.VARCHAR,
            max_length=65535,
            enable_analyzer=True,
            enable_match=True,
        ),
        FieldSchema(
            name="dense_vector", dtype=DataType.FLOAT_VECTOR, dim=EMBEDDING_DIMENSIONS
        ),
        FieldSchema(name="sparse_vector", dtype=DataType.SPARSE_FLOAT_VECTOR),
        FieldSchema(name="url", dtype=DataType.VARCHAR, max_length=512),
        FieldSchema(name="phases", dtype=DataType.JSON),
        FieldSchema(name="method_count", dtype=DataType.INT64),
        FieldSchema(
            name="method_groups",
            dtype=DataType.ARRAY,
            element_type=DataType.VARCHAR,
            max_capacity=25,
            max_length=128,
        ),
    ]

    schema = CollectionSchema(fields=fields, enable_dynamic_field=False)

    bm25_fn = Function(
        name="text_bm25",
        input_field_names=["text"],
        output_field_names=["sparse_vector"],
        function_type=FunctionType.BM25,
    )
    schema.add_function(bm25_fn)

    client.create_collection(
        collection_name=COLLECTION_STANDARD_APPROACHES, schema=schema
    )

    index_params = client.prepare_index_params()
    index_params.add_index(
        field_name="dense_vector",
        index_type="HNSW",
        metric_type=HNSW_METRIC_TYPE,
        params={"M": HNSW_M, "efConstruction": HNSW_EF_CONSTRUCTION},
    )
    index_params.add_index(
        field_name="sparse_vector",
        index_type="SPARSE_INVERTED_INDEX",
        metric_type="BM25",
    )
    client.create_index(
        collection_name=COLLECTION_STANDARD_APPROACHES, index_params=index_params
    )

    logger.info(
        "Created collection '%s' with HNSW + BM25 indexes", COLLECTION_STANDARD_APPROACHES
    )


def create_all_collections(client: MilvusClient) -> dict[str, bool]:
    """Create all Milvus collections. Returns {name: success}."""
    results = {}
    for name, creator in [
        (COLLECTION_METHODS, create_methods_collection),
        (COLLECTION_STANDARD_APPROACHES, create_standard_approaches_collection),
    ]:
        try:
            creator(client)
            results[name] = True
        except Exception:
            logger.exception("Failed to create collection '%s'", name)
            results[name] = False
    return results


def get_collection_stats(client: MilvusClient) -> dict[str, dict]:
    """Get stats for all spike collections."""
    stats = {}
    for name in [COLLECTION_METHODS, COLLECTION_STANDARD_APPROACHES]:
        try:
            if client.has_collection(name):
                info = client.get_collection_stats(name)
                stats[name] = {"exists": True, "row_count": info.get("row_count", 0)}
            else:
                stats[name] = {"exists": False, "row_count": 0}
        except Exception:
            logger.exception("Failed to get stats for '%s'", name)
            stats[name] = {"exists": False, "error": "failed to query"}
    return stats
