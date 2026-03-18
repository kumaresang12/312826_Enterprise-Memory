"""
External Services Adapters
Modular, singleton-based adapters for external services
Lazy imports to prevent startup crashes when services are unavailable
"""

import logging

logger = logging.getLogger(__name__)

# Import classes for direct access
from .kafka_adapter import KafkaEventProducer
from .milvus_adapter import MilvusAdapter
from .minio_adapter import MinIOAdapter
from .postgres_raw_adapter import PostgresRawAdapter
from .redis_adapter import RedisAdapter


def get_redis_adapter():
    """Lazy import and return Redis adapter singleton"""
    from .redis_adapter import get_redis_adapter as _get_redis_adapter

    return _get_redis_adapter()


def get_kafka_producer():
    """Lazy import and return Kafka producer singleton"""
    from .kafka_adapter import get_kafka_producer as _get_kafka_producer

    return _get_kafka_producer()


def get_minio_adapter():
    """Lazy import and return MinIO adapter singleton"""
    from .minio_adapter import get_minio_adapter as _get_minio_adapter

    return _get_minio_adapter()


def get_milvus_adapter():
    """Lazy import and return Milvus adapter singleton"""
    from .milvus_adapter import get_milvus_adapter as _get_milvus_adapter

    return _get_milvus_adapter()


def get_postgres_raw_adapter():
    """Lazy import and return Postgres raw adapter singleton"""
    from .postgres_raw_adapter import get_postgres_raw_adapter as _get_postgres_raw_adapter

    return _get_postgres_raw_adapter()


__all__ = [
    "KafkaEventProducer",
    "MilvusAdapter",
    "MinIOAdapter",
    "PostgresRawAdapter",
    "RedisAdapter",
    "get_kafka_producer",
    "get_milvus_adapter",
    "get_minio_adapter",
    "get_postgres_raw_adapter",
    "get_redis_adapter",
]
