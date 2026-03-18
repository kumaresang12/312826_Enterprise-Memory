"""
Initialize core package
"""

# Import from new organized structure
from .adapters import (
    get_kafka_producer,
    get_milvus_adapter,
    get_minio_adapter,
    get_postgres_raw_adapter,
    get_redis_adapter,
)
from .orchestrators import IngestionOrchestrator, get_ingestion_orchestrator
from .processors import DocumentProcessor, ETLProcessor, LiteLLMEmbeddingService

__all__ = [
    # Processors
    "ETLProcessor",
    "DocumentProcessor",
    "LiteLLMEmbeddingService",
    # Orchestrators
    "IngestionOrchestrator",
    "get_ingestion_orchestrator",
    # Adapters
    "get_redis_adapter",
    "get_kafka_producer",
    "get_minio_adapter",
    "get_milvus_adapter",
    "get_postgres_raw_adapter",
]
