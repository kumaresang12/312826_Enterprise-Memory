"""Shared stubs for component-only tests under ``tests/core``.

Importing any ``core`` submodule executes ``core/__init__.py``, which eagerly
pulls in the whole ingestion stack (Kafka, Milvus, MinIO, Postgres, Redis, the
parser libraries, the topic-modeling ML stack, SQLAlchemy, structlog, …). None
of that is needed to unit-test the parser-output → chunk components, and none of
it is installed by ``requirements-test.txt``.

A module is stubbed **only if it is genuinely absent** — if the real library is
installed (e.g. in CI) it is left untouched, so the parser tests still run
against real ``fitz``/``docling``/``openpyxl`` there.

NEVER stubbed: numpy / tiktoken / transformers / tokenizers / requests — real
dependencies of the components under test.
"""

import importlib.machinery
import importlib.util
import sys
from unittest.mock import MagicMock

_CANDIDATE_STUBS = [
    "kafka", "kafka.errors", "kafka.admin", "kafka.admin.client", "aiokafka",
    "pymilvus", "pymilvus.orm", "pymilvus.orm.collection", "pymilvus.model",
    "scipy", "scipy.sparse",
    "minio", "minio.error",
    "psycopg2", "psycopg2.extras", "psycopg2.pool",
    "sqlalchemy", "sqlalchemy.orm", "sqlalchemy.ext", "sqlalchemy.ext.declarative",
    "sqlalchemy.dialects", "sqlalchemy.dialects.postgresql",
    "pgvector", "pgvector.sqlalchemy",
    "redis", "structlog",
    "openpyxl", "fitz", "pptx", "pptx.util", "bs4", "PIL", "PIL.Image",
    "defusedxml", "defusedxml.ElementTree",
    "bertopic", "umap", "hdbscan",
    "sklearn", "sklearn.cluster", "sklearn.feature_extraction",
    "sklearn.feature_extraction.text", "sklearn.decomposition",
    "sentence_transformers",
]


def _real_module_available(name: str) -> bool:
    if name in sys.modules:
        return True
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:  # noqa: BLE001 - a stubbed parent makes find_spec raise
        return False


def _install_stub(name: str) -> None:
    if _real_module_available(name):
        return
    mod = MagicMock(name=name)
    mod.__spec__ = importlib.machinery.ModuleSpec(name, loader=None)
    mod.__name__ = name
    sys.modules[name] = mod


for _mod in _CANDIDATE_STUBS:
    _install_stub(_mod)
