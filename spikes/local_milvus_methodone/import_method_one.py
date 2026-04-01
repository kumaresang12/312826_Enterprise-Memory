"""
import_method_one.py
--------------------
Imports all 27 MethodOne SA summaries into a local Milvus Lite database
using Ollama (mxbai-embed-large) for 1024-dim embeddings.

Collection name mirrors production convention:
    _emmethodone_guidelines_en_embeddings

Usage:
    python import_method_one.py

Requirements:
    pip install pymilvus requests
    ollama serve  (running in background via brew services)
"""

import json
import os
import time
import uuid
from pathlib import Path

import requests
from pymilvus import (
    Collection,
    CollectionSchema,
    DataType,
    FieldSchema,
    MilvusClient,
    connections,
)

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
OLLAMA_URL = "http://localhost:11434/api/embeddings"
OLLAMA_MODEL = "mxbai-embed-large"
EMBEDDING_DIM = 1024

SUMMARIES_DIR = (
    Path(__file__).resolve().parent.parent.parent
    / "src/reinvention_ai_enterprise_memory/data/method_one_summaries"
)

DB_PATH = Path(__file__).resolve().parent / "method_one_local.db"
COLLECTION_NAME = "_emmethodone_guidelines_en_embeddings"

TENANT_ID = "em_methodone"
CONTEXT = "guidelines"
LANGUAGE = "en"


# ---------------------------------------------------------------------------
# Ollama embedding
# ---------------------------------------------------------------------------
def get_embedding(text: str) -> list[float]:
    resp = requests.post(
        OLLAMA_URL,
        json={"model": OLLAMA_MODEL, "prompt": text},
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()
    # Ollama /api/embeddings returns {"embedding": [...float...]}
    return data["embedding"]


# ---------------------------------------------------------------------------
# Milvus Lite setup
# ---------------------------------------------------------------------------
def create_collection(client: MilvusClient) -> None:
    if client.has_collection(COLLECTION_NAME):
        print(f"Collection '{COLLECTION_NAME}' already exists — skipping creation.")
        return

    schema = MilvusClient.create_schema(enable_dynamic_field=True)
    schema.add_field("id", DataType.INT64, is_primary=True, auto_id=True)
    schema.add_field("ingestion_id", DataType.VARCHAR, max_length=256)
    schema.add_field("document_id", DataType.VARCHAR, max_length=256)
    schema.add_field("version", DataType.INT64)
    schema.add_field("tenant_id", DataType.VARCHAR, max_length=256)
    schema.add_field("chunk_id", DataType.INT64)
    schema.add_field("dense_vector", DataType.FLOAT_VECTOR, dim=EMBEDDING_DIM)
    schema.add_field("text", DataType.VARCHAR, max_length=65535)
    schema.add_field("metadata", DataType.JSON)
    schema.add_field("created_at", DataType.INT64)

    index_params = client.prepare_index_params()
    index_params.add_index(
        field_name="dense_vector",
        index_type="FLAT",
        metric_type="IP",
    )

    client.create_collection(
        collection_name=COLLECTION_NAME,
        schema=schema,
        index_params=index_params,
    )
    print(f"Collection '{COLLECTION_NAME}' created.")


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------
def import_summaries(client: MilvusClient) -> None:
    files = sorted(SUMMARIES_DIR.glob("*.txt"))
    if not files:
        raise FileNotFoundError(f"No .txt files found in {SUMMARIES_DIR}")

    print(f"\nFound {len(files)} SA summaries. Starting import...\n")
    ingestion_id = str(uuid.uuid4())

    for i, filepath in enumerate(files, 1):
        slug = filepath.stem  # filename without .txt
        text = filepath.read_text(encoding="utf-8").strip()

        print(f"[{i:02d}/{len(files)}] {slug}")
        print(f"         Generating embedding...", end="", flush=True)

        # mxbai-embed-large has a 512-token context limit (~1800 chars).
        # Truncate to preserve the opening description which captures the core meaning.
        embed_text = text[:1800]
        embedding = get_embedding(embed_text)
        assert len(embedding) == EMBEDDING_DIM, f"Expected {EMBEDDING_DIM}-dim, got {len(embedding)}"

        record = {
            "ingestion_id": ingestion_id,
            "document_id": slug,
            "version": 1,
            "tenant_id": TENANT_ID,
            "chunk_id": i,
            "dense_vector": embedding,
            "text": text,
            "metadata": {
                "slug": slug,
                "source": "method_one_summaries",
                "context": CONTEXT,
                "language": LANGUAGE,
            },
            "created_at": int(time.time()),
        }

        client.insert(collection_name=COLLECTION_NAME, data=[record])
        print(f" done.")

    print(f"\nAll {len(files)} SA summaries imported into '{COLLECTION_NAME}'.")
    print(f"Database: {DB_PATH}\n")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print("=" * 60)
    print("MethodOne Local Milvus Import")
    print(f"Model  : {OLLAMA_MODEL} ({EMBEDDING_DIM}-dim)")
    print(f"DB     : {DB_PATH}")
    print(f"Source : {SUMMARIES_DIR}")
    print("=" * 60)

    # Verify Ollama is up
    try:
        test_emb = get_embedding("test")
        print(f"\nOllama OK — embedding dim: {len(test_emb)}")
    except Exception as e:
        print(f"\nERROR: Cannot reach Ollama at {OLLAMA_URL}")
        print(f"       Make sure 'brew services start ollama' is running.")
        print(f"       Details: {e}")
        raise SystemExit(1)

    client = MilvusClient(str(DB_PATH))
    create_collection(client)
    import_summaries(client)
    client.close()
