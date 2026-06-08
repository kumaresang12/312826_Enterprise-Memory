"""
Block service-layer imports that are not needed for parser unit tests.

The core package __init__.py pulls in every adapter (Kafka, Milvus, MinIO,
Postgres, Redis). None of these are installed in the venv for parser-only
development. Mocking them here prevents import failures without touching
production code.
"""

import sys
from unittest.mock import MagicMock

_STUBS = [
    # Kafka
    "kafka", "kafka.errors", "kafka.admin", "kafka.admin.client",
    # Milvus
    "pymilvus", "pymilvus.orm", "pymilvus.orm.collection",
    # MinIO
    "minio", "minio.error",
    # Postgres
    "psycopg2", "psycopg2.extras",
    # Redis
    "redis",
]

for _mod in _STUBS:
    sys.modules.setdefault(_mod, MagicMock())
