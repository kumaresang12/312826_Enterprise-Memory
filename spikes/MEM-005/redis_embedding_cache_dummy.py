import redis
import hashlib
import json
import time
import numpy as np
from typing import List

# -----------------------------
# Redis connection
# -----------------------------
redis_client = redis.Redis(
    host="localhost",
    port=6379,
    db=0,
    decode_responses=True
)

CACHE_TTL_SECONDS = 3600  # 1 hour


# -----------------------------
# Utility functions
# -----------------------------
def hash_query(text: str) -> str:
    """
    Create a stable hash for a query text
    """
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def generate_embedding(text: str) -> List[float]:
    """
    Fake embedding generator (replace with real model later)
    """
    np.random.seed(abs(hash(text)) % (2**32))
    return np.random.rand(384).tolist()  # typical embedding size


# -----------------------------
# Cache functions
# -----------------------------
def get_embedding_from_cache(text: str):
    query_hash = hash_query(text)
    cached = redis_client.get(query_hash)

    if cached:
        data = json.loads(cached)
        print("✅ Cache HIT")
        return data["embedding"]

    print("❌ Cache MISS")
    return None


def store_embedding_in_cache(text: str, embedding: List[float]):
    query_hash = hash_query(text)

    payload = {
        "text": text,
        "embedding": embedding,
        "timestamp": time.time()
    }

    redis_client.setex(
        query_hash,
        CACHE_TTL_SECONDS,
        json.dumps(payload)
    )


def get_or_create_embedding(text: str):
    embedding = get_embedding_from_cache(text)

    if embedding is not None:
        return embedding

    # Generate embedding (expensive operation)
    embedding = generate_embedding(text)

    # Store in cache
    store_embedding_in_cache(text, embedding)

    return embedding
